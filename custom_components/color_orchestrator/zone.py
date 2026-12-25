"""A zone: one source mode driving a set of lamps.

Rules:
- Never turns a lamp on or off; it only sets colour on lamps that are on.
- A lamp that turns on gets the zone's colour (or native program) at once.
- Auto/Manual: a colour or brightness change a person makes (dashboard,
  app, voice) switches the zone to Manual; switching a lamp off and on again
  returns it to Auto. A lamp that only lost its connection (or came back
  after a restart) doesn't. The Auto switch can also be flipped by hand.
- Night dims the lamps, so the zone remembers each lamp's brightness and
  gives it back with the first colour of another mode.
- Daylight updates are rate limited and dead-banded per lamp.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from typing import Any

from astral import Observer
from astral.sun import elevation as sun_elevation
from astral.sun import noon as sun_noon
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import (
    CALLBACK_TYPE,
    Context,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .color import (
    ColorIntent,
    daily_kelvin,
    lux_brightness,
    scale_brightness,
    sun_kelvin,
)
from .const import (
    BRIGHTNESS_DEADBAND,
    CONF_CALIBRATION,
    CONF_CURVE,
    CONF_KELVIN_OFFSET,
    CONF_LIGHTS,
    CONF_LUX_SENSOR,
    CONF_MAX_BRIGHTNESS,
    CONF_MAX_KELVIN,
    CONF_MIN_BRIGHTNESS,
    CONF_MIN_KELVIN,
    CURVE_DAILY,
    CURVE_SUN_HEIGHT,
    DAYLIGHT_MIN_SEND_S,
    DAYLIGHT_TICK_S,
    DEFAULT_MAX_KELVIN,
    DEFAULT_MIN_KELVIN,
    KELVIN_DEADBAND,
    LOWEST_BRIGHTNESS,
    LUX_SMOOTHING,
    MODE_CHRISTMAS,
    MODE_DAYLIGHT,
    MODE_DISCO,
    MODE_NIGHT,
    MODE_RAINBOW,
    NATIVE_ONLY_MODES,
    PATTERN_MIN_INTERVAL_S,
    SETTING_LUX_BRIGHT,
    SETTING_LUX_DARK,
    SETTING_MAX_BRIGHTNESS,
    SETTING_MIN_BRIGHTNESS,
    SETTING_NIGHT_BRIGHTNESS,
    SETTING_SPEED,
    SETTING_WHITE_LEVEL,
    SETTINGS,
    SOFTWARE_MODES,
)
from .native import async_start_program, native_programs
from .outputs import build_turn_on
from .patterns import Christmas, Disco, Pattern, Rainbow

_LOGGER = logging.getLogger(__name__)

# Attributes whose change by a person means "manual control".
_MANUAL_ATTRS = (
    "rgbw_color",
    "rgbww_color",
    "rgb_color",
    "hs_color",
    "xy_color",
    "color_temp_kelvin",
    "brightness",
    "effect",
)

_PATTERNS: dict[str, Callable[[], Pattern]] = {
    MODE_CHRISTMAS: Christmas,
    MODE_DISCO: Disco,
    MODE_RAINBOW: Rainbow,
}


def _monotonic() -> float:
    """Indirected so tests can control time."""
    return time.monotonic()


class Zone:
    """Runtime state and engine of one Color Orchestrator zone."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        config = {**entry.data, **entry.options}
        self.name: str = entry.title
        self.lights: list[str] = list(config[CONF_LIGHTS])
        self.lux_sensor: str | None = config.get(CONF_LUX_SENSOR) or None
        self.min_kelvin = float(config.get(CONF_MIN_KELVIN, DEFAULT_MIN_KELVIN))
        self.max_kelvin = float(config.get(CONF_MAX_KELVIN, DEFAULT_MAX_KELVIN))
        self.curve: str = config.get(CONF_CURVE, CURVE_SUN_HEIGHT)
        # Per-lamp Kelvin offset: a colour lamp without a white channel shows
        # warm white redder than an RGBW lamp, whose white LEDs soften it.
        self.kelvin_offsets: dict[str, float] = {
            light: float(values.get(CONF_KELVIN_OFFSET, 0))
            for light, values in (config.get(CONF_CALIBRATION) or {}).items()
            if values.get(CONF_KELVIN_OFFSET)
        }
        # Per-lamp brightness range (%): lamps dim differently, so the same
        # percentage can be fine on one and nearly dark on another.
        self.brightness_ranges: dict[str, tuple[float, float]] = {
            light: (
                float(values.get(CONF_MIN_BRIGHTNESS, 0)),
                float(values.get(CONF_MAX_BRIGHTNESS, 100)),
            )
            for light, values in (config.get(CONF_CALIBRATION) or {}).items()
            if CONF_MIN_BRIGHTNESS in values or CONF_MAX_BRIGHTNESS in values
        }

        self.mode: str = MODE_DAYLIGHT
        self.auto: bool = True
        self.settings: dict[str, float] = {k: v[0] for k, v in SETTINGS.items()}
        self.daylight: ColorIntent | None = None
        self.smoothed_lux: float | None = None
        # Brightness (1-255) lamps had before Night dimmed them.
        self.day_brightness: dict[str, int] = {}

        self.natives: dict[str, dict[str, int]] = {
            light: native_programs(hass, light) for light in self.lights
        }
        self._started = False
        self._last_sent: dict[str, tuple[float, ColorIntent]] = {}
        # Last on/off state per lamp, ignoring unavailable and unknown.
        self._last_known: dict[str, str] = {}
        self._contexts: deque[str] = deque(maxlen=64)
        self._pattern_task: asyncio.Task[None] | None = None
        self._listeners: list[CALLBACK_TYPE] = []
        self._unsubs: list[CALLBACK_TYPE] = []

    # --- entity plumbing -------------------------------------------------

    @property
    def available_modes(self) -> list[str]:
        native = {mode for programs in self.natives.values() for mode in programs}
        return [*SOFTWARE_MODES, *(m for m in NATIVE_ONLY_MODES if m in native)]

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    # --- lifecycle -------------------------------------------------------

    async def async_start(self, _hass: HomeAssistant | None = None) -> None:
        """Start once Home Assistant runs, so the lamps' states exist."""
        self._started = True
        for light in self.lights:
            if (state := self.hass.states.get(light)) is not None:
                self._remember_state(light, state)
        self._unsubs.append(
            async_track_state_change_event(
                self.hass, self.lights, self._async_light_changed
            )
        )
        self._unsubs.append(
            async_track_time_interval(
                self.hass, self._async_tick, timedelta(seconds=DAYLIGHT_TICK_S)
            )
        )
        self._update_lux()
        self.daylight = self._daylight_intent()
        self._notify()
        await self._async_run_mode()

    @callback
    def async_stop(self) -> None:
        self._started = False
        self._cancel_pattern()
        while self._unsubs:
            self._unsubs.pop()()

    # --- controls (select / switch / number) ----------------------------

    async def async_set_mode(self, mode: str) -> None:
        self.mode = mode
        self._notify()
        await self._async_run_mode()

    async def async_set_auto(self, auto: bool) -> None:
        self.auto = auto
        self._notify()
        if auto:
            await self._async_run_mode()
        else:
            self._cancel_pattern()

    async def async_set_setting(self, key: str, value: float) -> None:
        self.settings[key] = value
        if key == SETTING_SPEED:
            self._notify()
            return  # the pattern loop reads it on its next step
        self.daylight = self._daylight_intent()
        self._notify()
        if self._started and self.auto:
            await self._async_send_steady(force=True)

    # --- daylight --------------------------------------------------------

    @callback
    def _update_lux(self) -> None:
        if self.lux_sensor is None:
            return
        state = self.hass.states.get(self.lux_sensor)
        try:
            lux = float(state.state) if state else None
        except ValueError:
            lux = None
        if lux is None:
            return
        if self.smoothed_lux is None:
            self.smoothed_lux = lux
        else:
            self.smoothed_lux += LUX_SMOOTHING * (lux - self.smoothed_lux)

    def _daylight_intent(self) -> ColorIntent:
        observer = Observer(
            latitude=self.hass.config.latitude, longitude=self.hass.config.longitude
        )
        elevation = sun_elevation(observer, dt_util.utcnow(), with_refraction=False)
        if self.curve == CURVE_DAILY:
            highest = sun_elevation(
                observer,
                sun_noon(observer, dt_util.now().date()),
                with_refraction=False,
            )
            kelvin = daily_kelvin(elevation, highest, self.min_kelvin, self.max_kelvin)
        else:
            kelvin = sun_kelvin(elevation, self.min_kelvin, self.max_kelvin)
        brightness = None
        if self.lux_sensor is not None and self.smoothed_lux is not None:
            brightness = lux_brightness(
                self.smoothed_lux,
                self.settings[SETTING_LUX_DARK],
                self.settings[SETTING_LUX_BRIGHT],
                self.settings[SETTING_MIN_BRIGHTNESS],
                self.settings[SETTING_MAX_BRIGHTNESS],
            )
        return ColorIntent(
            kelvin=kelvin,
            white_pct=self.settings[SETTING_WHITE_LEVEL],
            brightness_pct=brightness,
        )

    async def _async_tick(self, _now: Any = None) -> None:
        self._update_lux()
        self.daylight = self._daylight_intent()
        self._notify()
        if self.auto and self.mode == MODE_DAYLIGHT:
            await self._async_send_steady(force=False)

    # --- steady modes: daylight and night ---------------------------------

    def _steady_intent(self) -> ColorIntent | None:
        """What Daylight or Night asks for now; None in other modes."""
        if self.mode == MODE_DAYLIGHT:
            return self.daylight or self._daylight_intent()
        if self.mode == MODE_NIGHT:
            return ColorIntent(
                kelvin=self.min_kelvin,
                white_pct=self.settings[SETTING_WHITE_LEVEL],
                brightness_pct=self.settings[SETTING_NIGHT_BRIGHTNESS],
            )
        return None

    async def _async_send_steady(self, *, force: bool) -> None:
        intent = self._steady_intent()
        if intent is None:
            return
        for light in self.lights:
            await self._async_send(light, intent, force=force)

    # --- modes -----------------------------------------------------------

    def _native_lights(self) -> list[str]:
        return [light for light in self.lights if self.mode in self.natives[light]]

    async def _async_run_mode(self) -> None:
        self._cancel_pattern()
        if not self._started or not self.auto:
            return
        if self.mode in (MODE_DAYLIGHT, MODE_NIGHT):
            await self._async_send_steady(force=True)
            return
        native = self._native_lights()
        for light in native:
            await self._async_start_native(light)
        software = [light for light in self.lights if light not in native]
        factory = _PATTERNS.get(self.mode)
        if factory is not None and software:
            self._pattern_task = self.entry.async_create_background_task(
                self.hass,
                self._async_pattern_loop(factory(), software),
                f"color_orchestrator {self.name} {self.mode}",
            )

    async def _async_pattern_loop(self, pattern: Pattern, lights: list[str]) -> None:
        while True:
            step = pattern.next(self.settings[SETTING_WHITE_LEVEL])
            for light in lights:
                await self._async_send(light, step.intent, force=True)
            speed = self.settings[SETTING_SPEED] or 1.0
            await asyncio.sleep(max(step.wait / speed, PATTERN_MIN_INTERVAL_S))

    @callback
    def _cancel_pattern(self) -> None:
        if self._pattern_task is not None:
            self._pattern_task.cancel()
            self._pattern_task = None

    async def _async_start_native(self, light: str) -> None:
        state = self.hass.states.get(light)
        if state is None or state.state != STATE_ON:
            return
        value = self.natives[light][self.mode]
        await async_start_program(self.hass, light, value, self._new_context())
        self._last_sent.pop(light, None)

    # --- sending ---------------------------------------------------------

    def _new_context(self) -> Context:
        context = Context()
        self._contexts.append(context.id)
        return context

    async def _async_send(
        self, light: str, intent: ColorIntent, *, force: bool
    ) -> None:
        state = self.hass.states.get(light)
        if state is None or state.state != STATE_ON:
            return  # never switch lamps on
        now = _monotonic()
        previous = self._last_sent.get(light)
        if not force and previous is not None:
            sent_at, sent = previous
            if now - sent_at < DAYLIGHT_MIN_SEND_S or not _differs(sent, intent):
                return
        lamp_intent = intent
        if intent.kelvin is not None and (offset := self.kelvin_offsets.get(light)):
            lamp_intent = replace(intent, kelvin=intent.kelvin + offset)
        if intent.brightness_pct is not None and light in self.brightness_ranges:
            pct = scale_brightness(
                intent.brightness_pct, *self.brightness_ranges[light]
            )
            lamp_intent = replace(
                lamp_intent, brightness_pct=max(pct, LOWEST_BRIGHTNESS)
            )
        data = build_turn_on(lamp_intent, state.attributes)
        if not data:
            return
        if self.mode == MODE_NIGHT:
            if (brightness := state.attributes.get("brightness")) is not None:
                self.day_brightness.setdefault(light, brightness)
        elif (brightness := self.day_brightness.pop(light, None)) is not None:
            if "brightness_pct" not in data:
                data["brightness"] = brightness
        await self.hass.services.async_call(
            "light",
            "turn_on",
            {"entity_id": light, **data},
            blocking=False,
            context=self._new_context(),
        )
        self._last_sent[light] = (now, intent)

    # --- lamp events -----------------------------------------------------

    @callback
    def _remember_state(self, light: str, state: State) -> None:
        if state.state in (STATE_ON, STATE_OFF):
            self._last_known[light] = state.state

    @callback
    def _async_light_changed(self, event: Event[EventStateChangedData]) -> None:
        light = event.data["entity_id"]
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None:
            return
        was_on = old is not None and old.state == STATE_ON
        is_on = new.state == STATE_ON
        was_off = self._last_known.get(light) == STATE_OFF
        self._remember_state(light, new)
        if is_on and not was_on:
            if not self.auto:
                if not was_off:
                    return  # only reconnected: the manual choice stands
                self.auto = True  # off and on again: back to Auto
                self._notify()
                self.hass.async_create_task(self._async_run_mode())
                return
            self._last_sent.pop(light, None)
            self.hass.async_create_task(self._async_apply_one(light))
            return
        if not (was_on and is_on and self._is_manual(old, new)):
            return
        if self.mode != MODE_NIGHT:
            self.day_brightness.pop(light, None)  # a newer choice
        if self.auto:
            _LOGGER.debug(
                "%s: manual change on %s, switching to Manual", self.name, light
            )
            self.auto = False
            self._cancel_pattern()
            self._notify()

    def _is_manual(self, old: State | None, new: State) -> bool:
        context = new.context
        if context.id in self._contexts or context.user_id is None:
            return False
        if old is None:
            return False
        return any(
            old.attributes.get(attr) != new.attributes.get(attr)
            for attr in _MANUAL_ATTRS
        )

    async def _async_apply_one(self, light: str) -> None:
        if not self.auto or not self._started:
            return
        if (intent := self._steady_intent()) is not None:
            await self._async_send(light, intent, force=True)
        elif self.mode in self.natives[light]:
            await self._async_start_native(light)
        # software patterns reach the lamp on their next step


def _differs(sent: ColorIntent, new: ColorIntent) -> bool:
    if (sent.kelvin is None) != (new.kelvin is None) or sent.rgb != new.rgb:
        return True
    if sent.kelvin is not None and new.kelvin is not None:
        if abs(sent.kelvin - new.kelvin) >= KELVIN_DEADBAND:
            return True
    if abs(sent.white_pct - new.white_pct) >= 0.5:
        return True
    if (sent.brightness_pct is None) != (new.brightness_pct is None):
        return True
    return (
        sent.brightness_pct is not None
        and new.brightness_pct is not None
        and abs(sent.brightness_pct - new.brightness_pct) >= BRIGHTNESS_DEADBAND
    )
