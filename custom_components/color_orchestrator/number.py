"""Zone settings: white level, brightness levels, pattern speed."""

from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import LIGHT_LUX, PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ColorOrchestratorConfigEntry
from .const import (
    SETTING_LUX_BRIGHT,
    SETTING_LUX_DARK,
    SETTING_MAX_BRIGHTNESS,
    SETTING_MIN_BRIGHTNESS,
    SETTING_NIGHT_BRIGHTNESS,
    SETTING_SPEED,
    SETTING_WHITE_LEVEL,
    SETTINGS,
)
from .entity import ZoneEntity
from .zone import Zone

_UNITS = {
    SETTING_WHITE_LEVEL: PERCENTAGE,
    SETTING_MIN_BRIGHTNESS: PERCENTAGE,
    SETTING_MAX_BRIGHTNESS: PERCENTAGE,
    SETTING_LUX_DARK: LIGHT_LUX,
    SETTING_LUX_BRIGHT: LIGHT_LUX,
    SETTING_SPEED: "x",
    SETTING_NIGHT_BRIGHTNESS: PERCENTAGE,
}
# Brightness follows lux only when the zone has a lux sensor.
_LUX_SETTINGS = (
    SETTING_MIN_BRIGHTNESS,
    SETTING_MAX_BRIGHTNESS,
    SETTING_LUX_DARK,
    SETTING_LUX_BRIGHT,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ColorOrchestratorConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    zone = entry.runtime_data
    keys = [
        key
        for key in SETTINGS
        if key not in _LUX_SETTINGS or zone.lux_sensor is not None
    ]
    async_add_entities(SettingNumber(zone, key) for key in keys)


class SettingNumber(ZoneEntity, RestoreNumber):
    """One zone setting, restored across restarts."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, zone: Zone, key: str) -> None:
        super().__init__(zone, key)
        self._key = key
        _, low, high, step = SETTINGS[key]
        self._attr_native_min_value = low
        self._attr_native_max_value = high
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = _UNITS[key]
        lux = key in (SETTING_LUX_DARK, SETTING_LUX_BRIGHT)
        self._attr_mode = NumberMode.BOX if lux else NumberMode.SLIDER

    @property
    def native_value(self) -> float:
        return self.zone.settings[self._key]

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self.zone.settings[self._key] = float(last.native_value)
        await super().async_added_to_hass()

    async def async_set_native_value(self, value: float) -> None:
        await self.zone.async_set_setting(self._key, value)
