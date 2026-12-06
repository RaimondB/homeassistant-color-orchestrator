"""On-device programs a zone can delegate to instead of software patterns.

Fibaro FGRGBWM-441 (Z-Wave RGBW controller): writing configuration
parameter 72 starts one of its built-in animation programs, which then runs
on the device with no Z-Wave traffic per step. Values as used by the
"Set LED Animation Mode" automation this replaces. A later colour command
stops the program.
"""

from __future__ import annotations

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import MODE_AURORA, MODE_FIREPLACE, MODE_POLICE, MODE_RAINBOW, MODE_STORM

FIBARO_RGBW_MODELS = ("FGRGBWM-441",)
FIBARO_PROGRAM_PARAMETER = 72
FIBARO_PROGRAMS: dict[str, int] = {
    MODE_FIREPLACE: 6,
    MODE_STORM: 7,
    MODE_RAINBOW: 8,
    MODE_AURORA: 9,
    MODE_POLICE: 10,
}


def native_programs(hass: HomeAssistant, entity_id: str) -> dict[str, int]:
    """Programs the lamp behind `entity_id` runs natively ({} if none)."""
    entry = er.async_get(hass).async_get(entity_id)
    if entry is None or entry.device_id is None or entry.platform != "zwave_js":
        return {}
    device = dr.async_get(hass).async_get(entry.device_id)
    if device is None or device.model not in FIBARO_RGBW_MODELS:
        return {}
    # Registry capabilities exist before zwave_js has loaded at startup.
    modes = (entry.capabilities or {}).get("supported_color_modes") or ()
    if not modes and (state := hass.states.get(entity_id)) is not None:
        modes = state.attributes.get("supported_color_modes") or ()
    # The controller exposes per-channel lights too; only the RGBW light
    # stands for the whole strip.
    if "rgbw" not in modes:
        return {}
    return dict(FIBARO_PROGRAMS)


async def async_start_program(
    hass: HomeAssistant, entity_id: str, value: int, context: Context
) -> None:
    """Start a Fibaro program by writing its configuration parameter."""
    await hass.services.async_call(
        "zwave_js",
        "set_config_parameter",
        {
            "entity_id": entity_id,
            "parameter": FIBARO_PROGRAM_PARAMETER,
            "value": value,
        },
        blocking=False,
        context=context,
    )
