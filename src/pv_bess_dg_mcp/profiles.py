"""Energy-conserving 8,760-hour load and solar PV profile generators."""

from __future__ import annotations

import math

from pv_bess_dg_mcp.models import HOURS_PER_YEAR, LoadArchetype

# 24-hour relative diurnal shapes (normalized inside generate_load_profile)
_DIURNAL_SHAPES: dict[LoadArchetype, list[float]] = {
    # 24/7 industrial camp with moderate daytime shift & evening camp peak
    LoadArchetype.industrial_camp: [
        0.78, 0.75, 0.74, 0.74, 0.76, 0.85,
        0.96, 1.08, 1.16, 1.20, 1.22, 1.20,
        1.15, 1.16, 1.18, 1.16, 1.12, 1.10,
        1.14, 1.12, 1.04, 0.94, 0.86, 0.80,
    ],
    # Near-flat 24/7 telecom base station with slight daytime cooling load
    LoadArchetype.telecom_base: [
        0.94, 0.93, 0.92, 0.92, 0.92, 0.94,
        0.96, 0.99, 1.02, 1.05, 1.07, 1.09,
        1.10, 1.10, 1.09, 1.07, 1.04, 1.01,
        0.99, 0.98, 0.97, 0.96, 0.95, 0.94,
    ],
    # Daytime-peaking commercial facility with low overnight baseload
    LoadArchetype.commercial_facility: [
        0.45, 0.42, 0.40, 0.40, 0.42, 0.50,
        0.70, 0.95, 1.25, 1.45, 1.55, 1.60,
        1.55, 1.58, 1.60, 1.55, 1.45, 1.25,
        1.00, 0.80, 0.65, 0.55, 0.50, 0.46,
    ],
}


def generate_load_profile(
    avg_load_kw: float,
    archetype: LoadArchetype = LoadArchetype.industrial_camp,
) -> list[float]:
    """Generate a strictly energy-conserving 8,760-hour load profile (kW).

    The annual sum of the returned profile equals ``avg_load_kw * 8760`` kWh.
    """
    if avg_load_kw <= 0.0:
        raise ValueError("avg_load_kw must be strictly positive.")

    shape = _DIURNAL_SHAPES[archetype]
    raw: list[float] = []
    for hour in range(HOURS_PER_YEAR):
        day = hour // 24
        hour_of_day = hour % 24
        # Mild +/-5% seasonal variation peaking mid-year (summer cooling)
        seasonal = 1.0 - 0.05 * math.cos(2.0 * math.pi * day / 365.0)
        raw.append(shape[hour_of_day] * seasonal)

    target_annual_kwh = avg_load_kw * HOURS_PER_YEAR
    raw_sum = sum(raw)
    scale = target_annual_kwh / raw_sum
    return [val * scale for val in raw]


def generate_pv_profile(
    pv_kwp: float,
    psh_kwh_m2_day: float = 5.5,
    performance_ratio: float = 0.80,
) -> list[float]:
    """Generate a strictly energy-conserving 8,760-hour PV output profile (kW).

    The annual energy yield equals ``pv_kwp * psh_kwh_m2_day * 365 * performance_ratio`` kWh.
    """
    if pv_kwp < 0.0:
        raise ValueError("pv_kwp must be non-negative.")
    if psh_kwh_m2_day <= 0.0:
        raise ValueError("psh_kwh_m2_day must be strictly positive.")
    if not (0.0 < performance_ratio <= 1.0):
        raise ValueError("performance_ratio must be in (0, 1].")

    if pv_kwp == 0.0:
        return [0.0] * HOURS_PER_YEAR

    raw: list[float] = []
    for hour in range(HOURS_PER_YEAR):
        day = hour // 24
        hour_of_day = hour % 24
        # Clear-sky daytime sine bell between 06:00 and 18:00
        if 6 <= hour_of_day < 18:
            solar_angle = math.pi * (hour_of_day - 6 + 0.5) / 12.0
            diurnal = math.sin(solar_angle) ** 1.25
        else:
            diurnal = 0.0
        # Moderate seasonal irradiance swing (+/-15%)
        seasonal = 1.0 - 0.15 * math.cos(2.0 * math.pi * day / 365.0)
        raw.append(diurnal * seasonal)

    target_annual_kwh = pv_kwp * psh_kwh_m2_day * 365.0 * performance_ratio
    raw_sum = sum(raw)
    scale = target_annual_kwh / raw_sum
    return [val * scale for val in raw]
