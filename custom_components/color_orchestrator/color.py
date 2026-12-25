"""Colour maths: pure functions, no Home Assistant imports.

kelvin_to_rgb and hsl_to_rgb are ports of what the daylight-rgbw / animate-rgbw
Node-RED nodes used (npm color-temperature 0.2.7 colorTemperature2rgb, and
color-convert's hsl.rgb), so a migrated zone produces the same colours.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

RGB = tuple[int, int, int]


def _clamp(value: float, low: float = 0.0, high: float = 255.0) -> float:
    return max(low, min(high, value))


def kelvin_to_rgb(kelvin: float) -> RGB:
    """Colour of a black body at `kelvin`, as 0-255 RGB (Neil Bartlett's fit)."""
    temperature = kelvin / 100.0
    if temperature < 66.0:
        red = 255.0
        green = temperature - 2
        green = (
            -155.25485562709179
            - 0.44596950469579133 * green
            + 104.49216199393888 * math.log(green)
        )
    else:
        red = temperature - 55.0
        red = (
            351.97690566805693
            + 0.114206453784165 * red
            - 40.25366309332127 * (math.log(red))
        )
        green = temperature - 50.0
        green = (
            325.4494125711974
            + 0.07943456536662342 * green
            - 28.0852963507957 * math.log(green)
        )
    if temperature >= 66.0:
        blue = 255.0
    elif temperature <= 20.0:
        blue = 0.0
    else:
        blue = temperature - 10
        blue = (
            -254.76935184120902
            + 0.8274096064007395 * blue
            + 115.67994401066147 * math.log(blue)
        )
    # JS Math.round rounds .5 up; Python's round() would round half to even.
    return tuple(math.floor(_clamp(c) + 0.5) for c in (red, green, blue))  # type: ignore[return-value]


def hsl_to_rgb(hue: float, saturation: float, lightness: float) -> RGB:
    """HSL (degrees, %, %) to 0-255 RGB."""
    h, s, l = hue / 360, saturation / 100, lightness / 100  # noqa: E741
    if s == 0:
        mono = math.floor(l * 255 + 0.5)
        return (mono, mono, mono)
    t2 = l * (1 + s) if l < 0.5 else l + s - l * s
    t1 = 2 * l - t2
    rgb = []
    for i in range(3):
        t3 = h + 1 / 3 * -(i - 1)
        if t3 < 0:
            t3 += 1
        if t3 > 1:
            t3 -= 1
        if 6 * t3 < 1:
            val = t1 + (t2 - t1) * 6 * t3
        elif 2 * t3 < 1:
            val = t2
        elif 3 * t3 < 2:
            val = t1 + (t2 - t1) * (2 / 3 - t3) * 6
        else:
            val = t1
        rgb.append(math.floor(val * 255 + 0.5))
    return (rgb[0], rgb[1], rgb[2])


def sun_kelvin(elevation_deg: float, min_kelvin: float, max_kelvin: float) -> float:
    """Map sun elevation to colour temperature, linearly, like the Node-RED node.

    Horizon (and below) gives min_kelvin, the zenith (90 deg) max_kelvin.
    """
    fraction = max(elevation_deg / 90.0, 0.0)
    return min_kelvin + fraction * (max_kelvin - min_kelvin)


def daily_kelvin(
    elevation_deg: float,
    noon_elevation_deg: float,
    min_kelvin: float,
    max_kelvin: float,
) -> float:
    """Map sun elevation to colour temperature relative to today's noon.

    Horizon (and below) gives min_kelvin, the day's highest sun max_kelvin,
    so a winter noon is as cool as a summer one. A day on which the sun
    doesn't rise stays at min_kelvin.
    """
    if noon_elevation_deg <= 0:
        return min_kelvin
    fraction = _clamp(elevation_deg / noon_elevation_deg, 0.0, 1.0)
    return min_kelvin + fraction * (max_kelvin - min_kelvin)


def lux_brightness(
    lux: float,
    lux_dark: float,
    lux_bright: float,
    min_pct: float,
    max_pct: float,
) -> float:
    """Brightness that supplements daylight: max when dark, min when bright."""
    if lux_bright <= lux_dark:
        return max_pct if lux <= lux_dark else min_pct
    fraction = _clamp((lux - lux_dark) / (lux_bright - lux_dark), 0.0, 1.0)
    return max_pct + fraction * (min_pct - max_pct)


def scale_brightness(pct: float, low: float, high: float) -> float:
    """Spread the zone's 0-100 % over one lamp's own brightness range."""
    return low + _clamp(pct, 0.0, 100.0) * (high - low) / 100.0


@dataclass(frozen=True)
class ColorIntent:
    """What a source wants lamps to show, independent of any lamp.

    Either a colour temperature (kelvin) or an RGB colour, plus the white
    channel level for RGBW lamps, an optional brightness and transition.
    """

    kelvin: float | None = None
    rgb: RGB | None = None
    white_pct: float = 0.0
    brightness_pct: float | None = None
    transition: float | None = None

    def as_rgb(self) -> RGB:
        if self.rgb is not None:
            return self.rgb
        if self.kelvin is not None:
            return kelvin_to_rgb(self.kelvin)
        return (255, 255, 255)

    def as_rgbw(self) -> tuple[int, int, int, int]:
        r, g, b = self.as_rgb()
        white = math.floor(_clamp(self.white_pct, 0, 100) * 255 / 100 + 0.5)
        return (r, g, b, white)
