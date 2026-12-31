"""Periodic compass horizon profiles and a site-specific PVGIS disk cache."""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pvlib

from .config import Config, HorizonPoint
from .storage import write_json


def horizon_angles(points, azimuths):
    if not points:
        return np.zeros_like(azimuths, dtype=float)
    return np.interp(
        azimuths,
        [p.azimuth_deg for p in points],
        [p.elevation_deg for p in points],
        period=360,
    )


def load_horizon(config: Config, cache_dir: Path, *, now=None, fetcher=None):
    if config.horizon.source == "voibos":
        from .voibos import load_voibos_horizons

        return load_voibos_horizons(config, cache_dir, now=now, fetcher=fetcher)
    if config.horizon.source == "flat":
        return (), {"source": "flat", "warning": "Kein automatischer Geländehorizont"}
    now = now or datetime.now(timezone.utc)
    coordinates = {"latitude": config.site.latitude, "longitude": config.site.longitude}
    key = hashlib.sha256(json.dumps(coordinates, sort_keys=True).encode()).hexdigest()[:16]
    path = cache_dir / f"pvgis-horizon-{key}.json"
    cached = None
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        if cached["coordinates"] != coordinates or cached["schema_version"] != 1:
            raise ValueError("Horizontcache gehört zu einem anderen Standort")
        points = tuple(HorizonPoint.model_validate(p) for p in cached["points"])
        if not points or len({p.azimuth_deg for p in points}) != len(points):
            raise ValueError("Ungültiger Horizontcache")
        age = now - datetime.fromisoformat(cached["fetched_at"])
        if age < timedelta(0):
            raise ValueError("Horizontcache liegt in der Zukunft")
        if age <= timedelta(days=config.horizon.cache_days):
            return points, {"source": "PVGIS", "fetched_at": cached["fetched_at"], "stale": False}
    except (OSError, ValueError, KeyError, TypeError):
        cached = None

    try:
        data, _metadata = (fetcher or pvlib.iotools.get_pvgis_horizon)(
            config.site.latitude,
            config.site.longitude,
            url="https://re.jrc.ec.europa.eu/api/v5_3/",
            timeout=30,
        )
        if not np.isfinite(np.asarray(data, dtype=float)).all():
            raise ValueError("PVGIS liefert ungültige Höhenwinkel")
        points = tuple(
            HorizonPoint(azimuth_deg=float(azimuth) % 360, elevation_deg=max(0.0, float(angle)))
            for azimuth, angle in data.items()
        )
        if not points or len({p.azimuth_deg for p in points}) != len(points):
            raise ValueError("PVGIS liefert keinen eindeutigen Horizont")
        fetched_at = now.isoformat()
        write_json(
            path,
            {
                "schema_version": 1,
                "coordinates": coordinates,
                "fetched_at": fetched_at,
                "points": [p.model_dump() for p in points],
            },
        )
        return points, {"source": "PVGIS", "fetched_at": fetched_at, "stale": False}
    except (OSError, ValueError, KeyError, TypeError) as error:
        if cached is None:
            raise ValueError(
                f"PVGIS-Horizont nicht verfügbar, kein gültiger Cache: {error}"
            ) from error
        return tuple(HorizonPoint.model_validate(p) for p in cached["points"]), {
            "source": "PVGIS",
            "fetched_at": cached["fetched_at"],
            "stale": True,
            "warning": "PVGIS nicht erreichbar; älteres Geländehorizontprofil verwendet",
        }
