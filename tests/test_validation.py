"""Regression tests for input-boundary and external-connector error handling."""

from __future__ import annotations

from io import BytesIO
from unittest.mock import patch

import pytest

from pv_bess_dg_mcp.connectors import PVGISUnavailableError, fetch_pvgis_hourly_pv
from pv_bess_dg_mcp.models import HOURS_PER_YEAR, MicrogridInput


def test_fetch_pvgis_timeout_has_clear_error() -> None:
    with (
        patch(
            "pv_bess_dg_mcp.connectors.urlopen",
            side_effect=TimeoutError("timed out"),
        ),
        pytest.raises(PVGISUnavailableError, match="timed out or failed after 1.5s"),
    ):
        fetch_pvgis_hourly_pv(
            lat=24.7136,
            lon=46.6753,
            timeout_sec=1.5,
        )


def test_fetch_pvgis_malformed_json_has_clear_error() -> None:
    with (
        patch("pv_bess_dg_mcp.connectors.urlopen", return_value=BytesIO(b"not json")),
        pytest.raises(PVGISUnavailableError, match="malformed JSON"),
    ):
        fetch_pvgis_hourly_pv(lat=24.7136, lon=46.6753)


def test_microgrid_input_rejects_non_finite_custom_profile() -> None:
    load_profile = [100.0] * HOURS_PER_YEAR
    load_profile[10] = float("nan")

    with pytest.raises(ValueError, match="non-finite values"):
        MicrogridInput(custom_load_kw=load_profile)
