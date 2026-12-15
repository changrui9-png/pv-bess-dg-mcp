"""Smoke tests for the CLI and FastMCP server tool functions."""

from __future__ import annotations

import json

import pytest

from pv_bess_dg_mcp import server
from pv_bess_dg_mcp.cli import main


def test_cli_simulate_outputs_json(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "simulate",
            "--pv-kwp", "600",
            "--bess-kwh", "1200",
            "--dg-kw", "500",
            "--load-kw", "250",
            "--diesel-price", "0.90",
            "--psh", "6.0",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["financials"]["lcoe_usd_per_kwh"] > 0.0
    assert payload["energy"]["annual_diesel_saved_liters"] > 0.0


def test_server_tool_functions() -> None:
    sim = server.simulate_microgrid(
        pv_kwp=600.0, bess_kwh=1200.0, dg_rated_kw=500.0, load_avg_kw=250.0, psh_kwh_m2_day=6.0
    )
    assert sim["financials"]["lcoe_usd_per_kwh"] < sim["financials"]["baseline_lcoe_usd_per_kwh"]

    staging = server.evaluate_parallel_genset_staging(
        unit_rated_kw=200.0, num_units=3, load_avg_kw=250.0
    )
    assert staging["fuel_saved_liters"] > 0.0

    comp = server.compare_dispatch_strategies(
        pv_kwp=600.0, bess_kwh=1200.0, dg_rated_kw=500.0, load_avg_kw=250.0
    )
    assert comp["recommended_strategy"] in ("load_following", "cycle_charging")
