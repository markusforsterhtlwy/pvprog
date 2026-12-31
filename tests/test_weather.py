from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from pvprog.weather import CLOUD_VARIABLES, VARIABLES, fetch_weather, minute_weather, parse_response


def payload():
    return {
        "utc_offset_seconds": 0,
        "hourly_units": {key: unit for key, (_col, unit) in VARIABLES.items()},
        "hourly": {
            "time": ["2026-06-21T09:00", "2026-06-21T10:00", "2026-06-21T11:00"],
            "shortwave_radiation": [100, 200, 300],
            "direct_normal_irradiance": [100, 200, 300],
            "diffuse_radiation": [50, 50, 50],
            "temperature_2m": [10, 20, 30],
            "wind_speed_10m": [1, 2, 3],
        },
    }


def test_backward_hour_means_and_instant_temperature():
    weather = parse_response(payload(), datetime.now(timezone.utc))
    times = pd.to_datetime(["2026-06-21T09:00:30Z", "2026-06-21T10:00:30Z"])
    minutes = minute_weather(weather, times)
    assert minutes.ghi.tolist() == [200, 300]
    assert minutes.temp_air.iloc[0] == pytest.approx(10 + 10 / 120)
    assert minutes.wind_speed.iloc[0] == pytest.approx(1 + 1 / 120)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda p: p["hourly"]["shortwave_radiation"].__setitem__(1, None),
        lambda p: p["hourly"]["wind_speed_10m"].__setitem__(1, -1),
        lambda p: p["hourly"]["temperature_2m"].__setitem__(1, np.inf),
        lambda p: p["hourly"]["time"].__setitem__(1, "2026-06-21T09:00"),
        lambda p: p["hourly"]["time"].__setitem__(2, "2026-06-21T12:00"),
        lambda p: p["hourly_units"].update(wind_speed_10m="km/h"),
        lambda p: p.update(utc_offset_seconds=3600),
        lambda p: p["hourly"].update(diffuse_radiation=[0]),
    ],
)
def test_malformed_weather_rejected(mutation):
    data = payload()
    mutation(data)
    with pytest.raises(ValueError, match="Ungültige Wetterantwort"):
        parse_response(data, datetime.now(timezone.utc))


def test_missing_forecast_hours_are_not_filled():
    weather = parse_response(payload(), datetime.now(timezone.utc))
    with pytest.raises(ValueError, match="vollständigen Prognosezeitraum"):
        minute_weather(weather, pd.date_range("2026-06-21T10:00:30Z", periods=121, freq="min"))


def test_adapter_requests_seamless_model_and_si_units(config):
    class Client:
        def get(self, url, *, params, timeout):
            assert url == "https://api.open-meteo.com/v1/forecast"
            assert params["models"] == "geosphere_seamless"
            assert params["wind_speed_unit"] == "ms"
            assert params["forecast_hours"] == 170
            assert params["past_hours"] >= 26
            assert params["timezone"] == "UTC"
            assert params["elevation"] == config.site.elevation_m
            return self

        def raise_for_status(self):
            pass

        def json(self):
            return payload()

    assert len(fetch_weather(config.site, session=Client()).hourly) == 3


@pytest.mark.parametrize("days", [1, 2, 4, 7])
def test_adapter_uses_selected_range_with_interpolation_margin(config, days):
    class Client:
        def get(self, url, *, params, timeout):
            assert params["models"] == "geosphere_seamless"
            assert params["forecast_hours"] == days * 24 + 2
            return self

        def raise_for_status(self):
            pass

        def json(self):
            return payload()

    fetch_weather(config.site, forecast_days=days, session=Client())


def test_optional_clouds_are_interpolated_but_do_not_change_radiation():
    data = payload()
    for key in CLOUD_VARIABLES:
        data["hourly_units"][key] = "%"
        data["hourly"][key] = [0, 60, 100]
    weather = parse_response(data, datetime.now(timezone.utc), clouds_requested=True)
    assert weather.cloud_status == "complete"
    times = pd.to_datetime(["2026-06-21T09:30:00Z"])
    minute = minute_weather(weather, times)
    assert minute.cloud_cover.iloc[0] == 30
    assert minute.ghi.iloc[0] == 200  # Radiation remains a backward hour mean.
    data["hourly"]["cloud_cover_high"][1] = None
    data["hourly"]["cloud_cover_low"][1] = 110
    weather = parse_response(data, datetime.now(timezone.utc), clouds_requested=True)
    assert weather.cloud_status == "partial"
    minute = minute_weather(weather, times)
    assert np.isnan(minute.cloud_cover_high.iloc[0])
    assert np.isnan(minute.cloud_cover_low.iloc[0])
    assert minute.ghi.iloc[0] == 200


@pytest.mark.parametrize("fallbacks", [0, 1, 2])
def test_cloud_requests_degrade_without_breaking_forecast(config, fallbacks):
    from types import SimpleNamespace

    calls = []

    class Client:
        def get(self, url, *, params, timeout):
            calls.append(params["hourly"])
            data = payload()
            for key in CLOUD_VARIABLES:
                if key in params["hourly"]:
                    data["hourly_units"][key] = "%"
                    data["hourly"][key] = [10, 20, 30]
            return SimpleNamespace(
                status_code=400 if len(calls) <= fallbacks else 200,
                raise_for_status=lambda: None,
                json=lambda: data,
            )

    weather = fetch_weather(config.site, session=Client(), diagnostics=True)
    assert len(calls) == fallbacks + 1 and "cloud_cover_high" in calls[0]
    assert weather.cloud_status == ("complete" if fallbacks == 0 else "partial")
    if fallbacks == 2:
        assert calls[-1] == ",".join(VARIABLES)
