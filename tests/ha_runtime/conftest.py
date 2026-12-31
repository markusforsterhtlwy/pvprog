"""Real Home Assistant fixtures, run separately with pytest-ha.ini on Linux."""

import importlib.util
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def native_runtime():
    if importlib.util.find_spec("homeassistant") is None:
        pytest.skip("Real Home Assistant tests require the Linux/Python 3.14 test environment")


@pytest.fixture(autouse=True)
def integration_package(hass, monkeypatch):
    """Expose the checkout beside the adapter's temporary custom_components package."""
    import custom_components

    component_path = str(Path(__file__).resolve().parents[2] / "custom_components")
    monkeypatch.setattr(
        custom_components, "__path__", [component_path, *custom_components.__path__]
    )


@pytest.fixture(autouse=True)
def mock_bluetooth_adapters():
    """PVPROG has no Bluetooth path; avoid the adapter's unrelated global hardware mock.

    pytest-homeassistant-custom-component 0.13.375 patches a habluetooth function
    removed from newer habluetooth releases. No Bluetooth integration is set up
    in these tests; the HA flow manager, registries and entity platforms stay real.
    """
    yield
