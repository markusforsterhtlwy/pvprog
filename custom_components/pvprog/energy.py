"""Discovered by HA's energy platform; no new sensors or network requests here."""

from ._engine.energy import hourly_forecast
from .coordinator import PVProgCoordinator
from .entity import snapshot_current


async def async_get_solar_forecast(hass, config_entry_id):
    entry = hass.config_entries.async_get_entry(config_entry_id)
    coordinator = getattr(entry, "runtime_data", None)
    if (
        not isinstance(coordinator, PVProgCoordinator)
        or not coordinator.last_update_success
        or not snapshot_current(coordinator.data)
    ):
        return None
    return hourly_forecast(coordinator.data)
