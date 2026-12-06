"""Config and options flow."""

from __future__ import annotations

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv

from custom_components.color_orchestrator.const import (
    CONF_LIGHTS,
    CONF_LUX_SENSOR,
    CONF_MAX_KELVIN,
    CONF_MIN_KELVIN,
    CONF_NAME,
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
    assert result["type"] is FlowResultType.FORM
    _serializable(result)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_LIGHTS: ["light.strip", "light.hue"],
            CONF_MIN_KELVIN: 1500,
            CONF_MAX_KELVIN: 5500,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_LIGHTS: ["light.strip", "light.hue"],
        CONF_LUX_SENSOR: None,
        CONF_MIN_KELVIN: 1500,
        CONF_MAX_KELVIN: 5500,
    }
    await hass.config_entries.async_unload(entry.entry_id)
