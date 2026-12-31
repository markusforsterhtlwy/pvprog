from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from pvprog.config import load_config
from pvprog.weather import Weather


@pytest.fixture
def config():
    # Legacy 48-hour examples stay covered; weekly/default behaviour has separate tests.
    return load_config(Path(__file__).parents[1] / "examples" / "config.example.json").model_copy(
        update={"forecast_days": 2}
    )


@pytest.fixture
def weather():
    frame = pd.DataFrame(
        {"ghi": 800.0, "dni": 700.0, "dhi": 150.0, "temp_air": 20.0, "wind_speed": 2.0},
        index=pd.date_range("2026-06-20T20:00Z", periods=54, freq="h"),
    )
    return Weather(frame, datetime(2026, 6, 21, tzinfo=timezone.utc), "Test fixture")
