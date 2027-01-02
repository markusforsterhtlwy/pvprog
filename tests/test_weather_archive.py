import csv
import gzip
import importlib.util
import json
import sqlite3
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from test_icon_weather import icon_payload
from test_weather import payload

from pvprog.archive import ForecastArchive
from pvprog.weather import (
    CLOUD_FIELDS,
    HYBRID_MODEL,
    ICON_MODEL,
    MODEL,
    fetch_icon_weather,
    fetch_weather,
    minute_weather,
    parse_clouds_15,
    parse_icon_response,
)
from pvprog.weather_archive import cloud_at, weather_inputs


def cloud_payload():
    data = icon_payload()
    for field in CLOUD_FIELDS:
        data["minutely_15_units"][field] = "wmo code" if field == "weather_code" else "%"
        data["minutely_15"][field] = (
            [0, 1, 2, 3, None] if field == "weather_code" else [0, 5, 50, 100, None]
        )
    return data


def input_series(weather):
    times = pd.date_range("2026-06-21T00:00:30Z", periods=60, freq="min")
    return weather_inputs(
        weather, times, minute_weather(weather, times), "2026-06-21T00:00:00+00:00"
    )


def test_record_exact_api_cloud_instants_and_separate_radiation_means(weather):
    data = cloud_payload()
    fallback = deepcopy(data)
    for field in CLOUD_FIELDS:
        fallback["minutely_15"][field] = [3] * 5 if field == "weather_code" else [77] * 5
    met = replace(
        weather,
        model=HYBRID_MODEL,
        radiation_15=parse_icon_response(data),
        clouds_15=parse_clouds_15(fallback),
        icon_clouds_15=parse_clouds_15(data),
    )
    result = input_series(met)
    rows = result["intervals"]
    assert len(rows) == 4
    assert rows[0]["start"] == "2026-06-21T00:00:00+00:00"
    assert rows[0]["end"] == rows[0]["cloud_time"] == "2026-06-21T00:15:00+00:00"
    assert [row["ghi"] for row in rows] == [100, 200, 300, 800]
    assert [row["cloud_cover"] for row in rows] == [5, 50, 100, 77]
    assert [row["weather_code"] for row in rows] == [1, 2, 3, 3]
    assert [row["weather_condition"] for row in rows] == [
        "mainly_clear",
        "partly_cloudy",
        "overcast",
        "overcast",
    ]
    assert [row["radiation_resolution_minutes"] for row in rows] == [15, 15, 15, 60]
    assert rows[0]["cloud_field_models"]["cloud_cover"] == ICON_MODEL
    assert rows[-1]["cloud_field_models"]["cloud_cover"] == MODEL
    assert rows[0]["cloud_field_time_basis"]["cloud_cover"] == "api_15min_instant"
    raw = result["provider_series"]["icon_radiation_15"]["records"]
    assert raw[1]["time"] == rows[0]["end"] and raw[1]["ghi"] == rows[0]["ghi"]
    assert raw[-1]["ghi"] is None
    json.dumps(result, allow_nan=False)


def test_missing_context_stays_unknown_and_hourly_fallback_does_not_average_codes(weather):
    missing = input_series(weather)["intervals"][0]
    assert missing["cloud_cover"] is None and missing["weather_code"] is None
    assert missing["weather_condition"] is None and missing["cloud_status"] == "missing"
    frame = weather.hourly.copy()
    frame["cloud_cover"] = 0.0
    frame["weather_code"] = 0.0
    frame.loc[pd.Timestamp("2026-06-21T01:00Z"), ["cloud_cover", "weather_code"]] = [100, 3]
    result = input_series(replace(weather, hourly=frame))["intervals"]
    assert [row["cloud_cover"] for row in result] == [25, 50, 75, 100]
    assert [row["weather_code"] for row in result] == [0, 0, 0, 3]
    assert (
        result[0]["cloud_field_time_basis"]["cloud_cover"]
        == "linear_interpolation_of_hourly_instants"
    )
    assert result[0]["cloud_field_time_basis"]["weather_code"] == "hourly_code_previous_instant"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda p: p.update(minutely_15_units=None),
        lambda p: p["minutely_15"]["time"].__setitem__(1, p["minutely_15"]["time"][0]),
        lambda p: p.update(utc_offset_seconds=3600),
    ],
)
def test_invalid_optional_cloud_time_axis_never_breaks_radiation(mutation):
    data = cloud_payload()
    mutation(data)
    assert parse_clouds_15(data) is None


def test_bad_cloud_values_are_not_replaced_by_clear_sky(weather):
    data = cloud_payload()
    data["minutely_15"]["cloud_cover"][1] = 101
    data["minutely_15"]["weather_code"][1] = 2.5
    data["minutely_15_units"]["cloud_cover_low"] = "wrong"
    met = replace(weather, clouds_15=parse_clouds_15(data))
    row = cloud_at(met, pd.Timestamp("2026-06-21T00:15Z"), False)
    assert row["cloud_cover"] is None and row["weather_condition"] is None
    assert row["cloud_status"] == "partial" and row["cloud_cover_mid"] == 5


def test_weather_request_records_clouds_without_geometry_diagnostics(config):
    data = payload()
    data.update(
        {key: value for key, value in cloud_payload().items() if key.startswith("minutely_")}
    )

    class Client:
        def get(self, url, *, params, timeout):
            assert params["minutely_15"].split(",") == list(CLOUD_FIELDS)
            assert "weather_code" in params["hourly"]
            assert params["forecast_minutely_15"] == 3 * 96 + 8
            assert params["past_minutely_15"] == 104
            return self

        def raise_for_status(self):
            pass

        def json(self):
            return data

    result = fetch_weather(config.site, forecast_days=3, record_weather=True, session=Client())
    assert result.clouds_15.iloc[1].cloud_cover == 5


def test_optional_cloud_request_fallback_keeps_geo_and_icon_radiation(config, weather):
    calls = []

    class Client:
        def get(self, url, *, params, timeout):
            calls.append(deepcopy(params))
            failed = "minutely_15" in params and "weather_code" in params["minutely_15"]
            data = icon_payload() if params["models"] == ICON_MODEL else payload()
            return SimpleNamespace(
                status_code=400 if failed else 200, raise_for_status=lambda: None, json=lambda: data
            )

    base = fetch_weather(config.site, record_weather=True, session=Client())
    assert base.clouds_15 is None and len(calls) == 2
    calls.clear()
    hybrid = fetch_icon_weather(weather, config.site, record_weather=True, session=Client())
    assert hybrid.icon_status == "available" and hybrid.icon_clouds_15 is None
    assert len(calls) == 2 and "weather_code" not in calls[-1]["minutely_15"]


def test_weather_archive_is_immutable_without_diagnostics_or_actuals_and_exports(tmp_path, weather):
    data = input_series(replace(weather, clouds_15=parse_clouds_15(cloud_payload())))
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    issue = datetime(2026, 6, 21, tzinfo=timezone.utc)
    prediction = {
        "generated_at": issue.isoformat(),
        "forecast_start": issue.isoformat(),
        "forecast_end": (issue + timedelta(days=1)).isoformat(),
        "weather_inputs": data,
        "intervals": [],
    }
    archive.save_forecast(prediction, {}, "test", now=issue)
    prediction["weather_inputs"]["intervals"][0]["ghi"] = 999
    archive.save_forecast(prediction, {}, "test", now=issue + timedelta(minutes=1))
    with sqlite3.connect(archive.path) as connection:
        snapshots = [
            json.loads(gzip.decompress(row[0]))
            for row in connection.execute("SELECT payload_gzip FROM forecasts ORDER BY archived_at")
        ]
        assert connection.execute("SELECT COUNT(*) FROM actuals").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM diagnostic_runs").fetchone()[0] == 0
    assert snapshots[0]["forecast"]["weather_inputs"]["intervals"][0]["ghi"] != 999
    spec = importlib.util.spec_from_file_location(
        "export_weather", Path(__file__).parents[1] / "scripts/export-weather.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = tmp_path / "weather.csv"
    assert module.export(archive.path, output) == 8
    with output.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["cloud_cover"] == "5.0" and rows[0]["weather_code"] == "1"
    assert rows[0]["run_id"] != rows[-1]["run_id"]
    assert module.export(archive.path, output, latest_only=True) == 4
    jsonl = tmp_path / "weather.jsonl"
    assert module.export(archive.path, jsonl, format="jsonl") == 8
    assert json.loads(jsonl.read_text(encoding="utf-8").splitlines()[0])["cloud_cover"] == 5
    with pytest.raises(ValueError, match="nicht überschreiben"):
        module.export(archive.path, archive.path)


def test_weather_recording_does_not_change_physics_or_require_geometry_diagnostics(config, weather):
    from pvprog.engine import calculate_forecast

    cloud = parse_clouds_15(cloud_payload())
    config = config.model_copy(update={"forecast_days": 1})
    arguments = {
        "start": "2026-06-21T00:00Z",
        "generated_at": "2026-06-21T00:00Z",
        "include_today": True,
    }
    baseline = calculate_forecast(config, weather, **arguments)
    recorded = calculate_forecast(config, replace(weather, clouds_15=cloud), **arguments)
    assert baseline["intervals"] == recorded["intervals"]
    assert baseline["summary"] == recorded["summary"]
    assert "diagnostics" not in recorded
    target = "2026-06-21T00:15:00+00:00"
    actual_row = next(
        row for row in recorded["weather_inputs"]["intervals"] if row["end"] == target
    )
    baseline_row = next(
        row for row in baseline["weather_inputs"]["intervals"] if row["end"] == target
    )
    assert actual_row["cloud_cover"] == 5
    assert baseline_row["cloud_cover"] is None
