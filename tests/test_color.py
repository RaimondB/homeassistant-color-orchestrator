"""Colour maths, checked against the Node-RED node's JavaScript output."""

from __future__ import annotations

import datetime as dt

import pytest
from astral import Observer
from astral.sun import elevation

from custom_components.color_orchestrator.color import (
    ColorIntent,
    daily_kelvin,
    hsl_to_rgb,
    kelvin_to_rgb,
    lux_brightness,
    scale_brightness,
    sun_kelvin,
)

# npm color-temperature 0.2.7 colorTemperature2rgb, as daylight-rgbw used it.
JS_KELVIN_RGB = {
    1000: (255, 58, 0),
    1500: (255, 107, 0),
    1900: (255, 133, 0),
    2000: (255, 139, 0),
    2700: (255, 170, 87),
    3500: (255, 195, 138),
    4000: (255, 208, 164),
    5000: (255, 228, 205),
    5500: (255, 236, 223),
    6000: (255, 243, 239),
    6500: (255, 250, 254),
    6600: (255, 249, 255),
    7000: (245, 243, 255),
    10000: (204, 220, 255),
}

# daylight-rgbw (SunCalc, lat 52.09 lon 5.12, 1000-6000 K): Kelvin per moment.
JS_SUN_KELVIN = [
    ("2026-06-21T03:30:00Z", 1025.33),
    ("2026-06-21T06:00:00Z", 2170.13),
    ("2026-06-21T11:40:00Z", 4408.21),
    ("2026-06-21T16:00:00Z", 2874.84),
    ("2026-06-21T20:30:00Z", 1000),
    ("2026-12-06T08:00:00Z", 1137.38),
    ("2026-12-06T11:40:00Z", 1856.31),
    ("2026-12-06T15:00:00Z", 1144.39),
    ("2026-12-06T23:00:00Z", 1000),
    ("2026-03-20T09:00:00Z", 2499.23),
]


@pytest.mark.parametrize(("kelvin", "expected"), sorted(JS_KELVIN_RGB.items()))
def test_kelvin_to_rgb_matches_node_red(kelvin: int, expected) -> None:
    assert kelvin_to_rgb(kelvin) == expected


@pytest.mark.parametrize(("iso", "expected"), JS_SUN_KELVIN)
def test_sun_kelvin_matches_node_red(iso: str, expected: float) -> None:
    """astral (HA's sun maths) vs SunCalc: well inside the 100 K dead band."""
    moment = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    elev = elevation(Observer(52.09, 5.12), moment, with_refraction=False)
    assert sun_kelvin(elev, 1000, 6000) == pytest.approx(expected, abs=15)


def test_sun_kelvin_bounds() -> None:
    assert sun_kelvin(-10, 1000, 6000) == 1000
    assert sun_kelvin(0, 1000, 6000) == 1000
    assert sun_kelvin(90, 1000, 6000) == 6000
    assert sun_kelvin(45, 2000, 4000) == 3000


@pytest.mark.parametrize("noon", [14.5, 38, 61.4])
def test_daily_kelvin_is_coolest_at_noon_in_every_season(noon: float) -> None:
    assert daily_kelvin(noon, noon, 1000, 6000) == 6000
    assert daily_kelvin(noon / 2, noon, 1000, 6000) == 3500
    assert daily_kelvin(0, noon, 1000, 6000) == 1000
    assert daily_kelvin(-20, noon, 1000, 6000) == 1000
    assert daily_kelvin(noon + 0.1, noon, 1000, 6000) == 6000  # never above


def test_daily_kelvin_polar_night_stays_warm() -> None:
    assert daily_kelvin(-3, -3, 1000, 6000) == 1000
    assert daily_kelvin(0, 0, 1000, 6000) == 1000


@pytest.mark.parametrize(
    ("hsl", "expected"),
    [
        ((0, 100, 50), (255, 0, 0)),
        ((120, 100, 50), (0, 255, 0)),
        ((240, 100, 50), (0, 0, 255)),
        ((60, 100, 50), (255, 255, 0)),
        ((30, 100, 50), (255, 128, 0)),
        ((0, 0, 50), (128, 128, 128)),
    ],
)
def test_hsl_to_rgb(hsl, expected) -> None:
    assert hsl_to_rgb(*hsl) == expected


@pytest.mark.parametrize(
    ("lux", "expected"),
    [(0, 100), (10, 100), (155, 55), (300, 10), (5000, 10)],
)
def test_lux_brightness_supplements_daylight(lux: float, expected: float) -> None:
    """Dark room: full brightness; bright room: the minimum; linear between."""
    assert lux_brightness(lux, 10, 300, 10, 100) == pytest.approx(expected)


def test_lux_brightness_degenerate_range() -> None:
    assert lux_brightness(5, 10, 10, 10, 100) == 100
    assert lux_brightness(50, 10, 10, 10, 100) == 10


@pytest.mark.parametrize(
    ("pct", "low", "high", "expected"),
    [(5, 20, 100, 24), (100, 20, 100, 100), (50, 0, 60, 30), (5, 0, 100, 5)],
)
def test_scale_brightness(pct, low, high, expected) -> None:
    assert scale_brightness(pct, low, high) == pytest.approx(expected)


def test_intent_rgbw_white_level() -> None:
    """White channel = white level %, like daylight-rgbw's fourth output."""
    intent = ColorIntent(kelvin=2700, white_pct=45)
    assert intent.as_rgbw() == (*kelvin_to_rgb(2700), 115)
    assert ColorIntent(rgb=(1, 2, 3)).as_rgbw() == (1, 2, 3, 0)
