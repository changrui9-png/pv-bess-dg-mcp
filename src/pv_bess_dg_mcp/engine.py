"""8,760-hour chronological PV-BESS-DG dispatch engine, optimizer, and economics."""

from __future__ import annotations

import math

from pv_bess_dg_mcp.models import (
    HOURS_PER_YEAR,
    DispatchStrategy,
    EnergyBalanceSummary,
    FinancialSummary,
    MicrogridInput,
    MicrogridSimulationResult,
    OptimizationCandidate,
    OptimizationResult,
    StrategyComparisonResult,
)
from pv_bess_dg_mcp.profiles import generate_load_profile, generate_pv_profile


def willans_fuel_liters(
    p_out_kw: float,
    p_rated_kw: float,
    a: float = 0.08145,
    b: float = 0.246,
) -> float:
    """Compute hourly diesel fuel consumption (L/h) via the Willans linear model.

    Fuel = a * P_rated + b * P_out when P_out > 0, else 0.
    """
    if p_out_kw <= 0.0:
        return 0.0
    return a * p_rated_kw + b * p_out_kw


def present_value_factor(discount_rate: float, lifetime_years: int) -> float:
    """Compute the annuity present value factor over ``lifetime_years``."""
    if discount_rate <= 0.0:
        return float(lifetime_years)
    return (1.0 - (1.0 + discount_rate) ** (-lifetime_years)) / discount_rate


def bess_capacity_retention(
    config: MicrogridInput,
    annual_efc: float,
    year: int,
) -> float:
    """Return the fraction of usable BESS capacity remaining at the end of ``year``.

    Combines cycle aging (``bess_cycle_fade_per_efc`` times annual equivalent
    full cycles) and calendar aging (``bess_calendar_fade_per_year``), floored
    at ``bess_min_capacity_retention``. With both fade rates at their default
    of zero, this returns 1.0 for every year.
    """
    per_year_cycle_fade = config.bess_cycle_fade_per_efc * max(0.0, annual_efc)
    per_year_fade = min(1.0, per_year_cycle_fade + config.bess_calendar_fade_per_year)
    return max(config.bess_min_capacity_retention, (1.0 - per_year_fade) ** year)


def average_bess_capacity_retention(config: MicrogridInput, annual_efc: float) -> float:
    """Compute mean usable-capacity fraction across the project lifetime."""
    if config.bess_kwh <= 0.0:
        return 1.0
    total = sum(
        bess_capacity_retention(config, annual_efc, yr)
        for yr in range(1, config.project_lifetime_years + 1)
    )
    return total / config.project_lifetime_years


def _build_profiles(config: MicrogridInput) -> tuple[list[float], list[float]]:
    if config.custom_load_kw is not None:
        load_profile = list(config.custom_load_kw)
    else:
        load_profile = generate_load_profile(config.load_avg_kw, config.load_archetype)

    if config.custom_pv_per_kwp is not None:
        pv_profile = [val * config.pv_kwp for val in config.custom_pv_per_kwp]
    else:
        pv_profile = generate_pv_profile(
            config.pv_kwp,
            config.psh_kwh_m2_day,
            config.pv_performance_ratio,
        )

    return load_profile, pv_profile


def _run_chronological_dispatch(
    config: MicrogridInput,
    load_profile: list[float],
    pv_profile: list[float],
) -> dict[str, float | int]:
    """Execute the 8,760-hour chronological dispatch loop."""
    has_bess = config.bess_kwh > 0.0 and config.effective_bess_kw > 0.0
    bess_kw = config.effective_bess_kw
    eta_c = math.sqrt(config.bess_roundtrip_efficiency)
    eta_d = math.sqrt(config.bess_roundtrip_efficiency)

    soc_min_kwh = config.bess_kwh * config.bess_soc_min
    soc_max_kwh = config.bess_kwh * config.bess_soc_max
    soc_kwh = min(max(config.bess_kwh * config.bess_soc_init, soc_min_kwh), soc_max_kwh)
    cc_setpoint_kwh = min(
        max(config.bess_kwh * config.cycle_charging_setpoint_soc, soc_min_kwh),
        soc_max_kwh,
    )

    dg_rated = config.dg_rated_kw
    dg_min_kw = dg_rated * config.dg_min_load_ratio
    cc_charging = False

    total_load = 0.0
    total_pv_gen = 0.0
    total_pv_used = 0.0
    total_pv_curtailed = 0.0
    total_bess_charge = 0.0
    total_bess_discharge = 0.0
    total_dg_gen = 0.0
    total_unmet = 0.0
    total_diesel_l = 0.0
    dg_op_hours = 0

    for h in range(HOURS_PER_YEAR):
        load = max(0.0, load_profile[h])
        pv = max(0.0, pv_profile[h])
        total_load += load
        total_pv_gen += pv

        # 1. Serve load directly from PV
        pv_to_load = min(pv, load)
        excess_pv = pv - pv_to_load
        net_load = load - pv_to_load

        # 2. Charge BESS with excess PV
        pv_to_bess = 0.0
        if excess_pv > 0.0 and has_bess:
            max_charge_ac = min(bess_kw, max(0.0, (soc_max_kwh - soc_kwh) / eta_c))
            pv_to_bess = min(excess_pv, max_charge_ac)
            soc_kwh += pv_to_bess * eta_c
            total_bess_charge += pv_to_bess
            if soc_kwh >= cc_setpoint_kwh - 1e-9:
                cc_charging = False

        curtailed = excess_pv - pv_to_bess
        total_pv_used += pv_to_load + pv_to_bess
        total_pv_curtailed += curtailed

        # 3. Meet remaining net_load using BESS and/or DG
        if net_load <= 1e-12:
            if cc_charging and has_bess and soc_kwh < cc_setpoint_kwh - 1e-9:
                # PV fully covered the load; pause DG cycle charging while sun is out
                cc_charging = False
            continue

        dg_out = 0.0

        if config.dispatch_strategy == DispatchStrategy.load_following:
            # BESS discharges first
            bess_dis = 0.0
            if has_bess:
                max_dis_ac = min(bess_kw, max(0.0, (soc_kwh - soc_min_kwh) * eta_d))
                bess_dis = min(net_load, max_dis_ac)
                soc_kwh -= bess_dis / eta_d
                total_bess_discharge += bess_dis

            deficit = net_load - bess_dis
            if deficit > 1e-9:
                if deficit > dg_rated:
                    dg_out = dg_rated
                    total_unmet += deficit - dg_rated
                else:
                    dg_out = max(deficit, dg_min_kw)
                    dg_surplus = dg_out - deficit
                    if dg_surplus > 1e-9 and has_bess:
                        max_charge_ac = min(bess_kw, max(0.0, (soc_max_kwh - soc_kwh) / eta_c))
                        dg_to_bess = min(dg_surplus, max_charge_ac)
                        soc_kwh += dg_to_bess * eta_c
                        total_bess_charge += dg_to_bess
        else:
            # Cycle Charging (CC) strategy
            max_dis_ac = (
                min(bess_kw, max(0.0, (soc_kwh - soc_min_kwh) * eta_d)) if has_bess else 0.0
            )
            if not cc_charging and max_dis_ac >= net_load - 1e-9:
                # BESS alone can satisfy net_load without starting DG
                bess_dis = net_load
                soc_kwh -= bess_dis / eta_d
                total_bess_discharge += bess_dis
            else:
                # Start or continue DG at high loading to serve net_load and recharge BESS
                if has_bess and soc_kwh < cc_setpoint_kwh - 1e-9:
                    cc_charging = True

                if net_load > dg_rated:
                    dg_out = dg_rated
                    remaining = net_load - dg_rated
                    bess_dis = min(remaining, max_dis_ac)
                    if bess_dis > 0.0:
                        soc_kwh -= bess_dis / eta_d
                        total_bess_discharge += bess_dis
                    total_unmet += max(0.0, remaining - bess_dis)
                else:
                    target_charge_ac = 0.0
                    if has_bess and cc_charging and soc_kwh < cc_setpoint_kwh - 1e-9:
                        headroom_ac = (cc_setpoint_kwh - soc_kwh) / eta_c
                        target_charge_ac = min(bess_kw, max(0.0, headroom_ac))
                    desired_dg = min(dg_rated, max(net_load + target_charge_ac, dg_min_kw))
                    dg_out = desired_dg
                    dg_surplus = dg_out - net_load
                    if dg_surplus > 1e-9 and has_bess:
                        max_charge_ac = min(bess_kw, max(0.0, (soc_max_kwh - soc_kwh) / eta_c))
                        dg_to_bess = min(dg_surplus, max_charge_ac)
                        soc_kwh += dg_to_bess * eta_c
                        total_bess_charge += dg_to_bess
                    if not has_bess or soc_kwh >= cc_setpoint_kwh - 1e-6:
                        cc_charging = False

        if dg_out > 1e-9:
            dg_op_hours += 1
            total_dg_gen += dg_out
            total_diesel_l += willans_fuel_liters(
                dg_out,
                dg_rated,
                config.dg_willans_a,
                config.dg_willans_b,
            )

    return {
        "annual_load_kwh": total_load,
        "annual_pv_generation_kwh": total_pv_gen,
        "annual_pv_used_kwh": total_pv_used,
        "annual_pv_curtailed_kwh": total_pv_curtailed,
        "annual_bess_charge_kwh": total_bess_charge,
        "annual_bess_discharge_kwh": total_bess_discharge,
        "annual_dg_generation_kwh": total_dg_gen,
        "annual_unmet_load_kwh": total_unmet,
        "dg_operating_hours": dg_op_hours,
        "annual_diesel_liters": total_diesel_l,
    }


def _compute_financials(
    config: MicrogridInput,
    dispatch: dict[str, float | int],
    baseline_opex_usd: float,
    baseline_npv_usd: float,
    baseline_lcoe: float,
    baseline_dg_capex_usd: float,
) -> FinancialSummary:
    pv_capex = config.pv_kwp * config.pv_capex_usd_per_kwp
    bess_capex = config.bess_kwh * config.bess_capex_usd_per_kwh
    dg_capex = config.dg_rated_kw * config.dg_capex_usd_per_kw
    total_capex = pv_capex + bess_capex + dg_capex

    annual_diesel_cost = float(dispatch["annual_diesel_liters"]) * config.diesel_price_usd_per_l
    annual_om_cost = (
        config.pv_kwp * config.pv_opex_usd_per_kwp_yr
        + config.bess_kwh * config.bess_opex_usd_per_kwh_yr
        + int(dispatch["dg_operating_hours"]) * config.dg_om_usd_per_op_hr
    )
    annual_total_opex = annual_diesel_cost + annual_om_cost

    pvf = present_value_factor(config.discount_rate, config.project_lifetime_years)

    bess_replacement_npv = 0.0
    if config.bess_kwh > 0.0 and config.bess_replacement_cost_fraction > 0.0:
        for year in range(
            config.bess_replacement_year,
            config.project_lifetime_years,
            config.bess_replacement_year,
        ):
            rep_cost = bess_capex * config.bess_replacement_cost_fraction
            bess_replacement_npv += rep_cost / ((1.0 + config.discount_rate) ** year)

    # Battery degradation: model the lost storage service as an additional
    # equivalent cost so that long-horizon LCOE/NPV reflect fading usable
    # capacity. With both fade rates at default 0 this term is exactly 0.
    annual_efc = (
        float(dispatch["annual_bess_discharge_kwh"]) / config.bess_kwh
        if config.bess_kwh > 0.0
        else 0.0
    )
    avg_retention = average_bess_capacity_retention(config, annual_efc)
    eol_retention = bess_capacity_retention(config, annual_efc, config.project_lifetime_years)
    effective_bess_kwh = config.bess_kwh * avg_retention
    bess_annual_savings = annual_diesel_cost + (
        config.bess_kwh * config.bess_opex_usd_per_kwh_yr
    )
    degradation_annual_cost = bess_annual_savings * (1.0 - avg_retention)
    degradation_npv = degradation_annual_cost * pvf

    npv_total_cost = (
        total_capex + annual_total_opex * pvf + bess_replacement_npv + degradation_npv
    )
    annual_energy_served = max(
        1e-9,
        float(dispatch["annual_load_kwh"]) - float(dispatch["annual_unmet_load_kwh"]),
    )
    lcoe = npv_total_cost / (annual_energy_served * pvf)

    annual_opex_savings = baseline_opex_usd - annual_total_opex
    incremental_capex = total_capex - baseline_dg_capex_usd
    if annual_opex_savings > 1e-9:
        simple_payback = max(0.0, incremental_capex / annual_opex_savings)
    else:
        simple_payback = None

    return FinancialSummary(
        total_capex_usd=round(total_capex, 2),
        pv_capex_usd=round(pv_capex, 2),
        bess_capex_usd=round(bess_capex, 2),
        dg_capex_usd=round(dg_capex, 2),
        annual_diesel_cost_usd=round(annual_diesel_cost, 2),
        annual_om_cost_usd=round(annual_om_cost, 2),
        annual_total_opex_usd=round(annual_total_opex, 2),
        baseline_annual_opex_usd=round(baseline_opex_usd, 2),
        annual_opex_savings_usd=round(annual_opex_savings, 2),
        bess_replacement_npv_usd=round(bess_replacement_npv, 2),
        npv_total_cost_usd=round(npv_total_cost, 2),
        baseline_npv_total_cost_usd=round(baseline_npv_usd, 2),
        npv_savings_usd=round(baseline_npv_usd - npv_total_cost, 2),
        simple_payback_years=round(simple_payback, 2) if simple_payback is not None else None,
        lcoe_usd_per_kwh=round(lcoe, 5),
        baseline_lcoe_usd_per_kwh=round(baseline_lcoe, 5),
        bess_capacity_retention_eol=round(eol_retention, 4),
        bess_effective_capacity_kwh=round(effective_bess_kwh, 2),
        bess_degradation_cost_npv_usd=round(degradation_npv, 2),
    )


def simulate_microgrid(
    config: MicrogridInput,
    *,
    _baseline_cache: MicrogridSimulationResult | None = None,
) -> MicrogridSimulationResult:
    """Run an 8,760-hour PV-BESS-DG microgrid simulation with economic metrics."""
    load_profile, pv_profile = _build_profiles(config)
    dispatch = _run_chronological_dispatch(config, load_profile, pv_profile)

    is_dg_only = config.pv_kwp == 0.0 and config.bess_kwh == 0.0
    if _baseline_cache is not None:
        baseline = _baseline_cache
    elif is_dg_only:
        baseline = None
    else:
        baseline_cfg = config.model_copy(
            update={
                "pv_kwp": 0.0,
                "bess_kwh": 0.0,
                "bess_kw": 0.0,
                "dispatch_strategy": DispatchStrategy.load_following,
                "custom_load_kw": load_profile,
                "custom_pv_per_kwp": None,
            }
        )
        baseline = simulate_microgrid(baseline_cfg)

    annual_load = float(dispatch["annual_load_kwh"])
    annual_pv_gen = float(dispatch["annual_pv_generation_kwh"])
    annual_pv_used = float(dispatch["annual_pv_used_kwh"])
    annual_pv_curtailed = float(dispatch["annual_pv_curtailed_kwh"])
    annual_bess_charge = float(dispatch["annual_bess_charge_kwh"])
    annual_bess_discharge = float(dispatch["annual_bess_discharge_kwh"])
    annual_dg_gen = float(dispatch["annual_dg_generation_kwh"])
    annual_unmet = float(dispatch["annual_unmet_load_kwh"])
    dg_op_hours = int(dispatch["dg_operating_hours"])
    annual_diesel_l = float(dispatch["annual_diesel_liters"])

    annual_served = max(1e-9, annual_load - annual_unmet)
    renewable_fraction = max(0.0, min(1.0, 1.0 - (annual_dg_gen / annual_served)))
    pv_curtailment_ratio = annual_pv_curtailed / annual_pv_gen if annual_pv_gen > 0.0 else 0.0
    dg_avg_load_factor = (
        annual_dg_gen / (dg_op_hours * config.dg_rated_kw) if dg_op_hours > 0 else 0.0
    )
    bess_efc = annual_bess_discharge / config.bess_kwh if config.bess_kwh > 0.0 else 0.0

    if baseline is None:
        baseline_diesel_l = annual_diesel_l
        dg_capex = config.dg_rated_kw * config.dg_capex_usd_per_kw
        annual_diesel_cost = annual_diesel_l * config.diesel_price_usd_per_l
        annual_om = dg_op_hours * config.dg_om_usd_per_op_hr
        baseline_opex = annual_diesel_cost + annual_om
        pvf = present_value_factor(config.discount_rate, config.project_lifetime_years)
        baseline_npv = dg_capex + baseline_opex * pvf
        baseline_lcoe = baseline_npv / (annual_served * pvf)
        baseline_dg_capex = dg_capex
    else:
        baseline_diesel_l = baseline.energy.annual_diesel_liters
        baseline_opex = baseline.financials.annual_total_opex_usd
        baseline_npv = baseline.financials.npv_total_cost_usd
        baseline_lcoe = baseline.financials.lcoe_usd_per_kwh
        baseline_dg_capex = baseline.financials.dg_capex_usd

    diesel_saved_l = baseline_diesel_l - annual_diesel_l
    co2_reduction_t = (diesel_saved_l * config.co2_kg_per_l_diesel) / 1000.0

    energy = EnergyBalanceSummary(
        annual_load_kwh=round(annual_load, 2),
        annual_pv_generation_kwh=round(annual_pv_gen, 2),
        annual_pv_used_kwh=round(annual_pv_used, 2),
        annual_pv_curtailed_kwh=round(annual_pv_curtailed, 2),
        annual_bess_charge_kwh=round(annual_bess_charge, 2),
        annual_bess_discharge_kwh=round(annual_bess_discharge, 2),
        annual_dg_generation_kwh=round(annual_dg_gen, 2),
        annual_unmet_load_kwh=round(annual_unmet, 2),
        renewable_fraction=round(renewable_fraction, 4),
        pv_curtailment_ratio=round(pv_curtailment_ratio, 4),
        dg_operating_hours=dg_op_hours,
        dg_avg_load_factor=round(dg_avg_load_factor, 4),
        bess_equivalent_full_cycles=round(bess_efc, 2),
        annual_diesel_liters=round(annual_diesel_l, 2),
        baseline_dg_only_diesel_liters=round(baseline_diesel_l, 2),
        annual_diesel_saved_liters=round(diesel_saved_l, 2),
        annual_co2_reduction_tonnes=round(co2_reduction_t, 2),
    )

    financials = _compute_financials(
        config=config,
        dispatch=dispatch,
        baseline_opex_usd=baseline_opex,
        baseline_npv_usd=baseline_npv,
        baseline_lcoe=baseline_lcoe,
        baseline_dg_capex_usd=baseline_dg_capex,
    )

    return MicrogridSimulationResult(config=config, energy=energy, financials=financials)


def optimize_microgrid_sizing(
    base_config: MicrogridInput,
    pv_kwp_grid: list[float] | None = None,
    bess_kwh_grid: list[float] | None = None,
    top_n: int = 5,
) -> OptimizationResult:
    """Grid-search PV (kWp) and BESS (kWh) capacities to minimize LCOE."""
    load_profile = (
        list(base_config.custom_load_kw)
        if base_config.custom_load_kw is not None
        else generate_load_profile(base_config.load_avg_kw, base_config.load_archetype)
    )

    baseline_cfg = base_config.model_copy(
        update={
            "pv_kwp": 0.0,
            "bess_kwh": 0.0,
            "bess_kw": 0.0,
            "dispatch_strategy": DispatchStrategy.load_following,
            "custom_load_kw": load_profile,
        }
    )
    baseline = simulate_microgrid(baseline_cfg)

    avg_kw = sum(load_profile) / HOURS_PER_YEAR
    if pv_kwp_grid is None:
        pv_kwp_grid = [round(avg_kw * mult, 1) for mult in (0.0, 1.0, 2.0, 3.0, 4.0, 5.0)]
    if bess_kwh_grid is None:
        bess_kwh_grid = [round(avg_kw * hrs, 1) for hrs in (0.0, 2.0, 4.0, 6.0, 8.0)]

    best_result: MicrogridSimulationResult = baseline
    candidates: list[OptimizationCandidate] = []

    for pv_kwp in pv_kwp_grid:
        for bess_kwh in bess_kwh_grid:
            candidate_cfg = base_config.model_copy(
                update={
                    "pv_kwp": pv_kwp,
                    "bess_kwh": bess_kwh,
                    "bess_kw": None,
                    "custom_load_kw": load_profile,
                }
            )
            res = simulate_microgrid(candidate_cfg, _baseline_cache=baseline)
            candidates.append(
                OptimizationCandidate(
                    pv_kwp=pv_kwp,
                    bess_kwh=bess_kwh,
                    lcoe_usd_per_kwh=res.financials.lcoe_usd_per_kwh,
                    npv_total_cost_usd=res.financials.npv_total_cost_usd,
                    renewable_fraction=res.energy.renewable_fraction,
                    annual_diesel_saved_liters=res.energy.annual_diesel_saved_liters,
                    simple_payback_years=res.financials.simple_payback_years,
                )
            )
            if res.financials.lcoe_usd_per_kwh < best_result.financials.lcoe_usd_per_kwh:
                best_result = res

    candidates.sort(key=lambda c: c.lcoe_usd_per_kwh)
    return OptimizationResult(
        best=best_result,
        baseline_dg_only=baseline,
        candidates_evaluated=len(candidates),
        top_candidates=candidates[:top_n],
    )


def compare_dispatch_strategies(config: MicrogridInput) -> StrategyComparisonResult:
    """Compare Load Following vs. Cycle Charging on identical system inputs."""
    lf_cfg = config.model_copy(update={"dispatch_strategy": DispatchStrategy.load_following})
    cc_cfg = config.model_copy(update={"dispatch_strategy": DispatchStrategy.cycle_charging})

    lf_res = simulate_microgrid(lf_cfg)
    cc_res = simulate_microgrid(cc_cfg)

    recommended = (
        DispatchStrategy.cycle_charging
        if cc_res.financials.lcoe_usd_per_kwh < lf_res.financials.lcoe_usd_per_kwh
        else DispatchStrategy.load_following
    )

    return StrategyComparisonResult(
        load_following=lf_res,
        cycle_charging=cc_res,
        recommended_strategy=recommended,
        lcoe_delta_usd_per_kwh=round(
            cc_res.financials.lcoe_usd_per_kwh - lf_res.financials.lcoe_usd_per_kwh, 5
        ),
        diesel_delta_liters=round(
            cc_res.energy.annual_diesel_liters - lf_res.energy.annual_diesel_liters, 2
        ),
    )
