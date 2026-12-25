# Color Orchestrator

[![Validate](https://github.com/RaimondB/homeassistant-color-orchestrator/actions/workflows/validate.yml/badge.svg)](https://github.com/RaimondB/homeassistant-color-orchestrator/actions/workflows/validate.yml)
[![CI](https://github.com/RaimondB/homeassistant-color-orchestrator/actions/workflows/ci.yml/badge.svg)](https://github.com/RaimondB/homeassistant-color-orchestrator/actions/workflows/ci.yml)

Home Assistant integration that gives a group of lamps their colour: following
**daylight** through the day, dimmed and warm at **night**, as a **pattern**
(Christmas, disco, rainbow), or by starting a lamp's own **built-in programs**. It works with any colour lamp:
RGBW strips, RGB and Hue-style lamps, and white-only lamps with a colour
temperature range.

It is the Home Assistant successor of the
[daylight-rgbw](https://github.com/RaimondB/node-red-contrib-daylight-rgbw)
Node-RED nodes.

## Features

- **Daylight colour**: the sun sets the colour temperature: warm at sunrise
  and sunset (1000 K by default), cool in the middle of the day (6000 K). It
  uses Home Assistant's own location, and you choose the
  [curve](#daylight-curve).
- **Night**: the zone's warmest colour, dimmed as far as your lamps go. When
  Night ends, the lamps get their earlier brightness back.
- **Brightness that supplements daylight** (optional, with a lux sensor): full
  brightness when the room is dark, dimmer as daylight gets stronger, so the
  lamp can serve as a light during the day. The lux reading is smoothed to
  dampen the lamp's own light on the sensor; pick a sensor the lamps don't
  shine on.
- **Patterns**: Christmas (red, green, warm white, gold), disco (random
  colours with a white flash), rainbow.
- **Built-in programs**: lamps that run animations themselves get those as
  modes. The Fibaro RGBW controller (FGRGBWM-441) offers fireplace, storm,
  rainbow, aurora and police. A built-in program runs on the device, so it
  sends nothing over Z-Wave per step. Rainbow uses the built-in program where
  a lamp has one and the software pattern on the others.
- **Any colour lamp**:
  - RGBW lamps get explicit channels, with an adjustable **white level** on W.
  - Lamps with a colour temperature range get Kelvin when the value is in
    their range, and the equivalent colour when it isn't (1000 K deep orange
    on a lamp whose white stops at 2000 K).
  - White-only lamps get the nearest Kelvin.
- **Polite to your network**: daylight only sends when the colour or
  brightness changes noticeably (100 K or 3 %), at most every 5 minutes per
  lamp. Patterns step at most once a second.
- **Never switches lamps on or off**: it sets colour on lamps that are on, and
  a lamp that turns on gets its colour immediately.

## Entities per zone

A zone is a group of lamps with one mode. For a zone named *Ledstrip*:

| Entity | What it does |
|---|---|
| `select.ledstrip_mode` | Daylight, Night, Christmas, Disco, Rainbow, plus built-in programs the lamps support |
| `switch.ledstrip_automatic` | **On = Auto**: the zone sets the colour. **Off = Manual**: it leaves the lamps alone |
| `number.ledstrip_white_level` | White channel level for RGBW lamps (default 45 %) |
| `number.ledstrip_pattern_speed` | Pattern speed, 0.25x to 4x |
| `number.ledstrip_night_brightness` | Brightness in Night mode, from 0.5 % (default 5 %) |
| `number.ledstrip_minimum_brightness`, `number.ledstrip_maximum_brightness` | Brightness range (with a lux sensor) |
| `number.ledstrip_lux_for_maximum_brightness`, `number.ledstrip_lux_for_minimum_brightness` | Lux at which brightness is at its maximum or minimum (with a lux sensor) |
| `sensor.ledstrip_daylight_colour_temperature` | The colour temperature daylight asks for now |
| `sensor.ledstrip_daylight_brightness` | The brightness the room's lux asks for now (with a lux sensor) |

**Auto and Manual**: when someone changes a lamp's colour or brightness by
hand (dashboard, app, voice), the zone switches to Manual and stops
overriding it. Switching the lamp off and on again returns the zone to Auto.
A lamp that loses its connection, or a Home Assistant restart, doesn't.
You can also flip `switch.<zone>_automatic` on a dashboard.

### Daylight curve

Pick the curve under **Configure → Zone**:

| Curve | Middle of the day in the Netherlands (1000-6000 K) |
|---|---|
| **Every day the same** (default for new zones) | 6000 K in every season |
| **Real sun height** (zones made before version 1.2) | about 1800 K in December, 4400 K in June |

Both are at their warmest from sunset to sunrise.

### Night mode

Night doesn't start by itself: select it on a dashboard or in an automation,
and select Daylight to end it. For example:

```yaml
triggers:
  - trigger: time
    at: "22:30:00"
actions:
  - action: select.select_option
    target:
      entity_id: select.ledstrip_mode
    data:
      option: night
```

### Lamp calibration

Lamps in one zone can look different with the same settings. Under
**Configure → Lamp calibration**, pick a lamp and make it match the others.
The defaults (0 K, 0 % and 100 %) remove the calibration.

**Colour temperature offset**: a colour lamp without a white channel shows
warm white redder than an RGBW lamp, whose white LEDs soften it. With an
offset of +600 K, the zone's 1000 K evening colour shows on that lamp as 1600
K, while the RGBW lamps keep 1000 K plus their white channel. Inside the
lamp's own white range the offset shifts its colour temperature the same way,
so there is no jump at the edge of the range. Patterns aren't affected.

**Lowest and highest brightness**: lamps dim differently, so 5 % can be fine on
one lamp and nearly dark on another. The zone's 0-100 % is spread between the
two. With a lowest brightness of 20 %, Night at 5 % gives that lamp 24 %, and
100 % stays 100 %. This applies whenever the zone sets brightness: in Night,
and in Daylight with a lux sensor.

Home Assistant 2026.12 and newer put the device's area in front of new
entity IDs, for example `select.living_room_ledstrip_mode`.

## Installation

Requires Home Assistant 2025.12.0 or newer (see
[Supported Home Assistant versions](#supported-home-assistant-versions)).

[![Open this repository in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=RaimondB&repository=homeassistant-color-orchestrator&category=integration)

> **Not in the default catalog yet.** Until it is listed, search won't find
> **Color Orchestrator**: use [Custom repository](#custom-repository) below.

### Marketplace (Home Assistant 2026.11 and newer, recommended)

1. Open **Settings → Marketplace** and search for **Color Orchestrator**, or
   select the button above to open this repository in the Marketplace.
2. Download **Color Orchestrator** and restart Home Assistant.

New versions show up under **Settings → Updates**. Already installed it with
HACS? There's nothing to do: Home Assistant moves it into the Marketplace the
first time it starts on 2026.11.

### HACS (Home Assistant 2026.10 and older)

1. Open HACS and search for **Color Orchestrator**, or select the button
   above to open this repository in HACS.
2. Download **Color Orchestrator** and restart Home Assistant.

### Custom repository

If Color Orchestrator does not appear in search:

1. Add `https://github.com/RaimondB/homeassistant-color-orchestrator` as a
   custom repository of type **Integration**:
   - **Marketplace**: add it as a custom repository from the Marketplace
     menu. The Marketplace asks you to connect GitHub once for this; browsing
     and installing from the catalog don't need it.
   - **HACS**: open the menu (⋮), choose **Custom repositories**, and add the
     URL with category **Integration**.
2. Download **Color Orchestrator** and restart Home Assistant.

### Manual

Download `color_orchestrator.zip` from the
[latest release](https://github.com/RaimondB/homeassistant-color-orchestrator/releases/latest),
extract it into `<config>/custom_components/color_orchestrator/`, and restart
Home Assistant. Manual installs don't get update notifications.

### Set up

1. Go to **Settings → Devices & services → Helpers → Create helper → Color
   Orchestrator** (or **Add integration → Color Orchestrator**).
2. Name the zone, choose its lamps, optionally a lux sensor, its warmest and
   coolest colour temperature, and the [daylight curve](#daylight-curve).
3. The zone starts in **Daylight** mode and **Auto**. Change lamps, lux sensor
   or range later with **Configure → Zone**, and calibrate a lamp with
   **Configure → Lamp calibration**.

## Coming from the daylight-rgbw Node-RED nodes

| Node-RED | Color Orchestrator |
|---|---|
| `daylight-rgbw` with latitude/longitude | Daylight mode, using Home Assistant's location |
| min/max colour temperature | the zone's colour temperature range (same 1000 / 6000 K defaults). For the same colours as before, choose the **Real sun height** curve |
| white level (input or `white-level` topic) | `number.<zone>_white_level` |
| `color-temp` topic | not needed: pick a mode, or switch the zone to Manual |
| `item-switch` ON/OFF gating | automatic: only lamps that are on get colour, and a lamp that turns on gets it at once |
| four channel outputs (R, G, B, W dimmers) | one `rgbw_color` command to the RGBW light: a quarter of the traffic |
| `animate-rgbw` disco / rainbow | Disco / Rainbow modes (rainbow at one step a second instead of every 100 ms) |
| Kelvin or mired output | not needed: each lamp gets what it supports |

## Supported Home Assistant versions

Requires **Home Assistant 2025.12.0 or newer**.

Home Assistant only supports its latest release, so this integration
supports the Home Assistant releases from about the **last 12 months**. The
minimum is raised in a deliberate batch about twice a year, and every raise
is released as a new **major version**. CI tests the minimum and the latest
release on every pull request. Details:
[CONTRIBUTING.md](CONTRIBUTING.md#3-platform-support-policy).

## License

MIT
