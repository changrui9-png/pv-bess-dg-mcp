"""Engineering feasibility brief formatter for off-grid PV-BESS-DG microgrids.

Turns a :class:`MicrogridSimulationResult` into a structured, exportable
technical summary (Markdown or JSON) suitable for proposal documents.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from pv_bess_dg_mcp.models import MicrogridSimulationResult


class ComparisonRow(BaseModel):
    """A single diesel-only vs. hybrid comparison line in the brief."""

    metric: str
    diesel_only: str
    hybrid: str
    improvement: str


class FeasibilityBrief(BaseModel):
    """Structured engineering feasibility summary for a microgrid proposal."""

    title: str
    load_archetype: str
    capacity: dict[str, float]
    key_metrics: dict[str, float | None]
    comparison: list[ComparisonRow]
    notes: list[str]


def _f(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f}"


def build_feasibility_brief(
    result: MicrogridSimulationResult,
    *,
    title: str = "Off-grid PV-BESS-DG feasibility brief",
) -> FeasibilityBrief:
    """Build a structured feasibility brief from a completed simulation result."""
    cfg = result.config
    energy = result.energy
    fin = result.financials

    capacity = {
        "pv_kwp": cfg.pv_kwp,
        "bess_kwh": cfg.bess_kwh,
        "bess_kw": cfg.effective_bess_kw,
        "dg_rated_kw": cfg.dg_rated_kw,
    }

    key_metrics: dict[str, float | None] = {
        "annual_load_kwh": energy.annual_load_kwh,
        "renewable_fraction": energy.renewable_fraction,
        "annual_diesel_saved_liters": energy.annual_diesel_saved_liters,
        "annual_co2_reduction_tonnes": energy.annual_co2_reduction_tonnes,
        "lcoe_usd_per_kwh": fin.lcoe_usd_per_kwh,
        "baseline_lcoe_usd_per_kwh": fin.baseline_lcoe_usd_per_kwh,
        "npv_savings_usd": fin.npv_savings_usd,
        "simple_payback_years": fin.simple_payback_years,
    }

    diesel_saved = energy.annual_diesel_saved_liters
    saved_pct = (
        100.0 * diesel_saved / energy.baseline_dg_only_diesel_liters
        if energy.baseline_dg_only_diesel_liters > 0.0
        else 0.0
    )
    lcoe_delta = fin.baseline_lcoe_usd_per_kwh - fin.lcoe_usd_per_kwh
    lcoe_delta_pct = (
        100.0 * lcoe_delta / fin.baseline_lcoe_usd_per_kwh
        if fin.baseline_lcoe_usd_per_kwh > 0.0
        else 0.0
    )
    payback = (
        f"{fin.simple_payback_years:.2f} yr" if fin.simple_payback_years is not None else "n/a"
    )

    comparison = [
        ComparisonRow(
            metric="Installed PV (kWp)",
            diesel_only="0",
            hybrid=_f(cfg.pv_kwp, 1),
            improvement="+solar",
        ),
        ComparisonRow(
            metric="Installed BESS (kWh)",
            diesel_only="0",
            hybrid=_f(cfg.bess_kwh, 1),
            improvement="+storage",
        ),
        ComparisonRow(
            metric="Annual diesel (L)",
            diesel_only=_f(energy.baseline_dg_only_diesel_liters, 0),
            hybrid=_f(energy.annual_diesel_liters, 0),
            improvement=f"-{_f(diesel_saved, 0)} ({saved_pct:.1f}%)",
        ),
        ComparisonRow(
            metric="Annual CO2 (t)",
            diesel_only=_f(
                energy.baseline_dg_only_diesel_liters * cfg.co2_kg_per_l_diesel / 1000.0,
                1,
            ),
            hybrid=_f(
                energy.baseline_dg_only_diesel_liters * cfg.co2_kg_per_l_diesel / 1000.0
                - energy.annual_co2_reduction_tonnes,
                1,
            ),
            improvement=f"-{_f(energy.annual_co2_reduction_tonnes, 1)}",
        ),
        ComparisonRow(
            metric="LCOE (USD/kWh)",
            diesel_only=f"{fin.baseline_lcoe_usd_per_kwh:.4f}",
            hybrid=f"{fin.lcoe_usd_per_kwh:.4f}",
            improvement=f"-{lcoe_delta:.4f} ({lcoe_delta_pct:.1f}%)",
        ),
        ComparisonRow(
            metric="NPV total cost (USD)",
            diesel_only=_f(fin.baseline_npv_total_cost_usd, 0),
            hybrid=_f(fin.npv_total_cost_usd, 0),
            improvement=f"+{_f(fin.npv_savings_usd, 0)} savings",
        ),
        ComparisonRow(
            metric="Simple payback",
            diesel_only="n/a",
            hybrid=payback,
            improvement="—",
        ),
    ]

    notes = [
        f"Dispatch strategy: {cfg.dispatch_strategy.value}; project lifetime "
        f"{cfg.project_lifetime_years} yr at {cfg.discount_rate:.1%} discount rate.",
        "Diesel baseline assumes an equivalent DG-only supply of the same served load.",
        "Figures are model estimates from an 8,760-hour chronological simulation.",
    ]

    return FeasibilityBrief(
        title=title,
        load_archetype=cfg.load_archetype.value,
        capacity=capacity,
        key_metrics=key_metrics,
        comparison=comparison,
        notes=notes,
    )


def render_brief_markdown(brief: FeasibilityBrief) -> str:
    """Render a :class:`FeasibilityBrief` as a Markdown report with a comparison table."""
    lines = [
        f"# {brief.title}",
        "",
        f"**Load archetype:** {brief.load_archetype}",
        "",
        "## Capacity configuration",
        "",
        "| Parameter | Value |",
        "| --- | ---: |",
        f"| Solar PV (kWp) | {_f(brief.capacity['pv_kwp'], 1)} |",
        f"| BESS energy (kWh) | {_f(brief.capacity['bess_kwh'], 1)} |",
        f"| BESS power (kW) | {_f(brief.capacity['bess_kw'], 1)} |",
        f"| Diesel generator (kW) | {_f(brief.capacity['dg_rated_kw'], 1)} |",
        "",
        "## Key metrics",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Renewable fraction | {brief.key_metrics['renewable_fraction']:.1%} |",
        f"| Annual diesel saved (L) | {_f(brief.key_metrics['annual_diesel_saved_liters'], 0)} |",
        f"| Annual CO2 reduction (t) | {_f(brief.key_metrics['annual_co2_reduction_tonnes'], 1)} |",
        f"| LCOE (USD/kWh) | {brief.key_metrics['lcoe_usd_per_kwh']:.4f} |",
        f"| NPV savings (USD) | {_f(brief.key_metrics['npv_savings_usd'], 0)} |",
        f"| Simple payback | {brief.key_metrics['simple_payback_years']} yr |",
        "",
        "## Diesel-only vs. hybrid comparison",
        "",
        "| Metric | Diesel-only | PV+BESS+DG | Improvement |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in brief.comparison:
        lines.append(f"| {row.metric} | {row.diesel_only} | {row.hybrid} | {row.improvement} |")
    lines.extend(["", "## Notes", ""])
    lines.extend(f"- {note}" for note in brief.notes)
    return "\n".join(lines)


def generate_feasibility_brief(
    result: MicrogridSimulationResult,
    *,
    output_format: str = "markdown",
    title: str = "Off-grid PV-BESS-DG feasibility brief",
) -> str | dict[str, Any]:
    """Export a simulation result as a structured Markdown or JSON feasibility brief."""
    brief = build_feasibility_brief(result, title=title)
    fmt = output_format.lower()
    if fmt == "markdown":
        return render_brief_markdown(brief)
    if fmt == "json":
        return brief.model_dump(mode="json")
    raise ValueError(f"Unsupported output_format {output_format!r}; use 'markdown' or 'json'.")
