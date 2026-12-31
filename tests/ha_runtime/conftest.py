"""Real Home Assistant fixtures, run separately with pytest-ha.ini on Linux."""

import importlib.util

import pytest


@pytest.fixture(autouse=True)
def native_runtime():
    if importlib.util.find_spec("homeassistant") is None:
        pytest.skip("Real Home Assistant tests require the Linux/Python 3.14 test environment")
