import json

import pytest
from pydantic import ValidationError

from pvprog.config import Config


@pytest.mark.parametrize(
    "mutation",
    [
        lambda raw: raw["arrays"][0].update(inverter_id="unknown"),
        lambda raw: raw["arrays"][0].update(azimuth_deg=360),
        lambda raw: raw["arrays"][0].update(peak_power_kwp=0),
        lambda raw: raw["arrays"][0].update(loss_fraction=1),
        lambda raw: raw["site"].update(latitude=float("nan")),
        lambda raw: raw["site"].update(latitude="48.3"),
        lambda raw: raw["site"].update(timezone="UTC"),
        lambda raw: raw["arrays"][0].update(unknown_setting=True),
        lambda raw: raw["arrays"][0].update(latitude=48.3),
        lambda raw: raw["horizon"]["voibos"].update(profile="unknown"),
        lambda raw: raw["horizon"]["voibos"].update(retry_hours=0),
        lambda raw: raw["horizon"].update(cache_days=0),
        lambda raw: raw["horizon"].update(source="local"),
        lambda raw: raw.update(forecast_days=0),
        lambda raw: raw.update(forecast_days=8),
        lambda raw: raw.update(forecast_days=3.5),
        lambda raw: raw.update(forecast_days=True),
        lambda raw: raw["arrays"][1].update(id="ost"),
        lambda raw: raw["inverters"].append(raw["inverters"][0]),
        lambda raw: raw["arrays"][0].update(
            manual_horizon=[
                {"azimuth_deg": 0, "elevation_deg": 10},
                {"azimuth_deg": 0, "elevation_deg": 20},
            ]
        ),
    ],
)
def test_invalid_config_rejected(config, mutation):
    raw = json.loads(config.model_dump_json())
    mutation(raw)
    with pytest.raises(ValidationError):
        Config.model_validate(raw)


def test_missing_forecast_range_defaults_to_seven_days(config):
    raw = config.model_dump(mode="json")
    raw.pop("forecast_days")
    assert Config.model_validate(raw).forecast_days == 7
