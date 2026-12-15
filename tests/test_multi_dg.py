"""Unit tests for parallel multi-genset staging fuel savings."""

from __future__ import annotations

import pytest

from pv_bess_dg_mcp.models import LoadArchetype
from pv_bess_dg_mcp.multi_dg import dispatch_parallel_gensets
from pv_bess_dg_mcp.profiles import generate_load_profile


def test_parallel_gensets_save_fuel_at_partial_load() -> None:
    # Average 250 kW load served by either 3x200 kW staged or 1x600 kW single unit
    load_profile = generate_load_profile(250.0, LoadArchetype.commercial_facility)
    result = dispatch_parallel_gensets(
        hourly_dg_load_kw=load_profile,
        unit_rated_kw=200.0,
        num_units=3,
        min_load_ratio=0.30,
        diesel_price_usd_per_l=0.90,
    )

    assert result["total_rated_kw"] == 600.0
    assert result["staged_parallel_fuel_liters"] < result["single_large_fuel_liters"]
    assert result["fuel_saved_liters"] > 0.0
    assert result["fuel_savings_pct"] > 5.0
    assert result["annual_fuel_cost_saved_usd"] > 0.0
    assert result["staged_avg_unit_load_factor"] > result["single_avg_load_factor"]
    assert result["unmet_load_kwh"] == 0.0


def test_parallel_gensets_validation() -> None:
    with pytest.raises(ValueError, match="num_units"):
        dispatch_parallel_gensets([100.0] * 24, unit_rated_kw=200.0, num_units=1)
