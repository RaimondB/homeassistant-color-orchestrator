"""Constants for Color Orchestrator."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "color_orchestrator"

CONF_NAME: Final = "name"
CONF_LIGHTS: Final = "lights"
CONF_LUX_SENSOR: Final = "lux_sensor"
CONF_MIN_KELVIN: Final = "min_kelvin"
CONF_MAX_KELVIN: Final = "max_kelvin"
# How the sun sets the colour temperature between min and max.
CONF_CURVE: Final = "curve"
CURVE_DAILY: Final = "daily"  # reaches the maximum at noon every day
CURVE_SUN_HEIGHT: Final = "sun_height"  # maximum only with the sun overhead
CURVES: Final = (CURVE_DAILY, CURVE_SUN_HEIGHT)
# Per-lamp calibration: {entity_id: {"kelvin_offset": K, "min_brightness": %,
# "max_brightness": %}}, holding only the values that differ from the defaults.
CONF_CALIBRATION: Final = "calibration"
CONF_LAMP: Final = "lamp"
CONF_KELVIN_OFFSET: Final = "kelvin_offset"
CONF_MIN_BRIGHTNESS: Final = "min_brightness"
CONF_MAX_BRIGHTNESS: Final = "max_brightness"

# Defaults match the daylight-rgbw Node-RED node this replaces.
DEFAULT_MIN_KELVIN: Final = 1000
DEFAULT_MAX_KELVIN: Final = 6000

# Zone modes. The software ones work on every colour lamp; the native ones
# are offered only when a zone lamp runs them on-device.
MODE_DAYLIGHT: Final = "daylight"
MODE_NIGHT: Final = "night"
MODE_CHRISTMAS: Final = "christmas"
MODE_DISCO: Final = "disco"
MODE_RAINBOW: Final = "rainbow"
MODE_FIREPLACE: Final = "fireplace"
MODE_STORM: Final = "storm"
MODE_AURORA: Final = "aurora"
MODE_POLICE: Final = "police"

SOFTWARE_MODES: Final = (
    MODE_DAYLIGHT,
    MODE_NIGHT,
    MODE_CHRISTMAS,
    MODE_DISCO,
    MODE_RAINBOW,
)
NATIVE_ONLY_MODES: Final = (MODE_FIREPLACE, MODE_STORM, MODE_AURORA, MODE_POLICE)

# The dimmest step a lamp has, in % (1 on Home Assistant's 1-255 scale).
# Less would round to 0, which switches the lamp off.
LOWEST_BRIGHTNESS: Final = 0.5

# Zone settings exposed as number entities: (default, min, max, step).
SETTING_WHITE_LEVEL: Final = "white_level"
SETTING_MIN_BRIGHTNESS: Final = "min_brightness"
SETTING_MAX_BRIGHTNESS: Final = "max_brightness"
SETTING_LUX_DARK: Final = "lux_dark"
SETTING_LUX_BRIGHT: Final = "lux_bright"
SETTING_SPEED: Final = "speed"
SETTING_NIGHT_BRIGHTNESS: Final = "night_brightness"

SETTINGS: Final[dict[str, tuple[float, float, float, float]]] = {
    SETTING_WHITE_LEVEL: (45, 0, 100, 1),
    SETTING_MIN_BRIGHTNESS: (10, 1, 100, 1),
    SETTING_MAX_BRIGHTNESS: (100, 1, 100, 1),
    SETTING_LUX_DARK: (10, 0, 2000, 1),
    SETTING_LUX_BRIGHT: (300, 1, 5000, 1),
    SETTING_SPEED: (1.0, 0.25, 4.0, 0.25),
    SETTING_NIGHT_BRIGHTNESS: (5, LOWEST_BRIGHTNESS, 100, 0.5),
}

# Daylight: recompute every tick, but only send when the colour or
# brightness moved noticeably, at most once per DAYLIGHT_MIN_SEND_S per
# lamp (Z-Wave lamps choke on chatty updates; the Node-RED flow sent
# ~480 commands a day).
DAYLIGHT_TICK_S: Final = 60
DAYLIGHT_MIN_SEND_S: Final = 300
KELVIN_DEADBAND: Final = 100
BRIGHTNESS_DEADBAND: Final = 3
# Exponential smoothing of the lux reading per tick: dampens the lamp's
# own light feeding back into the sensor.
LUX_SMOOTHING: Final = 0.3

# Patterns never step faster than this, whatever the speed setting.
PATTERN_MIN_INTERVAL_S: Final = 1.0
