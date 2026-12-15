"""Parallel multi-unit diesel generator staging dispatch and fuel savings model."""

from __future__ import annotations

import math
from typing import Any

from pv_bess_dg_mcp.engine import willans_fuel_liters


def dispatch_parallel_gensets(
    hourly_dg_load_kw: list[float],
    unit_rated_kw: float,
    num_units: int,
    min_load_ratio: float = 0.30,
    willans_a: float = 0.08145,
    willans_b: float = 0.246,
    diesel_price_usd_per_l: float = 0.90,
) -> dict[str, Any]:
    """Compare staged parallel identical gensets against a single equivalent large genset.

    In each hour with positive load ``L``:
    - **Staged parallel**: turns on the minimum number of identical units ``n`` in
      ``1..num_units`` such that ``n * unit_rated_kw >= L`` (capped at ``num_units``),
      sharing load equally across active units with each unit respecting
      ``min_load_ratio * unit_rated_kw``.
    - **Single large genset**: runs one unit rated at ``num_units * unit_rated_kw``
      respecting ``min_load_ratio * total_rated_kw``.
    """
    if unit_rated_kw <= 0.0:
        raise ValueError("unit_rated_kw must be strictly positive.")
    if num_units < 2:
        raise ValueError("num_units must be at least 2 for parallel staging comparison.")
    if not (0.0 <= min_load_ratio <= 1.0):
        raise ValueError("min_load_ratio must be in [0, 1].")
    if not hourly_dg_load_kw:
        raise ValueError("hourly_dg_load_kw must not be empty.")

    total_rated_kw = unit_rated_kw * num_units
    single_min_kw = total_rated_kw * min_load_ratio
    unit_min_kw = unit_rated_kw * min_load_ratio

    staged_fuel_l = 0.0
    single_fuel_l = 0.0
    staged_unit_hours = 0
    single_op_hours = 0
    staged_gen_kwh = 0.0
    single_gen_kwh = 0.0
    unmet_kwh = 0.0

    for raw_load in hourly_dg_load_kw:
        load = max(0.0, float(raw_load))
        if load <= 1e-9:
            continue

        if load > total_rated_kw:
            unmet_kwh += load - total_rated_kw
            served_load = total_rated_kw
        else:
            served_load = load

        # Single equivalent large genset
        single_out = max(served_load, single_min_kw)
        single_fuel_l += willans_fuel_liters(single_out, total_rated_kw, willans_a, willans_b)
        single_gen_kwh += single_out
        single_op_hours += 1

        # Staged parallel identical gensets
        active_units = min(num_units, max(1, math.ceil(served_load / unit_rated_kw)))
        per_unit_out = max(served_load / active_units, unit_min_kw)
        staged_fuel_l += active_units * willans_fuel_liters(
            per_unit_out, unit_rated_kw, willans_a, willans_b
        )
        staged_gen_kwh += active_units * per_unit_out
        staged_unit_hours += active_units

    fuel_saved_l = single_fuel_l - staged_fuel_l
    fuel_savings_pct = (fuel_saved_l / single_fuel_l * 100.0) if single_fuel_l > 0.0 else 0.0
    cost_saved_usd = fuel_saved_l * diesel_price_usd_per_l

    single_avg_lf = (
        single_gen_kwh / (single_op_hours * total_rated_kw) if single_op_hours > 0 else 0.0
    )
    staged_avg_lf = (
        staged_gen_kwh / (staged_unit_hours * unit_rated_kw) if staged_unit_hours > 0 else 0.0
    )

    return {
        "num_units": num_units,
        "unit_rated_kw": unit_rated_kw,
        "total_rated_kw": total_rated_kw,
        "hours_evaluated": len(hourly_dg_load_kw),
        "operating_hours": single_op_hours,
        "staged_total_unit_hours": staged_unit_hours,
        "single_large_fuel_liters": round(single_fuel_l, 2),
        "staged_parallel_fuel_liters": round(staged_fuel_l, 2),
        "fuel_saved_liters": round(fuel_saved_l, 2),
        "fuel_savings_pct": round(fuel_savings_pct, 2),
        "annual_fuel_cost_saved_usd": round(cost_saved_usd, 2),
        "single_avg_load_factor": round(single_avg_lf, 4),
        "staged_avg_unit_load_factor": round(staged_avg_lf, 4),
        "unmet_load_kwh": round(unmet_kwh, 2),
    }
