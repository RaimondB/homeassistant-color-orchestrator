"""Config and options flow."""

from __future__ import annotations

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.color_orchestrator.const import (
    CONF_CALIBRATION,
    CONF_CURVE,
    CONF_KELVIN_OFFSET,
    CONF_LAMP,
    CONF_LIGHTS,
    CONF_LUX_SENSOR,
    CONF_MAX_BRIGHTNESS,
    CONF_MAX_KELVIN,
    CONF_MIN_BRIGHTNESS,
    CONF_MIN_KELVIN,
    CONF_NAME,
    CURVE_DAILY,
    CURVE_SUN_HEIGHT,
    DOMAIN,
)

# Serialize forms the way the frontend does: HA 2026.x renders data_schema
# with probatio.to_field_list, older releases with voluptuous_serialize.
try:
    from probatio import to_field_list as serialize_schema
except ImportError:  # Home Assistant before the probatio switch
    from voluptuous_serialize import convert as serialize_schema

_INPUT = {
    CONF_NAME: "Ledstrip",
    CONF_LIGHTS: ["light.strip"],
    CONF_LUX_SENSOR: "sensor.zithoek_lux",
    CONF_MIN_KELVIN: 1000,
    CONF_MAX_KELVIN: 6000,
}


def _serializable(result) -> None:
    serialize_schema(result["data_schema"], custom_serializer=cv.custom_serializer)


async def test_create_zone(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    _serializable(result)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Ledstrip"
    assert result["options"] == {
        CONF_LIGHTS: ["light.strip"],
        CONF_LUX_SENSOR: "sensor.zithoek_lux",
        CONF_MIN_KELVIN: 1000,
        CONF_MAX_KELVIN: 6000,
        CONF_CURVE: CURVE_DAILY,  # the default for a new zone
    }


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({CONF_MIN_KELVIN: 6000, CONF_MAX_KELVIN: 1000}, {"base": "kelvin_range"}),
        ({CONF_LIGHTS: []}, {CONF_LIGHTS: "no_lights"}),
    ],
)
async def test_invalid_input(hass: HomeAssistant, change, error) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**_INPUT, **change}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == error
    _serializable(result)


async def test_options_change_lamps_and_drop_lux(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _INPUT)
    entry = result["result"]
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "zone"}
    )
    assert result["type"] is FlowResultType.FORM
    _serializable(result)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_LIGHTS: ["light.strip", "light.hue"],
            CONF_MIN_KELVIN: 1500,
            CONF_MAX_KELVIN: 5500,
            CONF_CURVE: CURVE_SUN_HEIGHT,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_LIGHTS: ["light.strip", "light.hue"],
        CONF_LUX_SENSOR: None,
        CONF_MIN_KELVIN: 1500,
        CONF_MAX_KELVIN: 5500,
        CONF_CURVE: CURVE_SUN_HEIGHT,
    }
    await hass.config_entries.async_unload(entry.entry_id)


async def test_zone_without_curve_keeps_sun_height(hass: HomeAssistant) -> None:
    """Editing a zone made before 1.2 doesn't change its curve unasked."""
    options = {k: v for k, v in _INPUT.items() if k != CONF_NAME}
    entry = MockConfigEntry(domain=DOMAIN, title="Old", data={}, options=options)
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "zone"}
    )
    await hass.config_entries.options.async_configure(result["flow_id"], options)
    assert entry.options[CONF_CURVE] == CURVE_SUN_HEIGHT


async def _zone_entry(hass: HomeAssistant, lights: list[str]):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**_INPUT, CONF_LIGHTS: lights}
    )
    await hass.async_block_till_done()
    return result["result"]


async def _calibrate(hass: HomeAssistant, entry, lamp: str, offset: int):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "lamp"}
    )
    assert result["type"] is FlowResultType.FORM
    _serializable(result)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_LAMP: lamp}
    )
    assert result["step_id"] == "calibrate"
    _serializable(result)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_KELVIN_OFFSET: offset}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_lamp_calibration_set_kept_and_removed(hass: HomeAssistant) -> None:
    entry = await _zone_entry(hass, ["light.strip", "light.hue_go"])
    await _calibrate(hass, entry, "light.hue_go", 600)
    assert entry.options[CONF_CALIBRATION] == {
        "light.hue_go": {CONF_KELVIN_OFFSET: 600}
    }
    assert entry.options[CONF_LIGHTS] == ["light.strip", "light.hue_go"]

    # Editing the zone keeps the calibration of a lamp that stays...
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "zone"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_LIGHTS: ["light.strip", "light.hue_go"],
            CONF_MIN_KELVIN: 1000,
            CONF_MAX_KELVIN: 6000,
        },
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_CALIBRATION] == {
        "light.hue_go": {CONF_KELVIN_OFFSET: 600}
    }

    # ...and 0 removes it.
    await _calibrate(hass, entry, "light.hue_go", 0)
    assert CONF_CALIBRATION not in entry.options
    await hass.config_entries.async_unload(entry.entry_id)


async def test_brightness_range_checked_and_stored(hass: HomeAssistant) -> None:
    entry = await _zone_entry(hass, ["light.strip"])
    result = await hass.config_entries.options.async_init(entry.entry_id)
    for step in ({"next_step_id": "lamp"}, {CONF_LAMP: "light.strip"}):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], step
        )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_MIN_BRIGHTNESS: 60, CONF_MAX_BRIGHTNESS: 60}
    )
    assert result["errors"] == {"base": "brightness_range"}
    _serializable(result)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_MIN_BRIGHTNESS: 20, CONF_MAX_BRIGHTNESS: 100}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    # Only what differs from the defaults.
    assert entry.options[CONF_CALIBRATION] == {"light.strip": {CONF_MIN_BRIGHTNESS: 20}}
    await hass.config_entries.async_unload(entry.entry_id)
