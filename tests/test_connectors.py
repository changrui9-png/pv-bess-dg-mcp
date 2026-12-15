"""Unit tests for EU JRC PVGIS API connector (mocked) and CSV load profile loader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from pv_bess_dg_mcp.connectors import fetch_pvgis_hourly_pv, load_hourly_csv_profile
from pv_bess_dg_mcp.models import HOURS_PER_YEAR


class _MockHTTPResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._data = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> _MockHTTPResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_fetch_pvgis_hourly_pv_mock_parses_leap_year() -> None:
    # 8,784 hours (leap year) with 250 W daytime / 0 W nighttime
    hourly_records = [
        {"time": f"20200101:{h % 24:02d}10", "P": 400.0 if 6 <= (h % 24) < 18 else 0.0}
        for h in range(8784)
    ]
    mock_payload = {"outputs": {"hourly": hourly_records}}

    with patch("pv_bess_dg_mcp.connectors.urlopen", return_value=_MockHTTPResponse(mock_payload)):
        result = fetch_pvgis_hourly_pv(lat=24.7136, lon=46.6753, peakpower_kw=1.0, loss_pct=14.0)

    assert result["hours"] == HOURS_PER_YEAR
    assert len(result["hourly_pv_kw"]) == HOURS_PER_YEAR
    # 365 days * 12 daytime hours * 0.4 kW = 1,752.0 kWh
    assert result["annual_yield_kwh"] == pytest.approx(1752.0, rel=1e-6)
    assert result["specific_yield_kwh_per_kwp"] == pytest.approx(1752.0, rel=1e-6)
    assert result["implied_psh_kwh_m2_day"] > 5.0


def test_load_hourly_csv_profile_with_header(tmp_path: Path) -> None:
    csv_file = tmp_path / "load_8760.csv"
    lines = ["hour,load_kw"] + [f"{h},{100.0 + (h % 24)}" for h in range(HOURS_PER_YEAR)]
    csv_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    by_name = load_hourly_csv_profile(csv_file, column="load_kw")
    by_idx = load_hourly_csv_profile(csv_file, column=1)
    assert len(by_name) == HOURS_PER_YEAR
    assert by_name == by_idx
    assert by_name[0] == 100.0
    assert by_name[23] == 123.0


def test_load_hourly_csv_profile_rejects_wrong_length(tmp_path: Path) -> None:
    csv_file = tmp_path / "short.csv"
    csv_file.write_text("load_kw\n100\n200\n", encoding="utf-8")

    with pytest.raises(ValueError, match="8760"):
        load_hourly_csv_profile(csv_file, column="load_kw")
