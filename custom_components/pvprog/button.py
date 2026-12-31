"""Explicit Voibos refresh without turning each weather poll into a horizon request."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([PVProgRefreshHorizonButton(entry.runtime_data)])


class PVProgRefreshHorizonButton(CoordinatorEntity, ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "refresh_horizon"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:weather-sunset"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry_id}:refresh_horizon"
        self._attr_device_info = {"identifiers": {(DOMAIN, coordinator.entry_id)}}

    @property
    def available(self):
        return True

    async def async_press(self):
        await self.coordinator.async_refresh_horizon()
