"""Software colour patterns: pure generators of ColorIntents, no HA imports.

A pattern yields one step at a time: the colour to show and how long to wait
before the next step (before the zone's speed setting is applied).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .color import ColorIntent, hsl_to_rgb


@dataclass(frozen=True)
class PatternStep:
    intent: ColorIntent
    wait: float


class Pattern:
    """Base class: `next(white_level)` returns the next step."""

    def next(self, white_level: float) -> PatternStep:  # pragma: no cover
        raise NotImplementedError


@dataclass
class Disco(Pattern):
    """A random saturated colour every second, with a random white flash.

    Ported from animate-rgbw's disco; the white flash now scales with the
    zone's white level (the Node-RED node ignored it and used up to 80%).
    """

    rng: random.Random = field(default_factory=random.Random)

    def next(self, white_level: float) -> PatternStep:
        hue = self.rng.randrange(360)
        x = self.rng.random()
        white = (1.0 - (1.0 - x) * (1.0 - x)) * white_level
        intent = ColorIntent(rgb=hsl_to_rgb(hue, 100, 50), white_pct=white)
        return PatternStep(intent, wait=1.0)


@dataclass
class Rainbow(Pattern):
    """Walk the hue circle: one full cycle a minute at speed 1.

    animate-rgbw stepped one degree every 100 ms, which floods Z-Wave and
    Zigbee; this steps 6 degrees a second with a matching transition.
    """

    hue: int = 0
    step: int = 6

    def next(self, white_level: float) -> PatternStep:
        self.hue = (self.hue + self.step) % 360
        intent = ColorIntent(rgb=hsl_to_rgb(self.hue, 100, 50), transition=1.0)
        return PatternStep(intent, wait=1.0)


CHRISTMAS_PALETTE: tuple[ColorIntent, ...] = (
    ColorIntent(rgb=(255, 0, 0)),  # red
    ColorIntent(rgb=(0, 170, 0)),  # green
    ColorIntent(kelvin=2700),  # warm white, white channel added per zone
    ColorIntent(rgb=(255, 150, 0)),  # gold
)


@dataclass
class Christmas(Pattern):
    """Cycle red, green, warm white and gold with soft fades."""

    index: int = -1

    def next(self, white_level: float) -> PatternStep:
        self.index = (self.index + 1) % len(CHRISTMAS_PALETTE)
        base = CHRISTMAS_PALETTE[self.index]
        white = white_level if base.kelvin is not None else 0.0
        intent = ColorIntent(
            kelvin=base.kelvin, rgb=base.rgb, white_pct=white, transition=1.5
        )
        return PatternStep(intent, wait=4.0)
