"""Base entity for zone controls."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .zone import Zone


class ZoneEntity(Entity):
    """An entity of one zone, updated when the zone notifies."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, zone: Zone, key: str) -> None:
        self.zone = zone
        self._attr_translation_key = key
        self._attr_unique_id = f"{zone.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, zone.entry.entry_id)},
            name=zone.name,
            manufacturer="Color Orchestrator",
            model="Colour zone",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.zone.async_add_listener(self.async_write_ha_state))
