"""FastMCP server exposing off-grid PV-BESS-DG microgrid engineering tools."""

from __future__ import annotations

from typing import Any

try:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP
except ImportError:  # mcp 2.x renamed FastMCP -> MCPServer with a compatible API
    from mcp.server.mcpserver import MCPServer as FastMCP

from pv_bess_dg_mcp.brief import generate_feasibility_brief as _generate_feasibility_brief
from pv_bess_dg_mcp.connectors import fetch_pvgis_hourly_pv
from pv_bess_dg_mcp.engine import (
    compare_dispatch_strategies as _compare_dispatch_strategies,
)
from pv_bess_dg_mcp.engine import (
    optimize_microgrid_sizing as _optimize_microgrid_sizing,
)
from pv_bess_dg_mcp.engine import (
    simulate_microgrid as _simulate_microgrid,
)
from pv_bess_dg_mcp.models import DispatchStrategy, LoadArchetype, MicrogridInput
from pv_bess_dg_mcp.multi_dg import dispatch_parallel_gensets
from pv_bess_dg_mcp.profiles import generate_load_profile

mcp = FastMCP("pv-bess-dg-mcp")


@mcp.tool()
def simulate_microgrid(
    pv_kwp: float,
    bess_kwh: float,
    dg_rated_kw: float,
    load_avg_kw: float,
    diesel_price_usd_per_l: float = 0.90,
    psh_kwh_m2_day: float = 5.5,
    pv_performance_ratio: float = 0.80,
    load_archetype: str = "industrial_camp",
    dispatch_strategy: str = "load_following",
    bess_soc_min: float = 0.15,
    bess_soc_max: float = 0.95,
    dg_min_load_ratio: float = 0.30,
    project_lifetime_years: int = 20,
    discount_rate: float = 0.08,
) -> dict[str, Any]:
    """Run an 8,760-hour chronological PV-BESS-DG microgrid simulation and LCOE calculation."""
    cfg = MicrogridInput(
        pv_kwp=pv_kwp,
        bess_kwh=bess_kwh,
        dg_rated_kw=dg_rated_kw,
        load_avg_kw=load_avg_kw,
        diesel_price_usd_per_l=diesel_price_usd_per_l,
        psh_kwh_m2_day=psh_kwh_m2_day,
        pv_performance_ratio=pv_performance_ratio,
        load_archetype=LoadArchetype(load_archetype),
        dispatch_strategy=DispatchStrategy(dispatch_strategy),
        bess_soc_min=bess_soc_min,
        bess_soc_max=bess_soc_max,
        dg_min_load_ratio=dg_min_load_ratio,
        project_lifetime_years=project_lifetime_years,
        discount_rate=discount_rate,
    )
    result = _simulate_microgrid(cfg)
    return result.model_dump(
        mode="json",
        exclude={"config": {"custom_load_kw", "custom_pv_per_kwp"}},
    )


@mcp.tool()
def optimize_microgrid_sizing(
    load_avg_kw: float,
    dg_rated_kw: float,
    diesel_price_usd_per_l: float = 0.90,
    psh_kwh_m2_day: float = 5.5,
    pv_performance_ratio: float = 0.80,
    load_archetype: str = "industrial_camp",
    dispatch_strategy: str = "load_following",
    pv_kwp_grid: list[float] | None = None,
    bess_kwh_grid: list[float] | None = None,
    top_n: int = 5,
) -> dict[str, Any]:
    """Optimize solar PV (kWp) and BESS (kWh) sizing to minimize off-grid microgrid LCOE."""
    base_cfg = MicrogridInput(
        pv_kwp=0.0,
        bess_kwh=0.0,
        dg_rated_kw=dg_rated_kw,
        load_avg_kw=load_avg_kw,
        diesel_price_usd_per_l=diesel_price_usd_per_l,
        psh_kwh_m2_day=psh_kwh_m2_day,
        pv_performance_ratio=pv_performance_ratio,
        load_archetype=LoadArchetype(load_archetype),
        dispatch_strategy=DispatchStrategy(dispatch_strategy),
    )
    opt = _optimize_microgrid_sizing(
        base_cfg,
        pv_kwp_grid=pv_kwp_grid,
        bess_kwh_grid=bess_kwh_grid,
        top_n=top_n,
    )
    return opt.model_dump(
        mode="json",
        exclude={
            "best": {"config": {"custom_load_kw", "custom_pv_per_kwp"}},
            "baseline_dg_only": {"config": {"custom_load_kw", "custom_pv_per_kwp"}},
        },
    )


@mcp.tool()
def compare_dispatch_strategies(
    pv_kwp: float,
    bess_kwh: float,
    dg_rated_kw: float,
    load_avg_kw: float,
    diesel_price_usd_per_l: float = 0.90,
    psh_kwh_m2_day: float = 5.5,
    load_archetype: str = "industrial_camp",
) -> dict[str, Any]:
    """Compare Load Following vs. Cycle Charging dispatch strategies for a microgrid."""
    cfg = MicrogridInput(
        pv_kwp=pv_kwp,
        bess_kwh=bess_kwh,
        dg_rated_kw=dg_rated_kw,
        load_avg_kw=load_avg_kw,
        diesel_price_usd_per_l=diesel_price_usd_per_l,
        psh_kwh_m2_day=psh_kwh_m2_day,
        load_archetype=LoadArchetype(load_archetype),
    )
    comp = _compare_dispatch_strategies(cfg)
    return comp.model_dump(
        mode="json",
        exclude={
            "load_following": {"config": {"custom_load_kw", "custom_pv_per_kwp"}},
            "cycle_charging": {"config": {"custom_load_kw", "custom_pv_per_kwp"}},
        },
    )


@mcp.tool()
def generate_feasibility_brief(
    pv_kwp: float,
    bess_kwh: float,
    dg_rated_kw: float,
    load_avg_kw: float,
    output_format: str = "markdown",
    diesel_price_usd_per_l: float = 0.90,
    psh_kwh_m2_day: float = 5.5,
    pv_performance_ratio: float = 0.80,
    load_archetype: str = "industrial_camp",
    dispatch_strategy: str = "load_following",
    project_lifetime_years: int = 20,
    discount_rate: float = 0.08,
) -> str | dict[str, Any]:
    """Generate a structured Markdown or JSON engineering feasibility brief for a
    proposed off-grid microgrid, with a diesel-only vs. hybrid comparison table
    covering capacity, fuel savings, CO2 reduction, LCOE, payback, and NPV.
    """
    cfg = MicrogridInput(
        pv_kwp=pv_kwp,
        bess_kwh=bess_kwh,
        dg_rated_kw=dg_rated_kw,
        load_avg_kw=load_avg_kw,
        diesel_price_usd_per_l=diesel_price_usd_per_l,
        psh_kwh_m2_day=psh_kwh_m2_day,
        pv_performance_ratio=pv_performance_ratio,
        load_archetype=LoadArchetype(load_archetype),
        dispatch_strategy=DispatchStrategy(dispatch_strategy),
        project_lifetime_years=project_lifetime_years,
        discount_rate=discount_rate,
    )
    result = _simulate_microgrid(cfg)
    return _generate_feasibility_brief(result, output_format=output_format)


@mcp.tool()
def estimate_site_solar_yield(
    lat: float,
    lon: float,
    peakpower_kw: float = 1.0,
    loss_pct: float = 14.0,
    startyear: int = 2020,
    endyear: int = 2020,
) -> dict[str, Any]:
    """Estimate site-specific annual solar yield and PSH from EU JRC PVGIS (no API key)."""
    data = fetch_pvgis_hourly_pv(
        lat=lat,
        lon=lon,
        peakpower_kw=peakpower_kw,
        loss_pct=loss_pct,
        startyear=startyear,
        endyear=endyear,
    )
    # Return compact summary without dumping 8,760 raw floats into LLM context
    return {k: v for k, v in data.items() if k != "hourly_pv_kw"}


@mcp.tool()
def evaluate_parallel_genset_staging(
    unit_rated_kw: float,
    num_units: int,
    load_avg_kw: float,
    load_archetype: str = "industrial_camp",
    min_load_ratio: float = 0.30,
    diesel_price_usd_per_l: float = 0.90,
) -> dict[str, Any]:
    """Evaluate diesel fuel savings from staging parallel gensets vs. a single large unit."""
    load_profile = generate_load_profile(load_avg_kw, LoadArchetype(load_archetype))
    return dispatch_parallel_gensets(
        hourly_dg_load_kw=load_profile,
        unit_rated_kw=unit_rated_kw,
        num_units=num_units,
        min_load_ratio=min_load_ratio,
        diesel_price_usd_per_l=diesel_price_usd_per_l,
    )
