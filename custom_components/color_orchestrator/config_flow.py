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
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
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
    CURVES,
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


_CURVE = SelectSelector(
    SelectSelectorConfig(
        options=list(CURVES),
        translation_key="curve",
        mode=SelectSelectorMode.LIST,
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
    # Zones from before the setting existed keep the curve they had.
    default_curve = CURVE_DAILY if with_name else CURVE_SUN_HEIGHT
    fields[vol.Required(CONF_CURVE, default=values.get(CONF_CURVE, default_curve))] = (
        _CURVE
    )
    return vol.Schema(fields)


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    if not user_input.get(CONF_LIGHTS):
        return {CONF_LIGHTS: "no_lights"}
    if user_input[CONF_MIN_KELVIN] >= user_input[CONF_MAX_KELVIN]:
        return {"base": "kelvin_range"}
    return {}


_KELVIN_OFFSET = NumberSelector(
    NumberSelectorConfig(
        min=-2000,
        max=3000,
        step=50,
        unit_of_measurement="K",
        mode=NumberSelectorMode.BOX,
    )
)


def _brightness_limit(low: int, high: int) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=low,
            max=high,
            step=1,
            unit_of_measurement="%",
            mode=NumberSelectorMode.BOX,
        )
    )


# What an uncalibrated lamp has; only other values are stored.
_CALIBRATION_DEFAULTS = {
    CONF_KELVIN_OFFSET: 0,
    CONF_MIN_BRIGHTNESS: 0,
    CONF_MAX_BRIGHTNESS: 100,
}
_CALIBRATION_SELECTORS = {
    CONF_KELVIN_OFFSET: _KELVIN_OFFSET,
    CONF_MIN_BRIGHTNESS: _brightness_limit(0, 99),
    CONF_MAX_BRIGHTNESS: _brightness_limit(1, 100),
}


def _zone_options(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        CONF_LIGHTS: list(user_input[CONF_LIGHTS]),
        CONF_LUX_SENSOR: user_input.get(CONF_LUX_SENSOR) or None,
        CONF_MIN_KELVIN: int(user_input[CONF_MIN_KELVIN]),
        CONF_MAX_KELVIN: int(user_input[CONF_MAX_KELVIN]),
        CONF_CURVE: user_input[CONF_CURVE],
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
    """Change a zone's settings, or calibrate one of its lamps."""

    def __init__(self, entry: ConfigEntry) -> None:
        # Own attribute: when the framework sets self.config_entry varies by
        # HA version (see the ha-integration-dev skill).
        self._entry = entry
        self._lamp: str | None = None

    @property
    def _current(self) -> dict[str, Any]:
        return {**self._entry.data, **self._entry.options}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["zone", "lamp"])

    async def async_step_zone(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                options = _zone_options(user_input)
                # Keep calibrations of lamps still in the zone.
                calibration = {
                    lamp: values
                    for lamp, values in (
                        self._current.get(CONF_CALIBRATION) or {}
                    ).items()
                    if lamp in options[CONF_LIGHTS]
                }
                if calibration:
                    options[CONF_CALIBRATION] = calibration
                return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="zone",
            data_schema=_zone_schema(user_input or self._current, with_name=False),
            errors=errors,
        )

    async def async_step_lamp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the lamp to calibrate."""
        lights = list(self._current.get(CONF_LIGHTS) or [])
        if user_input is not None:
            self._lamp = user_input[CONF_LAMP]
            return await self.async_step_calibrate()
        return self.async_show_form(
            step_id="lamp",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LAMP): EntitySelector(
                        EntitySelectorConfig(domain="light", include_entities=lights)
                    )
                }
            ),
        )

    async def async_step_calibrate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set the lamp's Kelvin offset and brightness range."""
        assert self._lamp is not None
        current = self._current
        calibration = dict(current.get(CONF_CALIBRATION) or {})
        errors: dict[str, str] = {}
        if user_input is not None:
            values = {key: int(user_input[key]) for key in _CALIBRATION_DEFAULTS}
            if values[CONF_MIN_BRIGHTNESS] >= values[CONF_MAX_BRIGHTNESS]:
                errors["base"] = "brightness_range"
            else:
                changed = {
                    key: value
                    for key, value in values.items()
                    if value != _CALIBRATION_DEFAULTS[key]
                }
                calibration.pop(self._lamp, None)
                if changed:
                    calibration[self._lamp] = changed
                options = {
                    k: v
                    for k, v in current.items()
                    if k not in (CONF_CALIBRATION, CONF_NAME)
                }
                if calibration:
                    options[CONF_CALIBRATION] = calibration
                return self.async_create_entry(data=options)
        shown = {
            **_CALIBRATION_DEFAULTS,
            **(user_input or calibration.get(self._lamp) or {}),
        }
        return self.async_show_form(
            step_id="calibrate",
            data_schema=vol.Schema(
                {
                    vol.Required(key, default=shown[key]): selector
                    for key, selector in _CALIBRATION_SELECTORS.items()
                }
            ),
            description_placeholders={"lamp": self._lamp},
            errors=errors,
        )
