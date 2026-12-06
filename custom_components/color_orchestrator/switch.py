"""Auto/Manual switch: whether the zone controls its lamps."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import ColorOrchestratorConfigEntry
from .entity import ZoneEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ColorOrchestratorConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([AutoSwitch(entry.runtime_data, "auto")])


class AutoSwitch(ZoneEntity, SwitchEntity, RestoreEntity):
    """On = Auto (the zone sets colours), off = Manual."""

    @property
    def is_on(self) -> bool:
        return self.zone.auto

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None and last.state == STATE_OFF:
            self.zone.auto = False
        await super().async_added_to_hass()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.zone.async_set_auto(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.zone.async_set_auto(False)
