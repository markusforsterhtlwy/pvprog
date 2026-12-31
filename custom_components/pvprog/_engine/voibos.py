"""Voibos horizon adapter with persistent, query-specific caching and retry limits."""

import hashlib
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from .config import Config, HorizonPoint, Model, Number
from .storage import write_json

API_URL = "https://voibos.rechenraum.com/voibos/voibos"


class Query(Model):
    longitude: Number
    latitude: Number
    height_m: Number


def number(value, name):
    if isinstance(value, bool):
        raise ValueError(f"Ungültiger Voibos-Wert für {name}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"Voibos liefert keinen endlichen Wert für {name}")
    return result


def parse_response(payload, query: Query):
    """Only use geometric DTM/DSM horizons; ignore Voibos solar ephemerides."""
    try:
        if payload["abfragestatus"] != "erfolgreich":
            raise ValueError(f"Voibos meldet: {payload['abfragestatus']}")
        coordinate = payload["abfragekoordinaten"]
        if (
            coordinate["CRS"] != 4326
            or abs(number(coordinate["rechtswert"], "Längengrad") - query.longitude) > 1e-6
            or abs(number(coordinate["hochwert"], "Breitengrad") - query.latitude) > 1e-6
        ):
            raise ValueError("Voibos-Antwort gehört zu einer anderen Position")
        height = re.fullmatch(
            r"\s*([+-]?\d+(?:\.\d+)?)\s*\(\s*([+-]?\d+(?:\.\d+)?)\s*\)\s*",
            payload["abfragehoehe"],
        )
        if not height or abs(float(height[2]) - query.height_m) > 0.051:
            raise ValueError("Voibos-Abfragehöhe stimmt nicht mit der Modulhöhe überein")
        ground = number(height[1], "Geländehöhe")
        samples = {}
        for row in payload["horizont"]:
            azimuth = number(row["azimuth"], "Azimut")
            dtm = number(row["hoehenwinkelDTM"], "Geländehorizont")
            dsm = number(row["hoehenwinkelDSM"], "Oberflächenhorizont")
            if not 0 <= azimuth <= 360 or not -90 <= dtm <= 90 or not -90 <= dsm <= 90:
                raise ValueError("Voibos-Horizontwinkel außerhalb des zulässigen Bereichs")
            normalized = azimuth % 360
            values = (max(0.0, dtm), max(0.0, dsm))
            if normalized in samples:
                if azimuth != 360 or samples[normalized] != values:
                    raise ValueError("Voibos-Horizont enthält widersprüchliche doppelte Azimute")
                continue
            samples[normalized] = values
        angles = sorted(samples)
        gaps = [right - left for left, right in zip(angles, angles[1:])]
        if len(angles) < 360:
            raise ValueError("Voibos-Horizont ist unvollständig")
        gaps.append(angles[0] + 360 - angles[-1])
        if max(gaps) > 1.001:
            raise ValueError("Voibos-Horizont enthält eine Winkellücke größer als 1°")
        profiles = {
            "terrain": tuple(
                HorizonPoint(azimuth_deg=a, elevation_deg=samples[a][0]) for a in angles
            ),
            "surface": tuple(
                HorizonPoint(azimuth_deg=a, elevation_deg=samples[a][1]) for a in angles
            ),
            "combined": tuple(
                HorizonPoint(azimuth_deg=a, elevation_deg=max(samples[a])) for a in angles
            ),
        }
        return profiles, {
            "longitude": query.longitude,
            "latitude": query.latitude,
            "height_above_ground_m": query.height_m,
            "ground_elevation_m": ground,
            "module_elevation_m": ground + query.height_m,
            "provider_height": payload["abfragehoehe"],
            "data_source": payload.get("datengrundlage"),
            "flight_year": payload.get("flugjahr"),
            "provider_version": payload.get("voibos"),
            "azimuth_resolution_max_deg": max(gaps),
            "samples": len(angles),
        }
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"Ungültige Voibos-Antwort: {error}") from error


def fetch_response(query: Query, *, session=None):
    client = session or requests
    with client.get(
        API_URL,
        params={
            "name": "sonnengang",
            "Koordinate": f"{query.longitude},{query.latitude}",
            "CRS": 4326,
            "H": query.height_m,
            "Output": "JSONDownload",
        },
        headers={"Accept": "application/json"},
        stream=True,
        timeout=(10, 90),
    ) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_content(64 * 1024):
            body.extend(chunk)
            if len(body) > 2 * 1024 * 1024:
                raise ValueError("Voibos-Antwort ist unerwartet groß")
    return json.loads(body)


def utc_date(value):
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        raise ValueError("Voibos-Cachezeitpunkt benötigt eine Zeitzone")
    return date.astimezone(timezone.utc)


def cache_entry(config, query, data_dir, now, *, force, offline, fetcher):
    key = hashlib.sha256(query.model_dump_json().encode()).hexdigest()[:24]
    path = data_dir / "voibos" / f"horizon-{key}.json"
    failure_path = path.with_suffix(".failure.json")
    cached, parsed = None, None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["schema_version"] != 1 or record["query"] != query.model_dump():
            raise ValueError("Voibos-Cache gehört zu einer anderen Abfrage")
        parsed = parse_response(record["response"], query)
        age = now - utc_date(record["fetched_at"])
        if age < timedelta(0):
            raise ValueError("Voibos-Cache liegt in der Zukunft")
        cached = record
        if not force and age <= timedelta(days=config.horizon.cache_days):
            return parsed, cached["fetched_at"], False
    except (OSError, ValueError, KeyError, TypeError):
        cached, parsed = None, None
    if offline:
        if cached is None:
            raise ValueError("Kein gültiger lokaler Voibos-Cache für diese Position und Modulhöhe")
        return parsed, cached["fetched_at"], True
    if not force:
        try:
            failure = json.loads(failure_path.read_text(encoding="utf-8"))
            age = now - utc_date(failure["attempted_at"])
            retry_pending = timedelta(0) <= age < timedelta(hours=config.horizon.voibos.retry_hours)
        except (OSError, ValueError, KeyError, TypeError):
            retry_pending = False
        if retry_pending:
            if cached is None:
                raise ValueError(
                    "Voibos-Wiederholungsfrist aktiv; horizon --force für neuen Versuch"
                )
            return parsed, cached["fetched_at"], True
    try:
        payload = (fetcher or fetch_response)(query)
        parsed_new = parse_response(payload, query)
        fetched_at = now.isoformat()
        write_json(
            path,
            {
                "schema_version": 1,
                "query": query.model_dump(),
                "fetched_at": fetched_at,
                "response": payload,
            },
        )
        failure_path.unlink(missing_ok=True)
        return parsed_new, fetched_at, False
    except (OSError, ValueError, TypeError) as error:
        write_json(failure_path, {"attempted_at": now.isoformat()})
        if cached is None:
            raise ValueError(f"Voibos nicht verfügbar und kein gültiger Cache: {error}") from error
        return parsed, cached["fetched_at"], True


def load_voibos_horizons(
    config: Config,
    data_dir: Path,
    *,
    now=None,
    force=False,
    offline=False,
    fetcher=None,
):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Voibos-Abrufzeitpunkt benötigt eine Zeitzone")
    now = now.astimezone(timezone.utc)
    if force and offline:
        raise ValueError("Voibos: force und offline schließen sich aus")
    records, profiles, observers, statuses = {}, {}, {}, {}
    mode = config.horizon.voibos.profile
    for array in config.arrays:
        query = Query(
            longitude=config.site.longitude if array.longitude is None else array.longitude,
            latitude=config.site.latitude if array.latitude is None else array.latitude,
            height_m=array.height_above_ground_m,
        )
        key = query.model_dump_json()
        if key not in records:
            records[key] = cache_entry(
                config, query, data_dir, now, force=force, offline=offline, fetcher=fetcher
            )
        (available, observer), fetched_at, stale = records[key]
        profiles[array.id] = available[mode]
        observers[array.id] = observer
        statuses[array.id] = {"fetched_at": fetched_at, "stale": stale}
    stale = any(status["stale"] for status in statuses.values())
    metadata = {
        "source": "voibos",
        "endpoint": API_URL,
        "profile": mode,
        "stale": stale,
        "observers": observers,
        "cache": statuses,
        "attribution": "Voibos / geoland.at / Rechenraum GmbH",
        "warning": (
            "Voibos: älteres Horizontprofil aus lokalem Cache; Aktualisierung ausstehend"
            if stale
            else "Voibos-Horizontauflösung wird beibehalten; keine elektrische Teilverschattung"
        ),
    }
    for observer in observers.values():
        if (
            observer["longitude"] == config.site.longitude
            and observer["latitude"] == config.site.latitude
        ):
            metadata["site_ground_elevation_m"] = observer["ground_elevation_m"]
            break
    return profiles, metadata
