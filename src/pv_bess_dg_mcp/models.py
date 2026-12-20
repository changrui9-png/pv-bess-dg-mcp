"""Pydantic data models for PV-BESS-DG microgrid simulation and optimization."""

from __future__ import annotations

import math
from enum import Enum

from pydantic import BaseModel, Field, model_validator

HOURS_PER_YEAR = 8760


class DispatchStrategy(str, Enum):
    """Microgrid diesel/battery dispatch strategy."""

    load_following = "load_following"
    cycle_charging = "cycle_charging"


class LoadArchetype(str, Enum):
    """Representative 8,760-hour load profile archetypes."""

    industrial_camp = "industrial_camp"
    telecom_base = "telecom_base"
    commercial_facility = "commercial_facility"


class MicrogridInput(BaseModel):
    """Input specification for an 8,760-hour PV-BESS-DG microgrid simulation."""

    # System capacities
    pv_kwp: float = Field(default=0.0, ge=0.0, description="Installed solar PV capacity (kWp).")
    bess_kwh: float = Field(default=0.0, ge=0.0, description="BESS nominal energy capacity (kWh).")
    bess_kw: float | None = Field(
        default=None,
        ge=0.0,
        description="BESS inverter power rating (kW). Defaults to bess_kwh * bess_c_rate.",
    )
    dg_rated_kw: float = Field(
        default=500.0,
        gt=0.0,
        description="Diesel generator rated active power (kW).",
    )

    # BESS technical parameters
    bess_soc_min: float = Field(default=0.15, ge=0.0, lt=1.0, description="Minimum BESS SoC.")
    bess_soc_max: float = Field(default=0.95, gt=0.0, le=1.0, description="Maximum BESS SoC.")
    bess_soc_init: float = Field(default=0.50, ge=0.0, le=1.0, description="Initial BESS SoC.")
    bess_roundtrip_efficiency: float = Field(
        default=0.90,
        gt=0.0,
        le=1.0,
        description="BESS AC-AC round-trip efficiency.",
    )
    bess_c_rate: float = Field(
        default=0.5,
        gt=0.0,
        le=4.0,
        description="Default BESS C-rate used when bess_kw is omitted.",
    )

    # Diesel generator technical parameters (Willans linear fuel model)
    dg_min_load_ratio: float = Field(
        default=0.30,
        ge=0.0,
        le=1.0,
        description="Minimum diesel generator loading ratio when online.",
    )
    dg_willans_a: float = Field(
        default=0.08145,
        ge=0.0,
        description="Willans no-load fuel intercept coefficient a (L/h per kW rated).",
    )
    dg_willans_b: float = Field(
        default=0.246,
        gt=0.0,
        description="Willans marginal fuel slope coefficient b (L/kWh).",
    )

    # Load & solar resource parameters
    load_avg_kw: float = Field(default=250.0, gt=0.0, description="Annual average load (kW).")
    load_archetype: LoadArchetype = Field(
        default=LoadArchetype.industrial_camp,
        description="Hourly load profile archetype.",
    )
    psh_kwh_m2_day: float = Field(
        default=5.5,
        gt=0.0,
        le=12.0,
        description="Average daily Peak Sun Hours (kWh/m2/day).",
    )
    pv_performance_ratio: float = Field(
        default=0.80,
        gt=0.0,
        le=1.0,
        description="Solar PV system performance ratio (PR).",
    )

    # Dispatch strategy
    dispatch_strategy: DispatchStrategy = Field(
        default=DispatchStrategy.load_following,
        description="Dispatch strategy: load_following or cycle_charging.",
    )
    cycle_charging_setpoint_soc: float = Field(
        default=0.80,
        ge=0.0,
        le=1.0,
        description="Target BESS SoC setpoint for cycle_charging strategy.",
    )

    # Economic & emissions parameters
    diesel_price_usd_per_l: float = Field(
        default=0.90,
        ge=0.0,
        description="Delivered diesel fuel price (USD/L).",
    )
    pv_capex_usd_per_kwp: float = Field(default=750.0, ge=0.0)
    bess_capex_usd_per_kwh: float = Field(default=280.0, ge=0.0)
    dg_capex_usd_per_kw: float = Field(default=300.0, ge=0.0)
    pv_opex_usd_per_kwp_yr: float = Field(default=15.0, ge=0.0)
    bess_opex_usd_per_kwh_yr: float = Field(default=8.0, ge=0.0)
    dg_om_usd_per_op_hr: float = Field(default=4.0, ge=0.0)
    bess_replacement_year: int = Field(
        default=10,
        ge=1,
        description="Year interval for mid-life BESS battery replacement.",
    )
    bess_replacement_cost_fraction: float = Field(
        default=0.65,
        ge=0.0,
        le=2.0,
        description="Replacement cost as a fraction of initial BESS CAPEX.",
    )
    bess_cycle_fade_per_efc: float = Field(
        default=0.0,
        ge=0.0,
        le=0.01,
        description=(
            "Fractional usable-capacity loss per equivalent full cycle (EFC). "
            "E.g. 0.00015 = 0.015%/EFC for typical LFP. Default 0 disables cycle aging."
        ),
    )
    bess_calendar_fade_per_year: float = Field(
        default=0.0,
        ge=0.0,
        le=0.10,
        description=(
            "Fractional usable-capacity loss per calendar year. "
            "E.g. 0.02 = 2%/yr. Default 0 disables calendar aging."
        ),
    )
    bess_min_capacity_retention: float = Field(
        default=0.70,
        ge=0.0,
        le=1.0,
        description="End-of-life usable-capacity floor for the degradation curve.",
    )
    project_lifetime_years: int = Field(default=20, ge=1, le=50)
    discount_rate: float = Field(default=0.08, ge=0.0, le=0.5)
    co2_kg_per_l_diesel: float = Field(default=2.68, ge=0.0)

    # Optional custom 8,760-hour profiles
    custom_load_kw: list[float] | None = Field(
        default=None,
        description="Optional custom 8,760-hour load profile (kW).",
    )
    custom_pv_per_kwp: list[float] | None = Field(
        default=None,
        description="Optional custom 8,760-hour PV generation per 1 kWp (kW/kWp).",
    )

    @model_validator(mode="after")
    def validate_bounds(self) -> MicrogridInput:
        if self.bess_soc_max <= self.bess_soc_min:
            raise ValueError(
                f"bess_soc_max ({self.bess_soc_max}) must be strictly greater than "
                f"bess_soc_min ({self.bess_soc_min})."
            )
        for name in (
            "pv_kwp",
            "bess_kwh",
            "dg_rated_kw",
            "load_avg_kw",
            "psh_kwh_m2_day",
            "diesel_price_usd_per_l",
        ):
            value = getattr(self, name)
            if not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number, got {value}.")
        for name, values in (
            ("custom_load_kw", self.custom_load_kw),
            ("custom_pv_per_kwp", self.custom_pv_per_kwp),
        ):
            if values is not None and any(not math.isfinite(v) for v in values):
                raise ValueError(f"{name} contains non-finite values (NaN or infinity).")
        if self.custom_load_kw is not None and len(self.custom_load_kw) != HOURS_PER_YEAR:
            raise ValueError(
                f"custom_load_kw must have exactly {HOURS_PER_YEAR} entries, "
                f"got {len(self.custom_load_kw)}."
            )
        if self.custom_pv_per_kwp is not None and len(self.custom_pv_per_kwp) != HOURS_PER_YEAR:
            raise ValueError(
                f"custom_pv_per_kwp must have exactly {HOURS_PER_YEAR} entries, "
                f"got {len(self.custom_pv_per_kwp)}."
            )
        return self

    @property
    def effective_bess_kw(self) -> float:
        """Return effective BESS power rating in kW."""
        if self.bess_kwh <= 0.0:
            return 0.0
        if self.bess_kw is not None:
            return self.bess_kw
        return self.bess_kwh * self.bess_c_rate


class EnergyBalanceSummary(BaseModel):
    """Annual energy balance and operational metrics from an 8,760-hour run."""

    annual_load_kwh: float
    annual_pv_generation_kwh: float
    annual_pv_used_kwh: float
    annual_pv_curtailed_kwh: float
    annual_bess_charge_kwh: float
    annual_bess_discharge_kwh: float
    annual_dg_generation_kwh: float
    annual_unmet_load_kwh: float
    renewable_fraction: float
    pv_curtailment_ratio: float
    dg_operating_hours: int
    dg_avg_load_factor: float
    bess_equivalent_full_cycles: float
    annual_diesel_liters: float
    baseline_dg_only_diesel_liters: float
    annual_diesel_saved_liters: float
    annual_co2_reduction_tonnes: float


class FinancialSummary(BaseModel):
    """Techno-economic and LCOE summary over the project lifetime."""

    total_capex_usd: float
    pv_capex_usd: float
    bess_capex_usd: float
    dg_capex_usd: float
    annual_diesel_cost_usd: float
    annual_om_cost_usd: float
    annual_total_opex_usd: float
    baseline_annual_opex_usd: float
    annual_opex_savings_usd: float
    bess_replacement_npv_usd: float
    npv_total_cost_usd: float
    baseline_npv_total_cost_usd: float
    npv_savings_usd: float
    simple_payback_years: float | None
    lcoe_usd_per_kwh: float
    baseline_lcoe_usd_per_kwh: float
    bess_capacity_retention_eol: float = 1.0
    bess_effective_capacity_kwh: float = 0.0
    bess_degradation_cost_npv_usd: float = 0.0


class MicrogridSimulationResult(BaseModel):
    """Complete result of an 8,760-hour microgrid simulation."""

    config: MicrogridInput
    energy: EnergyBalanceSummary
    financials: FinancialSummary


class OptimizationCandidate(BaseModel):
    """Summary entry for a candidate evaluated during sizing optimization."""

    pv_kwp: float
    bess_kwh: float
    lcoe_usd_per_kwh: float
    npv_total_cost_usd: float
    renewable_fraction: float
    annual_diesel_saved_liters: float
    simple_payback_years: float | None


class OptimizationResult(BaseModel):
    """Result of PV-BESS capacity sizing optimization."""

    best: MicrogridSimulationResult
    baseline_dg_only: MicrogridSimulationResult
    candidates_evaluated: int
    top_candidates: list[OptimizationCandidate]


class StrategyComparisonResult(BaseModel):
    """Comparison between load_following and cycle_charging dispatch strategies."""

    load_following: MicrogridSimulationResult
    cycle_charging: MicrogridSimulationResult
    recommended_strategy: DispatchStrategy
    lcoe_delta_usd_per_kwh: float
    diesel_delta_liters: float
