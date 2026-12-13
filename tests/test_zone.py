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
)

from custom_components.color_orchestrator.color import kelvin_to_rgb
from custom_components.color_orchestrator.const import (
    CONF_LIGHTS,
    CONF_LUX_SENSOR,
    CONF_MAX_KELVIN,
    CONF_MIN_KELVIN,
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
