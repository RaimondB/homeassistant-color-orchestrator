"""Translate a ColorIntent into light.turn_on data for one lamp.

Pure function over the lamp's state attributes, no HA imports: picks the
best of the lamp's supported colour modes.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .color import ColorIntent

_COLOR_MODES = {"hs", "xy", "rgb", "rgbw", "rgbww"}


def build_turn_on(intent: ColorIntent, attrs: Mapping[str, Any]) -> dict[str, Any]:
    """Return light.turn_on service data (without entity_id) for this lamp.

    - rgbw lamps get explicit channels, with the zone's white level on W
      (the daylight-rgbw behaviour, now as one command instead of four).
    - Colour temperature goes out as Kelvin when the lamp supports colour
      temperature and the value is in its range; otherwise as RGB on a colour
      lamp, so 1000 K deep orange still shows on a lamp whose white range
      stops at 2000 K. A white-only lamp gets the nearest Kelvin.
    - Brightness is sent only to dimmable lamps.
    """
    modes = set(attrs.get("supported_color_modes") or ())
    data: dict[str, Any] = {}
    has_color = bool(modes & _COLOR_MODES)

    if "rgbw" in modes:
        data["rgbw_color"] = intent.as_rgbw()
    elif intent.kelvin is not None and "color_temp" in modes:
        low = attrs.get("min_color_temp_kelvin")
        high = attrs.get("max_color_temp_kelvin")
        in_range = (low is None or intent.kelvin >= low) and (
            high is None or intent.kelvin <= high
        )
        if in_range or not has_color:
            kelvin = intent.kelvin
            if low is not None:
                kelvin = max(kelvin, low)
            if high is not None:
                kelvin = min(kelvin, high)
            data["color_temp_kelvin"] = round(kelvin)
        else:
            data["rgb_color"] = intent.as_rgb()
    elif has_color:
        data["rgb_color"] = intent.as_rgb()

    dimmable = bool(modes - {"onoff"})
    if intent.brightness_pct is not None and dimmable:
        # Whole percents, except where a lamp is dim enough to see the difference.
        pct = intent.brightness_pct
        data["brightness_pct"] = round(pct, 1) if pct < 10 else round(pct)
    if data and intent.transition is not None:
        data["transition"] = intent.transition
    return data
