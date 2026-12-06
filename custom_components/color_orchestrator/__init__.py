"""Color Orchestrator: daylight colour, patterns and native programs for lamps."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.start import async_at_started

from .zone import Zone

PLATFORMS = [Platform.SELECT, Platform.SWITCH, Platform.NUMBER, Platform.SENSOR]

type ColorOrchestratorConfigEntry = ConfigEntry[Zone]


async def async_setup_entry(
    hass: HomeAssistant, entry: ColorOrchestratorConfigEntry
) -> bool:
    """Set up a zone: entities restore their state, then the engine starts."""
    zone = Zone(hass, entry)
    entry.runtime_data = zone
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(async_at_started(hass, zone.async_start))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: ColorOrchestratorConfigEntry
) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        entry.runtime_data.async_stop()
    return unloaded


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
