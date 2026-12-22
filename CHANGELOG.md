# Changelog

## [1.1.0](https://github.com/RaimondB/homeassistant-color-orchestrator/compare/homeassistant-color-orchestrator-v1.0.0...homeassistant-color-orchestrator-v1.1.0) (2026-12-13)

### New

- **Lamp calibration**: give a lamp a colour temperature offset so it matches the others in its zone. A colour lamp without a white channel shows warm white redder than an RGBW lamp: with +600 K it shows the zone's 1000 K as 1600 K. Find it under **Configure → Lamp calibration**.
- **Configure** now opens a menu: *Zone* (lamps, lux sensor, colour temperature range) or *Lamp calibration*.

### Upgrade notes

No action needed: update through HACS or the Marketplace and restart Home Assistant.

## 1.0.0 (2026-12-06)

### First release

- Colour zones for any colour lamp: **Daylight** (colour temperature follows the sun), **brightness from a lux sensor** (more light when the room is dark), patterns (**Christmas, Disco, Rainbow**), and built-in programs of the Fibaro RGBW controller (fireplace, storm, rainbow, aurora, police).
- Each lamp gets what it supports: RGBW channels with a white level, a colour temperature, or the matching colour.
- Never switches lamps on or off. A lamp that turns on gets its colour immediately. A change made by hand switches the zone to Manual; switching the lamp off and on returns it to Auto.
- The Home Assistant successor of the daylight-rgbw Node-RED nodes; see the README for the mapping.

### Upgrade notes

Install through HACS or the Marketplace as a custom repository, then add a zone under Settings → Devices & services → Helpers.

