"""What daylight currently asks for: colour temperature and brightness."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ColorOrchestratorConfigEntry
from .entity import ZoneEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ColorOrchestratorConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    zone = entry.runtime_data
    entities: list[SensorEntity] = [DaylightColorTemperature(zone, "color_temperature")]
    if zone.lux_sensor is not None:
        entities.append(DaylightBrightness(zone, "daylight_brightness"))
    async_add_entities(entities)


class DaylightColorTemperature(ZoneEntity, SensorEntity):
    """Colour temperature the sun position gives right now."""

    _attr_native_unit_of_measurement = UnitOfTemperature.KELVIN
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    @property
    def native_value(self) -> float | None:
        daylight = self.zone.daylight
        return None if daylight is None else daylight.kelvin


class DaylightBrightness(ZoneEntity, SensorEntity):
    """Brightness the room's lux asks for right now."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    @property
    def native_value(self) -> float | None:
        daylight = self.zone.daylight
        return None if daylight is None else daylight.brightness_pct
