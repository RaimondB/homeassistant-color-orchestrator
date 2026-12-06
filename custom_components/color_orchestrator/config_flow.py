"""Config and options flow: a zone is a name, lamps, a lux sensor and a range."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .const import (
    CONF_LIGHTS,
    CONF_LUX_SENSOR,
    CONF_MAX_KELVIN,
    CONF_MIN_KELVIN,
    CONF_NAME,
    DEFAULT_MAX_KELVIN,
    DEFAULT_MIN_KELVIN,
    DOMAIN,
)

_KELVIN = NumberSelector(
    NumberSelectorConfig(
        min=1000,
        max=10000,
        step=100,
        unit_of_measurement="K",
        mode=NumberSelectorMode.BOX,
    )
)


def _zone_schema(values: dict[str, Any], *, with_name: bool) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if with_name:
        fields[vol.Required(CONF_NAME, default=values.get(CONF_NAME, ""))] = (
            TextSelector()
        )
    fields[vol.Required(CONF_LIGHTS, default=values.get(CONF_LIGHTS, []))] = (
        EntitySelector(EntitySelectorConfig(domain="light", multiple=True))
    )
    fields[
        vol.Optional(
            CONF_LUX_SENSOR,
            description={"suggested_value": values.get(CONF_LUX_SENSOR)},
        )
    ] = EntitySelector(
        EntitySelectorConfig(domain="sensor", device_class="illuminance")
    )
    fields[
        vol.Required(
            CONF_MIN_KELVIN, default=values.get(CONF_MIN_KELVIN, DEFAULT_MIN_KELVIN)
        )
    ] = _KELVIN
    fields[
        vol.Required(
            CONF_MAX_KELVIN, default=values.get(CONF_MAX_KELVIN, DEFAULT_MAX_KELVIN)
        )
    ] = _KELVIN
    return vol.Schema(fields)


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    if not user_input.get(CONF_LIGHTS):
        return {CONF_LIGHTS: "no_lights"}
    if user_input[CONF_MIN_KELVIN] >= user_input[CONF_MAX_KELVIN]:
        return {"base": "kelvin_range"}
    return {}


def _zone_options(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        CONF_LIGHTS: list(user_input[CONF_LIGHTS]),
        CONF_LUX_SENSOR: user_input.get(CONF_LUX_SENSOR) or None,
        CONF_MIN_KELVIN: int(user_input[CONF_MIN_KELVIN]),
        CONF_MAX_KELVIN: int(user_input[CONF_MAX_KELVIN]),
    }


class ColorOrchestratorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create a colour zone."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                return self.async_create_entry(
                    title=user_input[CONF_NAME].strip() or "Colour zone",
                    data={},
                    options=_zone_options(user_input),
                )
        return self.async_show_form(
            step_id="user",
            data_schema=_zone_schema(user_input or {}, with_name=True),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ColorOrchestratorOptionsFlow(config_entry)


class ColorOrchestratorOptionsFlow(OptionsFlow):
    """Change a zone's lamps, lux sensor or colour-temperature range."""

    def __init__(self, entry: ConfigEntry) -> None:
        # Own attribute: when the framework sets self.config_entry varies by
        # HA version (see the ha-integration-dev skill).
        self._entry = entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                return self.async_create_entry(data=_zone_options(user_input))
        values = user_input or {**self._entry.data, **self._entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=_zone_schema(values, with_name=False),
            errors=errors,
        )
