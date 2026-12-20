"""External data connectors: EU JRC PVGIS hourly solar API & local CSV load loader."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pv_bess_dg_mcp import __version__
from pv_bess_dg_mcp.models import HOURS_PER_YEAR

PVGIS_SERIESCALC_URL = "https://re.jrc.ec.europa.eu/api/v5_2/seriescalc"


class PVGISUnavailableError(RuntimeError):
    """Raised when PVGIS cannot be reached or returns an unusable response."""


def fetch_pvgis_hourly_pv(
    lat: float,
    lon: float,
    peakpower_kw: float = 1.0,
    loss_pct: float = 14.0,
    startyear: int = 2020,
    endyear: int = 2020,
    timeout_sec: float = 30.0,
) -> dict[str, Any]:
    """Fetch an 8,760-hour solar PV generation series from EU JRC PVGIS v5.2.

    No API key is required. PVGIS returns hourly power ``P`` in Watts, which is
    converted to kW and normalized to 8,760 hours (trimming leap-day hours if needed).
    """
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"lat must be within [-90, 90], got {lat}.")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"lon must be within [-180, 180], got {lon}.")
    if peakpower_kw <= 0.0:
        raise ValueError(f"peakpower_kw must be > 0, got {peakpower_kw}.")
    if not (0.0 <= loss_pct < 100.0):
        raise ValueError(f"loss_pct must be within [0, 100), got {loss_pct}.")
    if endyear < startyear:
        raise ValueError(
            f"endyear ({endyear}) must be greater than or equal to startyear ({startyear})."
        )
    if timeout_sec <= 0.0:
        raise ValueError(f"timeout_sec must be > 0, got {timeout_sec}.")

    params = urlencode(
        {
            "lat": f"{lat:.5f}",
            "lon": f"{lon:.5f}",
            "pvcalculation": 1,
            "peakpower": peakpower_kw,
            "loss": loss_pct,
            "startyear": startyear,
            "endyear": endyear,
            "optimalangles": 1,
            "outputformat": "json",
        }
    )
    url = f"{PVGIS_SERIESCALC_URL}?{params}"
    req = Request(url, headers={"User-Agent": f"pv-bess-dg-mcp/{__version__}"})

    try:
        with urlopen(req, timeout=timeout_sec) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (TimeoutError, URLError) as exc:
        raise PVGISUnavailableError(
            f"PVGIS request timed out or failed after {timeout_sec:g}s "
            f"(lat={lat}, lon={lon}). Check network access to {PVGIS_SERIESCALC_URL}."
        ) from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PVGISUnavailableError(
            "PVGIS returned malformed JSON; the hourly irradiance series cannot be parsed."
        ) from exc

    hourly_records = (
        payload.get("outputs", {}).get("hourly") if isinstance(payload, dict) else None
    )
    if not isinstance(hourly_records, list) or len(hourly_records) < HOURS_PER_YEAR:
        raise PVGISUnavailableError(
            "PVGIS response did not contain at least 8,760 hourly records in outputs.hourly. "
            "The site may be outside PVGIS coverage or the service may be unavailable."
        )

    # Convert Watts -> kW and ensure exactly 8,760 hours (handles 8,784h leap years)
    hourly_kw = [max(0.0, float(rec.get("P", 0.0)) / 1000.0) for rec in hourly_records]
    hourly_kw = hourly_kw[:HOURS_PER_YEAR]

    annual_yield_kwh = sum(hourly_kw)
    specific_yield = annual_yield_kwh / peakpower_kw
    pr_approx = 1.0 - (loss_pct / 100.0)
    implied_psh = specific_yield / (365.0 * pr_approx) if pr_approx > 0 else 0.0

    return {
        "source": "EU JRC PVGIS v5.2 seriescalc",
        "latitude": lat,
        "longitude": lon,
        "peakpower_kw": peakpower_kw,
        "loss_pct": loss_pct,
        "startyear": startyear,
        "endyear": endyear,
        "hours": len(hourly_kw),
        "annual_yield_kwh": round(annual_yield_kwh, 2),
        "specific_yield_kwh_per_kwp": round(specific_yield, 2),
        "implied_psh_kwh_m2_day": round(implied_psh, 3),
        "hourly_pv_kw": hourly_kw,
    }


def load_hourly_csv_profile(
    file_path: str | Path,
    column: str | int = 0,
) -> list[float]:
    """Load and validate an 8,760-row hourly load/generation CSV profile.

    Supports either a 0-based integer column index or a header column name.
    Automatically skips a non-numeric header row when ``column`` is an integer.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"CSV profile file not found: {path}")

    values: list[float] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        rows = [row for row in reader if row and any(cell.strip() for cell in row)]

    if not rows:
        raise ValueError(f"CSV file is empty: {path}")

    col_idx: int
    start_row = 0
    if isinstance(column, str):
        header = [cell.strip() for cell in rows[0]]
        if column not in header:
            raise ValueError(f"Column '{column}' not found in CSV header: {header}")
        col_idx = header.index(column)
        start_row = 1
    else:
        col_idx = column
        try:
            float(rows[0][col_idx].strip())
        except (ValueError, IndexError):
            start_row = 1

    for row_num, row in enumerate(rows[start_row:], start=start_row + 1):
        if col_idx >= len(row):
            raise ValueError(f"Row {row_num} has fewer columns than index {col_idx}.")
        raw_val = row[col_idx].strip()
        try:
            val = float(raw_val)
        except ValueError as exc:
            raise ValueError(f"Non-numeric value '{raw_val}' at row {row_num}.") from exc
        if not math.isfinite(val) or val < 0.0:
            raise ValueError(f"Invalid negative or non-finite value {val} at row {row_num}.")
        values.append(val)

    if len(values) != HOURS_PER_YEAR:
        raise ValueError(
            f"Expected exactly {HOURS_PER_YEAR} hourly values in {path}, found {len(values)}."
        )

    return values
