"""Native Home Assistant integration for locally computed PV forecasts."""

from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from .const import PLATFORMS
from .coordinator import PVProgCoordinator
from .registry import cleanup_removed_scopes


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = PVProgCoordinator(hass, entry)
    await coordinator.async_record_actuals(refresh=False)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    # Do this before registering our options listener, avoiding a second reload
    # when an options change also renames the plant.
    if getattr(entry, "title", coordinator.plant.site.name) != coordinator.plant.site.name:
        hass.config_entries.async_update_entry(entry, title=coordinator.plant.site.name)
    cleanup_removed_scopes(hass, entry, coordinator)
    entry.async_on_unload(entry.add_update_listener(_async_update_options))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(coordinator.async_stop_maintenance)
    coordinator.async_start_maintenance()

    @callback
    def tick(now):
        # Re-evaluate age and calendar-day availability even if a refresh hangs.
        coordinator.async_update_listeners()
        coordinator.async_start_maintenance()

    entry.async_on_unload(async_track_time_interval(hass, tick, timedelta(minutes=1)))
    return True


async def _async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
