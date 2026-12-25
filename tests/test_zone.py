"""The zone engine, with mocked lamps and service calls."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Context, HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
    mock_restore_cache,
    mock_restore_cache_with_extra_data,
)

from custom_components.color_orchestrator.color import kelvin_to_rgb
from custom_components.color_orchestrator.const import (
    CONF_CURVE,
    CONF_LIGHTS,
    CONF_LUX_SENSOR,
    CONF_MAX_KELVIN,
    CONF_MIN_KELVIN,
    CURVE_DAILY,
    DOMAIN,
)

STRIP = "light.strip"  # RGBW
HUE = "light.hue"  # colour temperature + hs
SPARE = "light.spare"  # RGBW, off
LUX = "sensor.zithoek_lux"
NOON = "2026-06-21 11:40:00+00:00"  # sun at 61.3 deg in Utrecht: ~4408 K

RGBW_ATTRS = {"supported_color_modes": ["rgbw"], "color_mode": "rgbw"}
HUE_ATTRS = {
    "supported_color_modes": ["color_temp", "hs"],
    "min_color_temp_kelvin": 2000,
    "max_color_temp_kelvin": 6500,
}


def _eid(hass: HomeAssistant, platform: str, key: str) -> str:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert entity_id is not None
    return entity_id


@pytest.fixture
async def lamps(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    freezer.move_to(NOON)
    hass.config.latitude, hass.config.longitude = 52.09, 5.12
    hass.states.async_set(STRIP, "on", RGBW_ATTRS)
    hass.states.async_set(HUE, "on", HUE_ATTRS)
    hass.states.async_set(SPARE, "off", RGBW_ATTRS)
    hass.states.async_set(LUX, "28")
    return async_mock_service(hass, "light", "turn_on")


@pytest.fixture
async def zone(hass: HomeAssistant, lamps):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Ledstrip",
        data={},
        options={
            CONF_LIGHTS: [STRIP, HUE, SPARE],
            CONF_LUX_SENSOR: LUX,
            CONF_MIN_KELVIN: 1000,
            CONF_MAX_KELVIN: 6000,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    yield entry
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def _calls_for(calls, entity_id: str):
    return [c.data for c in calls if c.data["entity_id"] == entity_id]


async def test_daylight_sets_on_lamps_never_switches_on(hass, lamps, zone) -> None:
    calls = lamps
    strip = _calls_for(calls, STRIP)
    hue = _calls_for(calls, HUE)
    assert len(strip) == 1 and len(hue) == 1
    assert _calls_for(calls, SPARE) == []  # off: left alone
    kelvin = float(hass.states.get(_eid(hass, "sensor", "color_temperature")).state)
    assert kelvin == pytest.approx(4408, abs=5)
    assert strip[0]["rgbw_color"] == (*kelvin_to_rgb(kelvin), 115)  # white 45 %
    assert hue[0]["color_temp_kelvin"] == round(kelvin)
    # 28 lx between 10 (dark) and 300 (bright): ~94 % brightness
    assert strip[0]["brightness_pct"] == 94


async def test_daylight_is_rate_limited_and_deadbanded(
    hass, lamps, zone, freezer
) -> None:
    calls = lamps
    sent = len(calls)
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == sent  # nothing changed noticeably

    hass.states.async_set(LUX, "400")  # daylight gets strong
    for _ in range(6):  # smoothed over ticks, and at most every 5 min
        freezer.tick(timedelta(seconds=61))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    newer = _calls_for(calls, STRIP)
    assert len(newer) == 2
    assert newer[-1]["brightness_pct"] < 94


async def test_lamp_turning_on_gets_colour_at_once(hass, lamps, zone) -> None:
    hass.states.async_set(SPARE, "on", RGBW_ATTRS)
    await hass.async_block_till_done()
    assert len(_calls_for(lamps, SPARE)) == 1


async def test_manual_change_switches_to_manual_until_off_on(hass, lamps, zone) -> None:
    auto = _eid(hass, "switch", "auto")
    assert hass.states.get(auto).state == "on"
    user = Context(user_id="someone")
    hass.states.async_set(
        STRIP, "on", {**RGBW_ATTRS, "rgbw_color": (1, 2, 3, 4)}, context=user
    )
    await hass.async_block_till_done()
    assert hass.states.get(auto).state == "off"

    sent = len(lamps)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": _eid(hass, "select", "mode"), "option": "disco"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert len(lamps) == sent  # Manual: the zone doesn't touch the lamps

    hass.states.async_set(STRIP, "off", RGBW_ATTRS)
    hass.states.async_set(STRIP, "on", RGBW_ATTRS)
    await hass.async_block_till_done()
    assert hass.states.get(auto).state == "on"  # off and on again: Auto


async def test_device_reports_are_not_manual(hass, lamps, zone) -> None:
    """State updates without a user (device reports, automations) don't count."""
    hass.states.async_set(STRIP, "on", {**RGBW_ATTRS, "brightness": 12})
    await hass.async_block_till_done()
    assert hass.states.get(_eid(hass, "switch", "auto")).state == "on"


async def test_auto_switch_off_and_on(hass, lamps, zone) -> None:
    auto = _eid(hass, "switch", "auto")
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": auto}, blocking=True
    )
    sent = len(lamps)
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": auto}, blocking=True
    )
    await hass.async_block_till_done()
    assert len(lamps) == sent + 2  # both on lamps re-applied


async def test_white_level_change_applies_now(hass, lamps, zone) -> None:
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": _eid(hass, "number", "white_level"), "value": 0},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert _calls_for(lamps, STRIP)[-1]["rgbw_color"][3] == 0


async def test_christmas_pattern_runs_on_colour_lamps(hass, lamps, zone) -> None:
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": _eid(hass, "select", "mode"), "option": "christmas"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert _calls_for(lamps, STRIP)[-1]["rgbw_color"] == (255, 0, 0, 0)
    assert _calls_for(lamps, HUE)[-1]["rgb_color"] == (255, 0, 0)
    assert _calls_for(lamps, SPARE) == []


async def test_mode_restored_after_restart(hass, lamps) -> None:
    mock_restore_cache(
        hass,
        (
            State("select.ledstrip_mode", "disco"),
            State("switch.ledstrip_automatic", "off"),
        ),
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Ledstrip",
        data={},
        options={CONF_LIGHTS: [STRIP], CONF_MIN_KELVIN: 1000, CONF_MAX_KELVIN: 6000},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("select.ledstrip_mode").state == "disco"
    assert hass.states.get("switch.ledstrip_automatic").state == "off"
    assert lamps == []  # Manual: nothing sent
    await hass.config_entries.async_unload(entry.entry_id)


async def test_fibaro_native_programs(hass, lamps) -> None:
    """The Fibaro RGBW controller runs fireplace/rainbow/... itself."""
    zwave = async_mock_service(hass, "zwave_js", "set_config_parameter")
    config_entry = MockConfigEntry(domain="zwave_js")
    config_entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={("zwave_js", "1-28")},
        manufacturer="Fibargroup",
        model="FGRGBWM-441",
    )
    er.async_get(hass).async_get_or_create(
        "light",
        "zwave_js",
        "28-rgbw",
        device_id=device.id,
        suggested_object_id="ledstrip",
        capabilities={"supported_color_modes": ["rgbw"]},
    )
    hass.states.async_set("light.ledstrip", "on", RGBW_ATTRS)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Zithoek",
        data={},
        options={
            CONF_LIGHTS: ["light.ledstrip", HUE],
            CONF_MIN_KELVIN: 1000,
            CONF_MAX_KELVIN: 6000,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    mode = _eid(hass, "select", "mode")
    assert hass.states.get(mode).attributes["options"] == [
        "daylight",
        "night",
        "christmas",
        "disco",
        "rainbow",
        "fireplace",
        "storm",
        "aurora",
        "police",
    ]
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": mode, "option": "fireplace"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert zwave[-1].data == {
        "entity_id": "light.ledstrip",
        "parameter": 72,
        "value": 6,
    }

    before = len(lamps)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": mode, "option": "rainbow"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert zwave[-1].data["value"] == 8  # native rainbow on the Fibaro...
    assert [c.data["entity_id"] for c in lamps[before:]] == [HUE]  # ...software on Hue
    await hass.config_entries.async_unload(entry.entry_id)


GO = "light.hue_go"
GO_ATTRS = {
    "supported_color_modes": ["color_temp", "hs"],
    "min_color_temp_kelvin": 2000,
    "max_color_temp_kelvin": 6535,
}


async def _calibrated_zone(hass: HomeAssistant) -> MockConfigEntry:
    hass.states.async_set(GO, "on", GO_ATTRS)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Ledstrip",
        data={},
        options={
            CONF_LIGHTS: [STRIP, GO],
            CONF_MIN_KELVIN: 1000,
            CONF_MAX_KELVIN: 6000,
            "calibration": {GO: {"kelvin_offset": 600}},
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_kelvin_offset_at_night(hass, lamps, freezer) -> None:
    """1000 K: the strip keeps 1000 K + W45, the Go gets the 1600 K colour."""
    freezer.move_to("2026-12-06 23:00:00+00:00")  # sun far below the horizon
    entry = await _calibrated_zone(hass)
    assert _calls_for(lamps, STRIP)[-1]["rgbw_color"] == (255, 58, 0, 115)
    assert _calls_for(lamps, GO)[-1] == {"entity_id": GO, "rgb_color": (255, 114, 0)}
    await hass.config_entries.async_unload(entry.entry_id)


async def test_kelvin_offset_in_white_range(hass, lamps) -> None:
    """In the Go's white range the offset shifts its colour temperature."""
    entry = await _calibrated_zone(hass)  # noon: ~4408 K
    kelvin = float(hass.states.get(_eid(hass, "sensor", "color_temperature")).state)
    assert _calls_for(lamps, GO)[-1]["color_temp_kelvin"] == round(kelvin + 600)
    assert _calls_for(lamps, STRIP)[-1]["rgbw_color"][:3] == kelvin_to_rgb(kelvin)
    await hass.config_entries.async_unload(entry.entry_id)


async def test_reconnecting_lamp_stays_manual(hass, lamps, zone) -> None:
    """A lamp dropping off the network isn't switched off and on again."""
    auto = _eid(hass, "switch", "auto")
    dimmed = {**HUE_ATTRS, "brightness": 40}
    hass.states.async_set(HUE, "on", dimmed, context=Context(user_id="someone"))
    await hass.async_block_till_done()
    assert hass.states.get(auto).state == "off"

    sent = len(lamps)
    for gone in ("unavailable", "unknown"):
        hass.states.async_set(HUE, gone)
        await hass.async_block_till_done()
        hass.states.async_set(HUE, "on", dimmed)
        await hass.async_block_till_done()
        assert hass.states.get(auto).state == "off"
    assert len(lamps) == sent

    # Really off, even if it drops off the network before coming on: Auto.
    for state in ("off", "unavailable", "on"):
        hass.states.async_set(HUE, state, HUE_ATTRS)
        await hass.async_block_till_done()
    assert hass.states.get(auto).state == "on"


async def test_reconnecting_lamp_gets_colour_in_auto(hass, lamps, zone) -> None:
    hass.states.async_set(HUE, "unavailable")
    await hass.async_block_till_done()
    sent = len(_calls_for(lamps, HUE))
    hass.states.async_set(HUE, "on", HUE_ATTRS)
    await hass.async_block_till_done()
    assert len(_calls_for(lamps, HUE)) == sent + 1


async def _start_zone(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Ledstrip",
        data={},
        options={
            CONF_LIGHTS: [STRIP, HUE, SPARE],
            CONF_MIN_KELVIN: 1000,
            CONF_MAX_KELVIN: 6000,
            **options,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _set_mode(hass: HomeAssistant, mode: str) -> None:
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": _eid(hass, "select", "mode"), "option": mode},
        blocking=True,
    )
    await hass.async_block_till_done()


async def test_manual_survives_restart_with_late_lamps(hass, lamps) -> None:
    """After a restart lamps go unavailable -> on when their network is up."""
    mock_restore_cache(hass, (State("switch.ledstrip_automatic", "off"),))
    hass.states.async_set(STRIP, "unavailable")
    hass.states.async_remove(HUE)
    entry = await _start_zone(hass)
    hass.states.async_set(STRIP, "on", RGBW_ATTRS)
    hass.states.async_set(HUE, "on", HUE_ATTRS)
    await hass.async_block_till_done()
    assert hass.states.get("switch.ledstrip_automatic").state == "off"
    assert lamps == []
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    ("when", "daily", "sun_height"),
    [
        ("2026-12-21 11:38:00+00:00", 6000, 1802),
        ("2026-06-21 11:41:00+00:00", 6000, 4408),
        ("2026-12-21 23:00:00+00:00", 1000, 1000),
    ],
)
async def test_curves(hass, lamps, freezer, when, daily, sun_height) -> None:
    freezer.move_to(when)
    for options, expected in (({CONF_CURVE: CURVE_DAILY}, daily), ({}, sun_height)):
        entry = await _start_zone(hass, **options)
        kelvin = float(hass.states.get(_eid(hass, "sensor", "color_temperature")).state)
        assert kelvin == pytest.approx(expected, abs=15)
        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()


async def test_night_dims_and_gives_brightness_back(hass, lamps) -> None:
    """Without a lux sensor nothing else would undo Night's dimming."""
    hass.states.async_set(STRIP, "on", {**RGBW_ATTRS, "brightness": 200})
    entry = await _start_zone(hass)
    assert "brightness" not in _calls_for(lamps, STRIP)[-1]

    await _set_mode(hass, "night")
    assert _calls_for(lamps, STRIP)[-1] == {
        "entity_id": STRIP,
        "rgbw_color": (255, 58, 0, 115),
        "brightness_pct": 5,
    }
    assert _calls_for(lamps, SPARE) == []  # off: left alone
    hass.states.async_set(STRIP, "on", {**RGBW_ATTRS, "brightness": 13})

    # As dim as a lamp goes, and still the brightness from before Night.
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": _eid(hass, "number", "night_brightness"), "value": 0.5},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert _calls_for(lamps, STRIP)[-1]["brightness_pct"] == 0.5

    # A lamp turning on at night is dimmed too, and one that is off when
    # Night ends gets its brightness back when it comes on.
    hass.states.async_set(SPARE, "on", {**RGBW_ATTRS, "brightness": 180})
    await hass.async_block_till_done()
    assert _calls_for(lamps, SPARE)[-1]["brightness_pct"] == 0.5
    hass.states.async_set(SPARE, "off", RGBW_ATTRS)
    await hass.async_block_till_done()

    await _set_mode(hass, "daylight")
    assert _calls_for(lamps, STRIP)[-1]["brightness"] == 200
    hass.states.async_set(SPARE, "on", {**RGBW_ATTRS, "brightness": 1})
    await hass.async_block_till_done()
    assert _calls_for(lamps, SPARE)[-1]["brightness"] == 180

    # Once: after that the lamp's brightness is left alone again.
    await _set_mode(hass, "daylight")
    assert "brightness" not in _calls_for(lamps, STRIP)[-1]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_night_ends_with_lux_brightness(hass, lamps, zone) -> None:
    hass.states.async_set(STRIP, "on", {**RGBW_ATTRS, "brightness": 200})
    await _set_mode(hass, "night")
    await _set_mode(hass, "daylight")
    last = _calls_for(lamps, STRIP)[-1]
    assert last["brightness_pct"] == 94
    assert "brightness" not in last


async def test_brightness_from_before_night_survives_restart(hass, lamps) -> None:
    mock_restore_cache_with_extra_data(
        hass,
        (
            (
                State("select.ledstrip_mode", "night"),
                {"day_brightness": {STRIP: 200, "light.not_in_zone": 9}},
            ),
        ),
    )
    hass.states.async_set(STRIP, "on", {**RGBW_ATTRS, "brightness": 13})
    entry = await _start_zone(hass)
    assert _calls_for(lamps, STRIP)[-1]["brightness_pct"] == 5
    await _set_mode(hass, "daylight")
    assert _calls_for(lamps, STRIP)[-1]["brightness"] == 200

    # And it is what a reload (changed options) hands over.
    await _set_mode(hass, "night")
    hass.states.async_set(STRIP, "on", {**RGBW_ATTRS, "brightness": 13})
    before = dict(entry.runtime_data.day_brightness)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.day_brightness == before
    await hass.config_entries.async_unload(entry.entry_id)


async def test_brightness_range_per_lamp(hass, lamps) -> None:
    """Each lamp dims within its own range; the others are unaffected."""
    entry = await _start_zone(
        hass,
        **{CONF_LUX_SENSOR: LUX},
        calibration={STRIP: {"min_brightness": 20}, SPARE: {"max_brightness": 10}},
    )
    assert _calls_for(lamps, HUE)[-1]["brightness_pct"] == 94  # daylight, 28 lx
    assert _calls_for(lamps, STRIP)[-1]["brightness_pct"] == 96

    await _set_mode(hass, "night")  # 5 %
    assert _calls_for(lamps, HUE)[-1]["brightness_pct"] == 5
    assert _calls_for(lamps, STRIP)[-1]["brightness_pct"] == 24

    # 10 % of 5 % would round to 0, which switches a lamp off.
    hass.states.async_set(SPARE, "on", RGBW_ATTRS)
    await hass.async_block_till_done()
    assert _calls_for(lamps, SPARE)[-1]["brightness_pct"] == 0.5
    await hass.config_entries.async_unload(entry.entry_id)
