from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
import requests

from pvprog.config import HorizonPoint, HorizonSettings
from pvprog.horizon import horizon_angles, load_horizon


def test_interpolation_wraps_north():
    points = (
        HorizonPoint(azimuth_deg=350, elevation_deg=10),
        HorizonPoint(azimuth_deg=10, elevation_deg=30),
    )
    assert horizon_angles(points, np.array([0, 360, 355])).tolist() == [20, 20, 15]


def test_site_cache_and_explicit_stale_fallback(config, tmp_path):
    config = config.model_copy(update={"horizon": HorizonSettings(source="pvgis", cache_days=30)})
    now = datetime(2026, 6, 21, tzinfo=timezone.utc)
    calls = []

    def fetch(lat, lon, **kwargs):
        calls.append((lat, lon))
        return pd.Series([5, 10], index=[0, 180]), {}

    def offline(*args, **kwargs):
        raise requests.ConnectionError("offline")

    points, metadata = load_horizon(config, tmp_path, now=now, fetcher=fetch)
    cached, _ = load_horizon(config, tmp_path, now=now + timedelta(days=1), fetcher=offline)
    assert cached == points
    assert len(calls) == 1
    stale, metadata = load_horizon(config, tmp_path, now=now + timedelta(days=31), fetcher=offline)
    assert stale == points
    assert metadata["stale"] is True
    assert "warning" in metadata
    another_site = config.model_copy(
        update={"site": config.site.model_copy(update={"latitude": 48.4})}
    )
    with pytest.raises(ValueError, match="kein gültiger Cache"):
        load_horizon(another_site, tmp_path, now=now, fetcher=offline)


def test_failed_pvgis_does_not_silently_use_flat_horizon(config, tmp_path):
    config = config.model_copy(update={"horizon": HorizonSettings(source="pvgis")})

    def offline(*args, **kwargs):
        raise requests.Timeout("offline")

    with pytest.raises(ValueError, match="kein gültiger Cache"):
        load_horizon(config, tmp_path, fetcher=offline)


def test_nonfinite_pvgis_angles_are_rejected(config, tmp_path):
    config = config.model_copy(update={"horizon": HorizonSettings(source="pvgis")})

    def broken(*args, **kwargs):
        return pd.Series([float("nan")], index=[0]), {}

    with pytest.raises(ValueError, match="ungültige Höhenwinkel"):
        load_horizon(config, tmp_path, fetcher=broken)


def test_explicit_flat_mode_never_calls_pvgis(config, tmp_path):
    config = config.model_copy(update={"horizon": HorizonSettings(source="flat")})

    def forbidden(*args, **kwargs):
        raise AssertionError("PVGIS must not be used in flat mode")

    points, metadata = load_horizon(config, tmp_path, fetcher=forbidden)
    assert points == ()
    assert metadata["source"] == "flat"
    assert "warning" in metadata
