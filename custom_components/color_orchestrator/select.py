"""Zone mode: daylight, software patterns, or a lamp's native programs."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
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
    async_add_entities([ModeSelect(entry.runtime_data, "mode")])


class ModeSelect(ZoneEntity, SelectEntity, RestoreEntity):
    """Which source drives the zone."""

    @property
    def options(self) -> list[str]:
        return self.zone.available_modes

    @property
    def current_option(self) -> str | None:
        return self.zone.mode

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None and last.state in self.zone.available_modes:
            self.zone.mode = last.state
        await super().async_added_to_hass()

    async def async_select_option(self, option: str) -> None:
        await self.zone.async_set_mode(option)
