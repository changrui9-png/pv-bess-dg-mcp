"""FastMCP server exposing off-grid PV-BESS-DG microgrid engineering tools."""

from __future__ import annotations

from typing import Annotated, Any

try:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP
except ImportError:  # mcp 2.x renamed FastMCP -> MCPServer with a compatible API
    from mcp.server.mcpserver import MCPServer as FastMCP

from mcp.types import ToolAnnotations
from pydantic import Field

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

# All tools are read-only engineering calculations. Only the PVGIS lookup leaves
# the local process (it performs an HTTPS request to the EU JRC PVGIS service).
_READ_ONLY = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)
_PVGIS_LOOKUP = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=True,
)

# Reusable, schema-visible parameter descriptions. These are part of each tool's
# JSON Schema so MCP clients can pass correct units, ranges, and defaults.
PvKwp = Annotated[
    float,
    Field(description="Installed solar PV capacity in kWp (>= 0). Use 0 for diesel-only."),
]
BessKwh = Annotated[
    float,
    Field(description="Nominal battery energy capacity in kWh (>= 0). Use 0 for no storage."),
]
DgRatedKw = Annotated[
    float,
    Field(description="Rated diesel generator capacity in kW (>= 0)."),
]
LoadAvgKw = Annotated[
    float,
    Field(description="Annual average site load in kW (> 0)."),
]
DieselPrice = Annotated[
    float,
    Field(description="Diesel fuel price in USD per liter. Default 0.90."),
]
Psh = Annotated[
    float,
    Field(
        description=(
            "Daily peak-sun-hours in kWh/m2/day for the synthetic PV profile. Default 5.5."
        )
    ),
]
PerformanceRatio = Annotated[
    float,
    Field(
        description=(
            "PV performance ratio in (0, 1], covering temperature, soiling, and inverter "
            "losses. Default 0.80."
        )
    ),
]
LoadArchetypeParam = Annotated[
    str,
    Field(
        description=(
            "Synthetic load-shape preset: 'industrial_camp' (default), "
            "'telecom_base', or 'commercial_facility'."
        )
    ),
]
DispatchStrategyParam = Annotated[
    str,
    Field(
        description=(
            "Dispatch rule: 'load_following' (default, battery follows net load) or "
            "'cycle_charging' (generator charges battery to a setpoint SoC)."
        )
    ),
]


@mcp.tool(annotations=_READ_ONLY)
def simulate_microgrid(
    pv_kwp: PvKwp,
    bess_kwh: BessKwh,
    dg_rated_kw: DgRatedKw,
    load_avg_kw: LoadAvgKw,
    diesel_price_usd_per_l: DieselPrice = 0.90,
    psh_kwh_m2_day: Psh = 5.5,
    pv_performance_ratio: PerformanceRatio = 0.80,
    load_archetype: LoadArchetypeParam = "industrial_camp",
    dispatch_strategy: DispatchStrategyParam = "load_following",
    bess_soc_min: Annotated[
        float,
        Field(description="Minimum allowed battery state of charge in [0, 1). Default 0.15."),
    ] = 0.15,
    bess_soc_max: Annotated[
        float,
        Field(description="Maximum allowed battery state of charge in (0, 1]. Default 0.95."),
    ] = 0.95,
    dg_min_load_ratio: Annotated[
        float,
        Field(
            description=(
                "Minimum stable diesel generator loading fraction in [0, 1]. Default 0.30."
            )
        ),
    ] = 0.30,
    project_lifetime_years: Annotated[
        int,
        Field(description="Economic project lifetime in years (1-50). Default 20."),
    ] = 20,
    discount_rate: Annotated[
        float,
        Field(description="Annual discount rate for NPV and LCOE (0-0.5). Default 0.08 = 8%."),
    ] = 0.08,
) -> dict[str, Any]:
    """Run an 8,760-hour chronological PV-BESS-DG microgrid simulation with LCOE economics.

    Use this when the candidate PV, battery, and generator sizes are already known
    and you need full technical and financial results: hourly priority dispatch
    (PV -> BESS -> diesel), energy balance, diesel fuel use, CO2 reduction, net
    present cost, LCOE, and simple payback against a diesel-only baseline.

    Prefer `optimize_microgrid_sizing` when PV/BESS sizes are unknown, and
    `generate_feasibility_brief` when you need a human-readable report instead of
    raw JSON.

    Behavior: pure local computation; read-only, deterministic, and idempotent.
    No network calls, credentials, or external side effects. Load and PV profiles
    are synthetic archetype profiles derived from `load_avg_kw` and
    `psh_kwh_m2_day`. Diesel fuel follows the Willans linear model
    (L/h = 0.08145 * P_rated + 0.246 * P_out). All costs are in USD.

    Returns a JSON-serializable dict with `config`, `energy`, and `financials`
    sections; `financials.lcoe_usd_per_kwh` is the headline metric.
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


@mcp.tool(annotations=_READ_ONLY)
def optimize_microgrid_sizing(
    load_avg_kw: LoadAvgKw,
    dg_rated_kw: DgRatedKw,
    diesel_price_usd_per_l: DieselPrice = 0.90,
    psh_kwh_m2_day: Psh = 5.5,
    pv_performance_ratio: PerformanceRatio = 0.80,
    load_archetype: LoadArchetypeParam = "industrial_camp",
    dispatch_strategy: DispatchStrategyParam = "load_following",
    pv_kwp_grid: Annotated[
        list[float] | None,
        Field(
            description=(
                "Optional explicit PV sizes in kWp to evaluate. Omit to use the built-in "
                "search grid."
            )
        ),
    ] = None,
    bess_kwh_grid: Annotated[
        list[float] | None,
        Field(
            description=(
                "Optional explicit BESS sizes in kWh to evaluate. Omit to use the built-in "
                "search grid."
            )
        ),
    ] = None,
    top_n: Annotated[
        int,
        Field(description="Number of lowest-LCOE candidates to return (>= 1). Default 5."),
    ] = 5,
) -> dict[str, Any]:
    """Search PV and BESS capacities to find the lowest-LCOE off-grid microgrid design.

    Use this when the site load and diesel generator size are known but the solar
    and battery sizes are not. It runs a grid search over PV (kWp) and BESS (kWh)
    combinations, simulates each with the 8,760-hour dispatch engine, and ranks
    designs by LCOE against a diesel-only baseline.

    Prefer `simulate_microgrid` for a single known configuration and
    `generate_feasibility_brief` when you need a formatted report for the chosen
    design.

    Behavior: pure local computation; read-only, deterministic, and idempotent.
    No network calls or side effects. Grid search cost grows with
    len(pv_kwp_grid) * len(bess_kwh_grid), so pass compact custom grids for
    interactive use. All costs are in USD.

    Returns a JSON-serializable dict containing `best`, ranked `top_candidates`,
    `baseline_dg_only`, and the search grids that were evaluated.
    """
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


@mcp.tool(annotations=_READ_ONLY)
def compare_dispatch_strategies(
    pv_kwp: PvKwp,
    bess_kwh: BessKwh,
    dg_rated_kw: DgRatedKw,
    load_avg_kw: LoadAvgKw,
    diesel_price_usd_per_l: DieselPrice = 0.90,
    psh_kwh_m2_day: Psh = 5.5,
    load_archetype: LoadArchetypeParam = "industrial_camp",
) -> dict[str, Any]:
    """Compare Load Following vs. Cycle Charging dispatch for one microgrid design.

    Use this when the PV, BESS, and generator sizes are fixed and you want to know
    which diesel dispatch strategy yields lower LCOE, less fuel use, or better
    battery utilization. It simulates the same design twice and returns both
    summaries plus a recommended strategy.

    Prefer `simulate_microgrid` when the dispatch strategy is already decided, or
    `optimize_microgrid_sizing` when the equipment sizes are still open.

    Behavior: pure local computation; read-only, deterministic, and idempotent.
    No network calls or side effects. Uses the Willans linear diesel fuel model
    and the synthetic load/PV profiles for the selected archetype and PSH. All
    costs are in USD.

    Returns a JSON-serializable dict with `load_following`, `cycle_charging`,
    `recommended_strategy`, and the delta in LCOE and annual diesel use.
    """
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


@mcp.tool(annotations=_READ_ONLY)
def generate_feasibility_brief(
    pv_kwp: PvKwp,
    bess_kwh: BessKwh,
    dg_rated_kw: DgRatedKw,
    load_avg_kw: LoadAvgKw,
    output_format: Annotated[
        str,
        Field(description="Report format: 'markdown' (default) or 'json'."),
    ] = "markdown",
    diesel_price_usd_per_l: DieselPrice = 0.90,
    psh_kwh_m2_day: Psh = 5.5,
    pv_performance_ratio: PerformanceRatio = 0.80,
    load_archetype: LoadArchetypeParam = "industrial_camp",
    dispatch_strategy: DispatchStrategyParam = "load_following",
    project_lifetime_years: Annotated[
        int,
        Field(description="Economic project lifetime in years (1-50). Default 20."),
    ] = 20,
    discount_rate: Annotated[
        float,
        Field(description="Annual discount rate for NPV and LCOE (0-0.5). Default 0.08 = 8%."),
    ] = 0.08,
) -> str | dict[str, Any]:
    """Generate a structured Markdown or JSON feasibility brief for a proposed microgrid.

    Use this when you need a decision-ready summary for a known PV/BESS/diesel
    configuration: capacity table, renewable fraction, annual diesel savings, CO2
    reduction, LCOE, simple payback, NPV, and a diesel-only vs. hybrid comparison
    table. It is the best single tool for proposals, engineering review, and
    client-facing summaries.

    Prefer `simulate_microgrid` when you need the full raw time-series and JSON
    model output, or `optimize_microgrid_sizing` when the equipment sizes still
    need to be selected.

    Behavior: pure local computation; read-only, deterministic, and idempotent.
    No network calls or side effects. `output_format='markdown'` returns a string
    with headings and tables; `output_format='json'` returns a structured dict.
    Invalid formats raise ValueError. All costs are in USD.

    Returns the formatted brief (string for Markdown, dict for JSON).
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


@mcp.tool(annotations=_PVGIS_LOOKUP)
def estimate_site_solar_yield(
    lat: Annotated[
        float,
        Field(description="Site latitude in decimal degrees, WGS84 (-90 to 90), e.g. 24.7136."),
    ],
    lon: Annotated[
        float,
        Field(description="Site longitude in decimal degrees, WGS84 (-180 to 180), e.g. 46.6753."),
    ],
    peakpower_kw: Annotated[
        float,
        Field(description="PV array size in kWp used to scale hourly yield. Default 1.0."),
    ] = 1.0,
    loss_pct: Annotated[
        float,
        Field(description="Total system loss percentage in [0, 100). Default 14.0."),
    ] = 14.0,
    startyear: Annotated[
        int,
        Field(description="First year of the PVGIS hourly series request. Default 2020."),
    ] = 2020,
    endyear: Annotated[
        int,
        Field(description="Last year of the PVGIS hourly series request. Default 2020."),
    ] = 2020,
) -> dict[str, Any]:
    """Estimate site-specific annual solar yield and peak-sun-hours from EU JRC PVGIS.

    Use this before sizing a microgrid when you have a site latitude and longitude
    and want real irradiance-derived yield instead of a rule-of-thumb PSH value.
    It calls the public PVGIS v5.2 `seriescalc` endpoint, requires no API key, and
    returns annual yield, specific yield (kWh/kWp/year), equivalent peak-sun-hours,
    and monthly totals. It does not return the 8,760 raw hourly values to keep the
    tool response compact.

    Prefer `simulate_microgrid` with `psh_kwh_m2_day` when you already have a PSH
    estimate or need offline, deterministic results.

    Behavior: read-only, idempotent, and makes one outbound HTTPS request to
    `re.jrc.ec.europa.eu` (open-world). Requires internet access; on timeout,
    network failure, malformed JSON, or short PVGIS responses it raises
    `PVGISUnavailableError` with a readable message. No credentials are used and
    no data is written outside the process.

    Returns a JSON-serializable dict with site coordinates, annual yield, specific
    yield, PSH, and monthly breakdown.
    """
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


@mcp.tool(annotations=_READ_ONLY)
def evaluate_parallel_genset_staging(
    unit_rated_kw: Annotated[
        float,
        Field(description="Rated capacity of each identical genset in kW (> 0)."),
    ],
    num_units: Annotated[
        int,
        Field(description="Number of identical gensets available (>= 1)."),
    ],
    load_avg_kw: LoadAvgKw,
    load_archetype: LoadArchetypeParam = "industrial_camp",
    min_load_ratio: Annotated[
        float,
        Field(description="Minimum stable loading fraction per genset in [0, 1]. Default 0.30."),
    ] = 0.30,
    diesel_price_usd_per_l: DieselPrice = 0.90,
) -> dict[str, Any]:
    """Evaluate fuel savings from staging parallel gensets instead of one large unit.

    Use this when a diesel-only or hybrid site has a highly variable load and you
    want to compare N identical smaller gensets (staged on/off by load) against a
    single oversized generator of the same total capacity. It reports annual fuel
    and cost savings, operating hours, and average loading for both options.

    Prefer `simulate_microgrid` or `generate_feasibility_brief` when the question
    is PV/BESS sizing rather than generator fleet configuration.

    Behavior: pure local computation; read-only, deterministic, and idempotent.
    No network calls or side effects. Uses the synthetic load profile for the
    selected archetype and the Willans linear diesel fuel model for each unit.
    All costs are in USD.

    Returns a JSON-serializable dict with single-large-unit vs. staged-parallel
    fuel use, fuel saved (liters and percent), and annual fuel cost saved.
    """
    load_profile = generate_load_profile(load_avg_kw, LoadArchetype(load_archetype))
    return dispatch_parallel_gensets(
        hourly_dg_load_kw=load_profile,
        unit_rated_kw=unit_rated_kw,
        num_units=num_units,
        min_load_ratio=min_load_ratio,
        diesel_price_usd_per_l=diesel_price_usd_per_l,
    )
