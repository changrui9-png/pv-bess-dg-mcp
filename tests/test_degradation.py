"""Tests for BESS cycle/calendar degradation and its economic impact."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from pv_bess_dg_mcp.engine import (
    average_bess_capacity_retention,
    bess_capacity_retention,
    simulate_microgrid,
)
from pv_bess_dg_mcp.models import MicrogridInput

BASE = dict(
    pv_kwp=600.0,
    bess_kwh=1200.0,
    dg_rated_kw=500.0,
    load_avg_kw=250.0,
    psh_kwh_m2_day=6.0,
)


def test_default_fade_preserves_baseline_economics() -> None:
    res = simulate_microgrid(MicrogridInput(**BASE))
    fin = res.financials
    assert fin.bess_capacity_retention_eol == 1.0
    assert fin.bess_effective_capacity_kwh == pytest.approx(1200.0)
    assert fin.bess_degradation_cost_npv_usd == 0.0
    assert fin.lcoe_usd_per_kwh == pytest.approx(fin.lcoe_usd_per_kwh)


def test_retention_curve_is_monotonic_and_floored() -> None:
    cfg = MicrogridInput(
        **BASE,
        bess_cycle_fade_per_efc=0.00015,
        bess_calendar_fade_per_year=0.01,
        bess_min_capacity_retention=0.70,
    )
    efc = 100.0
    values = [bess_capacity_retention(cfg, efc, yr) for yr in range(0, 21)]
    assert values[0] == 1.0
    assert all(a >= b for a, b in zip(values, values[1:], strict=False))
    assert values[-1] >= 0.70
    assert values[-1] < values[0]


def test_average_retention_between_floor_and_one() -> None:
    cfg = MicrogridInput(**BASE, bess_calendar_fade_per_year=0.02)
    avg = average_bess_capacity_retention(cfg, annual_efc=100.0)
    assert 0.70 < avg < 1.0


def test_degradation_worsens_lcoe_and_npv_savings() -> None:
    nod = simulate_microgrid(MicrogridInput(**BASE))
    deg = simulate_microgrid(
        MicrogridInput(
            **BASE,
            bess_cycle_fade_per_efc=0.00015,
            bess_calendar_fade_per_year=0.01,
        )
    )
    assert deg.financials.lcoe_usd_per_kwh > nod.financials.lcoe_usd_per_kwh
    assert deg.financials.npv_savings_usd < nod.financials.npv_savings_usd
    assert deg.financials.bess_degradation_cost_npv_usd > 0.0
    assert deg.financials.bess_capacity_retention_eol < 1.0
    assert deg.financials.bess_effective_capacity_kwh < 1200.0
    # Energy dispatch itself is unchanged; degradation is an economic overlay.
    assert deg.energy.annual_diesel_liters == pytest.approx(nod.energy.annual_diesel_liters)


def test_cycle_fade_scales_with_efc() -> None:
    cfg = MicrogridInput(**BASE, bess_cycle_fade_per_efc=0.00015)
    low = bess_capacity_retention(cfg, annual_efc=50.0, year=10)
    high = bess_capacity_retention(cfg, annual_efc=200.0, year=10)
    assert high < low


def test_no_bess_retention_is_one() -> None:
    cfg = MicrogridInput(pv_kwp=600.0, bess_kwh=0.0, dg_rated_kw=500.0, load_avg_kw=250.0)
    assert average_bess_capacity_retention(cfg, annual_efc=0.0) == 1.0


def test_fade_rate_bounds_validation() -> None:
    with pytest.raises(ValidationError, match="bess_cycle_fade_per_efc"):
        MicrogridInput(**BASE, bess_cycle_fade_per_efc=0.5)
    with pytest.raises(ValidationError, match="bess_calendar_fade_per_year"):
        MicrogridInput(**BASE, bess_calendar_fade_per_year=0.5)
