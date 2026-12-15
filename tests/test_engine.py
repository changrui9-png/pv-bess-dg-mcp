"""Unit tests for profiles, Pydantic validation, dispatch engine, and optimizer."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from pv_bess_dg_mcp.engine import (
    compare_dispatch_strategies,
    optimize_microgrid_sizing,
    simulate_microgrid,
    willans_fuel_liters,
)
from pv_bess_dg_mcp.models import (
    HOURS_PER_YEAR,
    DispatchStrategy,
    LoadArchetype,
    MicrogridInput,
)
from pv_bess_dg_mcp.profiles import generate_load_profile, generate_pv_profile


@pytest.mark.parametrize("archetype", list(LoadArchetype))
def test_load_profile_energy_conservation(archetype: LoadArchetype) -> None:
    avg_kw = 250.0
    profile = generate_load_profile(avg_kw, archetype)
    assert len(profile) == HOURS_PER_YEAR
    assert all(val > 0.0 for val in profile)
    assert sum(profile) == pytest.approx(avg_kw * HOURS_PER_YEAR, rel=1e-9)


def test_pv_profile_energy_conservation() -> None:
    pv_kwp = 600.0
    psh = 6.0
    pr = 0.80
    profile = generate_pv_profile(pv_kwp, psh_kwh_m2_day=psh, performance_ratio=pr)
    assert len(profile) == HOURS_PER_YEAR
    assert all(val >= 0.0 for val in profile)
    expected_annual_kwh = pv_kwp * psh * 365.0 * pr
    assert sum(profile) == pytest.approx(expected_annual_kwh, rel=1e-9)
    # Nighttime hours (e.g. midnight) should produce zero PV
    assert profile[0] == 0.0
    assert profile[23] == 0.0


def test_soc_bounds_validation() -> None:
    with pytest.raises(ValidationError, match="bess_soc_max"):
        MicrogridInput(bess_soc_min=0.80, bess_soc_max=0.80)

    with pytest.raises(ValidationError, match="bess_soc_max"):
        MicrogridInput(bess_soc_min=0.85, bess_soc_max=0.20)


def test_dg_only_baseline_consistency() -> None:
    cfg = MicrogridInput(
        pv_kwp=0.0,
        bess_kwh=0.0,
        dg_rated_kw=500.0,
        load_avg_kw=250.0,
        diesel_price_usd_per_l=0.90,
        psh_kwh_m2_day=6.0,
    )
    res = simulate_microgrid(cfg)
    assert res.energy.annual_pv_generation_kwh == 0.0
    assert res.energy.renewable_fraction == 0.0
    assert res.energy.dg_operating_hours == HOURS_PER_YEAR
    assert res.energy.annual_diesel_saved_liters == pytest.approx(0.0, abs=1e-6)
    assert res.energy.annual_diesel_liters == pytest.approx(
        res.energy.baseline_dg_only_diesel_liters, rel=1e-9
    )
    assert res.financials.lcoe_usd_per_kwh == pytest.approx(
        res.financials.baseline_lcoe_usd_per_kwh, rel=1e-9
    )
    assert res.financials.bess_replacement_npv_usd == 0.0


def test_hybrid_pv_bess_dg_reduces_fuel_and_lcoe() -> None:
    cfg = MicrogridInput(
        pv_kwp=600.0,
        bess_kwh=1200.0,
        dg_rated_kw=500.0,
        load_avg_kw=250.0,
        diesel_price_usd_per_l=0.90,
        psh_kwh_m2_day=6.0,
    )
    res = simulate_microgrid(cfg)
    assert res.energy.renewable_fraction > 0.35
    assert res.energy.annual_diesel_saved_liters > 200_000.0
    assert res.energy.annual_co2_reduction_tonnes > 500.0
    assert res.financials.lcoe_usd_per_kwh < res.financials.baseline_lcoe_usd_per_kwh
    assert res.financials.npv_savings_usd > 0.0
    assert res.financials.bess_replacement_npv_usd > 0.0
    assert res.financials.simple_payback_years is not None
    assert 0.5 < res.financials.simple_payback_years < 10.0


def test_cycle_charging_achieves_higher_dg_load_factor_than_load_following() -> None:
    cfg = MicrogridInput(
        pv_kwp=600.0,
        bess_kwh=1200.0,
        dg_rated_kw=500.0,
        load_avg_kw=250.0,
        diesel_price_usd_per_l=0.90,
        psh_kwh_m2_day=6.0,
    )
    comp = compare_dispatch_strategies(cfg)
    assert (
        comp.cycle_charging.energy.dg_avg_load_factor
        > comp.load_following.energy.dg_avg_load_factor
    )
    assert (
        comp.cycle_charging.energy.dg_operating_hours
        < comp.load_following.energy.dg_operating_hours
    )
    assert comp.recommended_strategy in (
        DispatchStrategy.load_following,
        DispatchStrategy.cycle_charging,
    )


def test_optimize_microgrid_sizing_beats_dg_baseline() -> None:
    base_cfg = MicrogridInput(
        pv_kwp=0.0,
        bess_kwh=0.0,
        dg_rated_kw=500.0,
        load_avg_kw=250.0,
        diesel_price_usd_per_l=0.90,
        psh_kwh_m2_day=6.0,
    )
    opt = optimize_microgrid_sizing(
        base_cfg,
        pv_kwp_grid=[0.0, 500.0, 1000.0],
        bess_kwh_grid=[0.0, 1000.0, 2000.0],
        top_n=3,
    )
    assert opt.candidates_evaluated == 9
    assert len(opt.top_candidates) == 3
    assert opt.best.config.pv_kwp > 0.0
    assert opt.best.financials.lcoe_usd_per_kwh < opt.baseline_dg_only.financials.lcoe_usd_per_kwh


def test_willans_fuel_curve() -> None:
    assert willans_fuel_liters(0.0, 500.0) == 0.0
    expected_full = 0.08145 * 500.0 + 0.246 * 500.0
    assert willans_fuel_liters(500.0, 500.0) == pytest.approx(expected_full, rel=1e-9)
