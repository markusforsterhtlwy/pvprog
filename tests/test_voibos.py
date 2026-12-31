import copy
import json
from datetime import datetime, timedelta, timezone

import pytest
import requests

from pvprog.config import VoibosSettings
from pvprog.voibos import Query, fetch_response, load_voibos_horizons, parse_response


def payload(query=None):
    query = query or Query(longitude=14.2858, latitude=48.3069, height_m=8)
    return {
        "abfragestatus": "erfolgreich",
        "abfragekoordinaten": {
            "rechtswert": query.longitude,
            "hochwert": query.latitude,
            "CRS": 4326,
        },
        "abfragehoehe": f"261.4 (+{query.height_m:.1f})",
        "datengrundlage": "Synthetic test data",
        "flugjahr": "2023",
        "voibos": "test-version",
        "horizont": [
            {
                "azimuth": azimuth,
                "hoehenwinkelDTM": -1 if azimuth == 0 else 3,
                "hoehenwinkelDSM": 12 if 80 <= azimuth <= 100 else 5,
            }
            for azimuth in range(360)
        ],
    }


def test_profiles_and_provider_height():
    query = Query(longitude=14.2858, latitude=48.3069, height_m=8)
    profiles, observer = parse_response(payload(), query)
    assert len(profiles["combined"]) == 360
    assert profiles["terrain"][0].elevation_deg == 0
    assert profiles["surface"][90].elevation_deg == 12
    assert observer["ground_elevation_m"] == 261.4
    assert observer["module_elevation_m"] == pytest.approx(269.4)
    assert observer["azimuth_resolution_max_deg"] == 1


@pytest.mark.parametrize(
    "mutation",
    [
        lambda p: p.update(abfragestatus="außerhalb des Datenbereichs"),
        lambda p: p["abfragekoordinaten"].update(rechtswert=15),
        lambda p: p["abfragekoordinaten"].update(CRS=31255),
        lambda p: p.update(abfragehoehe="261.4 (+2.0)"),
        lambda p: p.update(abfragehoehe="n/a"),
        lambda p: p["horizont"].pop(),
        lambda p: p["horizont"][90].update(hoehenwinkelDSM="n/a"),
        lambda p: p["horizont"][90].update(hoehenwinkelDTM=float("nan")),
        lambda p: p["horizont"][90].update(hoehenwinkelDSM=91),
        lambda p: p["horizont"][90].update(azimuth=True),
        lambda p: p["horizont"].append(copy.deepcopy(p["horizont"][90])),
    ],
)
def test_invalid_or_incomplete_voibos_response_rejected(mutation):
    data = payload()
    mutation(data)
    with pytest.raises(ValueError, match="Ungültige Voibos-Antwort"):
        parse_response(data, Query(longitude=14.2858, latitude=48.3069, height_m=8))


def test_identical_closing_north_point_is_normalized():
    data = payload()
    north = dict(data["horizont"][0], azimuth=360)
    data["horizont"].append(north)
    profiles, _ = parse_response(data, Query(longitude=14.2858, latitude=48.3069, height_m=8))
    assert len(profiles["combined"]) == 360


def test_shared_query_cache_offline_and_height_specific_invalidation(config, tmp_path):
    now = datetime(2026, 12, 29, tzinfo=timezone.utc)
    calls = []

    def fetch(query):
        calls.append(query)
        return payload(query)

    profiles, metadata = load_voibos_horizons(config, tmp_path, now=now, fetcher=fetch)
    assert len(calls) == 1  # two roof faces at the same coordinate and height
    assert profiles["ost"] == profiles["west"]
    assert metadata["site_ground_elevation_m"] == 261.4
    assert not metadata["stale"]

    def forbidden(*args):
        raise AssertionError("No online request expected")

    again, _ = load_voibos_horizons(
        config, tmp_path, now=now + timedelta(days=1), fetcher=forbidden
    )
    assert again == profiles
    assert load_voibos_horizons(config, tmp_path, now=now, offline=True)[0] == profiles
    changed = config.model_copy(
        update={
            "arrays": (
                config.arrays[0].model_copy(update={"height_above_ground_m": 20.0}),
                config.arrays[1],
            )
        }
    )
    with pytest.raises(ValueError, match="Position und Modulhöhe"):
        load_voibos_horizons(changed, tmp_path, now=now, offline=True)
    load_voibos_horizons(changed, tmp_path, now=now, fetcher=fetch)
    assert len(calls) == 2


def test_failed_refresh_keeps_valid_profile_and_limits_retries(config, tmp_path):
    now = datetime(2026, 12, 29, tzinfo=timezone.utc)
    original, _ = load_voibos_horizons(config, tmp_path, now=now, fetcher=payload)
    attempts = []

    def offline(query):
        attempts.append(query)
        raise requests.ConnectionError("offline")

    later = now + timedelta(days=366)
    cached, metadata = load_voibos_horizons(config, tmp_path, now=later, fetcher=offline)
    assert cached == original and metadata["stale"]
    load_voibos_horizons(config, tmp_path, now=later + timedelta(minutes=15), fetcher=offline)
    assert len(attempts) == 1
    load_voibos_horizons(config, tmp_path, now=later + timedelta(hours=25), fetcher=offline)
    assert len(attempts) == 2
    _, metadata = load_voibos_horizons(config, tmp_path, now=later, force=True, fetcher=payload)
    assert not metadata["stale"]


def test_error_without_cache_is_explicit_and_never_uses_flat_profile(config, tmp_path):
    now = datetime(2026, 12, 29, tzinfo=timezone.utc)

    def offline(query):
        raise requests.Timeout("offline")

    with pytest.raises(ValueError, match="kein gültiger Cache"):
        load_voibos_horizons(config, tmp_path, now=now, fetcher=offline)
    with pytest.raises(ValueError, match="Wiederholungsfrist"):
        load_voibos_horizons(config, tmp_path, now=now + timedelta(minutes=15), fetcher=offline)


def test_profile_selection_reuses_response(config, tmp_path):
    now = datetime(2026, 12, 29, tzinfo=timezone.utc)
    load_voibos_horizons(config, tmp_path, now=now, fetcher=payload)
    config = config.model_copy(
        update={
            "horizon": config.horizon.model_copy(
                update={"voibos": VoibosSettings(profile="terrain")}
            )
        }
    )
    profiles, metadata = load_voibos_horizons(config, tmp_path, now=now, offline=True)
    assert profiles["ost"][90].elevation_deg == 3
    assert metadata["profile"] == "terrain"


def test_wrong_or_corrupt_cache_does_not_get_used(config, tmp_path):
    now = datetime(2026, 12, 29, tzinfo=timezone.utc)
    load_voibos_horizons(config, tmp_path, now=now, fetcher=payload)
    path = next((tmp_path / "voibos").glob("horizon-*.json"))
    record = json.loads(path.read_text(encoding="utf-8"))
    record["response"]["horizont"][0]["hoehenwinkelDSM"] = None
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="Kein gültiger lokaler Voibos-Cache"):
        load_voibos_horizons(config, tmp_path, now=now, offline=True)


def test_adapter_uses_lon_lat_height_and_only_json_download():
    class Client:
        def get(self, url, *, params, **kwargs):
            assert params["Koordinate"] == "14.2858,48.3069"
            assert params["CRS"] == 4326 and params["H"] == 8
            assert params["Output"] == "JSONDownload"
            return self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def raise_for_status(self):
            pass

        def iter_content(self, size):
            yield json.dumps(payload()).encode()

    query = Query(longitude=14.2858, latitude=48.3069, height_m=8)
    assert len(fetch_response(query, session=Client())["horizont"]) == 360
