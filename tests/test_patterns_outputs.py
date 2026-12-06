"""Software patterns and the per-lamp translation."""

from __future__ import annotations

import random

from custom_components.color_orchestrator.color import ColorIntent, kelvin_to_rgb
from custom_components.color_orchestrator.outputs import build_turn_on
from custom_components.color_orchestrator.patterns import (
    CHRISTMAS_PALETTE,
    Christmas,
    Disco,
    Rainbow,
)

RGBW = {"supported_color_modes": ["rgbw"]}
HUE = {
    "supported_color_modes": ["color_temp", "hs"],
    "min_color_temp_kelvin": 2000,
    "max_color_temp_kelvin": 6500,
}
WHITE_ONLY = {
    "supported_color_modes": ["color_temp"],
    "min_color_temp_kelvin": 2200,
    "max_color_temp_kelvin": 4000,
}


def test_disco_random_colour_and_white_scaled_by_level() -> None:
    disco = Disco(rng=random.Random(1))
    steps = [disco.next(white_level=40) for _ in range(50)]
    assert all(s.wait == 1.0 for s in steps)
    assert len({s.intent.rgb for s in steps}) > 20
    assert all(0 <= s.intent.white_pct <= 40 for s in steps)
    # saturated colours: one channel full, one off (HSL s=100, l=50)
    assert all(max(s.intent.rgb) == 255 and min(s.intent.rgb) == 0 for s in steps)


def test_rainbow_walks_hue_in_a_minute() -> None:
    rainbow = Rainbow()
    steps = [rainbow.next(white_level=50) for _ in range(60)]
    assert steps[-1].intent.rgb == (255, 0, 0)  # back at hue 0 after 360 deg
    assert steps[0].intent.rgb != steps[1].intent.rgb
    assert all(s.intent.white_pct == 0 for s in steps)


def test_christmas_cycles_palette_with_white_only_on_warm_white() -> None:
    christmas = Christmas()
    steps = [christmas.next(white_level=45) for _ in range(len(CHRISTMAS_PALETTE) * 2)]
    assert steps[0].intent.rgb == (255, 0, 0)
    assert steps[1].intent.rgb == (0, 170, 0)
    assert steps[2].intent.kelvin == 2700 and steps[2].intent.white_pct == 45
    assert steps[0].intent.white_pct == 0
    assert steps[4].intent == steps[0].intent


def test_rgbw_lamp_gets_channels_and_white_level() -> None:
    data = build_turn_on(ColorIntent(kelvin=2700, white_pct=45), RGBW)
    assert data == {"rgbw_color": (*kelvin_to_rgb(2700), 115)}


def test_colour_lamp_gets_kelvin_in_range_rgb_outside() -> None:
    assert build_turn_on(ColorIntent(kelvin=4000), HUE) == {"color_temp_kelvin": 4000}
    # 1000 K is below the lamp's white range: show it as colour instead
    assert build_turn_on(ColorIntent(kelvin=1000), HUE) == {
        "rgb_color": kelvin_to_rgb(1000)
    }
    assert build_turn_on(ColorIntent(rgb=(255, 0, 0)), HUE) == {
        "rgb_color": (255, 0, 0)
    }


def test_white_only_lamp_gets_clamped_kelvin_and_no_colour() -> None:
    assert build_turn_on(ColorIntent(kelvin=1000), WHITE_ONLY) == {
        "color_temp_kelvin": 2200
    }
    assert build_turn_on(ColorIntent(rgb=(255, 0, 0)), WHITE_ONLY) == {}


def test_brightness_and_transition() -> None:
    intent = ColorIntent(kelvin=4000, brightness_pct=55.4, transition=1.5)
    assert build_turn_on(intent, HUE) == {
        "color_temp_kelvin": 4000,
        "brightness_pct": 55,
        "transition": 1.5,
    }
    dimmer = {"supported_color_modes": ["brightness"]}
    assert build_turn_on(intent, dimmer) == {"brightness_pct": 55, "transition": 1.5}
    assert build_turn_on(intent, {"supported_color_modes": ["onoff"]}) == {}
