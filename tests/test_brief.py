"""Tests for the engineering feasibility brief generator."""

from __future__ import annotations

import json

import pytest

from pv_bess_dg_mcp.brief import (
    build_feasibility_brief,
    generate_feasibility_brief,
    render_brief_markdown,
)
from pv_bess_dg_mcp.engine import simulate_microgrid
from pv_bess_dg_mcp.models import LoadArchetype, MicrogridInput
from pv_bess_dg_mcp.server import generate_feasibility_brief as tool_generate_brief


@pytest.fixture()
def result() -> object:
    cfg = MicrogridInput(
        pv_kwp=600.0,
        bess_kwh=1200.0,
        dg_rated_kw=500.0,
        load_avg_kw=250.0,
        psh_kwh_m2_day=6.0,
        load_archetype=LoadArchetype.industrial_camp,
    )
    return simulate_microgrid(cfg)


def test_brief_structure_contains_required_metrics(result: object) -> None:
    brief = build_feasibility_brief(result)  # type: ignore[arg-type]
    assert brief.capacity["pv_kwp"] == 600.0
    assert brief.capacity["bess_kwh"] == 1200.0
    assert brief.key_metrics["annual_diesel_saved_liters"] > 0.0
    assert brief.key_metrics["annual_co2_reduction_tonnes"] > 0.0
    metric_names = {row.metric for row in brief.comparison}
    assert {"LCOE (USD/kWh)", "NPV total cost (USD)", "Simple payback"} <= metric_names


def test_markdown_output_has_comparison_table(result: object) -> None:
    text = generate_feasibility_brief(result, output_format="markdown")  # type: ignore[arg-type]
    assert isinstance(text, str)
    assert "# Off-grid PV-BESS-DG feasibility brief" in text
    assert "| Metric | Diesel-only | PV+BESS+DG | Improvement |" in text
    assert "LCOE (USD/kWh)" in text


def test_json_output_is_serializable(result: object) -> None:
    payload = generate_feasibility_brief(result, output_format="JSON")  # type: ignore[arg-type]
    assert isinstance(payload, dict)
    rendered = json.dumps(payload)
    assert "key_metrics" in rendered
    assert "comparison" in rendered
    assert payload["load_archetype"] == "industrial_camp"


def test_invalid_format_raises(result: object) -> None:
    with pytest.raises(ValueError, match="Unsupported output_format"):
        generate_feasibility_brief(result, output_format="yaml")  # type: ignore[arg-type]


def test_markdown_render_matches_builder(result: object) -> None:
    brief = build_feasibility_brief(result)  # type: ignore[arg-type]
    assert render_brief_markdown(brief) == generate_feasibility_brief(
        result, output_format="markdown"  # type: ignore[arg-type]
    )


def test_server_tool_registered_and_works() -> None:
    md = tool_generate_brief(
        pv_kwp=600.0,
        bess_kwh=1200.0,
        dg_rated_kw=500.0,
        load_avg_kw=250.0,
        output_format="markdown",
    )
    assert isinstance(md, str) and "Diesel-only" in md
    js = tool_generate_brief(
        pv_kwp=600.0,
        bess_kwh=1200.0,
        dg_rated_kw=500.0,
        load_avg_kw=250.0,
        output_format="json",
    )
    assert isinstance(js, dict) and js["key_metrics"]["lcoe_usd_per_kwh"] > 0.0
