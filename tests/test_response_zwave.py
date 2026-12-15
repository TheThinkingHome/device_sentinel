# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_zwave.py, Version: 0.31.10 (2026-12-15)

"""Z-Wave's exceptions (rule SIG-27): three commands Home Assistant
writes the moment it sends them, and devices that sleep until they wake."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.response_networks import at_once, zwave_sleeps

from .response_house import STUDY, _device, answer, command, response_house, study_counts, study_log


@pytest.mark.parametrize(
    ("service", "data", "current", "expected"),
    [
        ("turn_on", {}, "off", True),
        ("turn_on", {"transition": 2}, "off", True),
        ("turn_on", {"hs_color": [10, 50]}, "on", True),
        ("toggle", {}, "off", True),
        ("toggle", {}, "on", False),
        ("turn_on", {"brightness": 40}, "off", False),
        ("turn_on", {"brightness_pct": 40}, "off", False),
        ("turn_on", {"brightness_step": 10}, "on", False),
        ("turn_off", {}, "on", False),
    ],
)
def test_a_light_turned_on_without_a_brightness_is_written_at_once(service, data, current, expected):
    assert at_once("zwave_js", "light", service, data, "1.12-38-0-currentValue", current) is expected


def test_only_a_barrier_switch_is_written_at_once():
    assert at_once("zwave_js", "switch", "turn_on", {}, "3967862967.20-102-0-signalingState-2", "off")
    assert not at_once("zwave_js", "switch", "turn_on", {}, "3967862967.21-37-0-currentValue", "off")
    assert not at_once("zwave_js", "switch", "turn_on", {}, "", "off")


@pytest.mark.parametrize(
    ("service", "data", "current", "expected"),
    [
        ("turn_on", {}, "off", True),
        ("toggle", {}, "off", True),
        ("toggle", {}, "on", False),
        ("turn_on", {"percentage": 50}, "off", False),
        ("turn_on", {"preset_mode": "breeze"}, "off", False),
        ("set_percentage", {"percentage": 50}, "off", False),
        ("turn_off", {}, "on", False),
    ],
)
def test_a_fan_turned_on_without_a_speed_is_written_at_once(service, data, current, expected):
    assert at_once("zwave_js", "fan", service, data, "3967862967.40-38-0-currentValue", current) is expected


def test_a_thermostat_fan_is_not_written_at_once():
    """Only a fan on the Multilevel Switch class is set to its previous speed."""
    assert not at_once("zwave_js", "fan", "turn_on", {}, "3967862967.41-68-0-off", "off")


def test_no_other_network_is_written_at_once():
    assert not at_once("zha", "light", "turn_on", {}, "x", "off")
    assert not at_once("matter", "switch", "turn_on", {}, "1.20-102-0-x", "off")
    assert not at_once("zha", "fan", "turn_on", {}, "1.40-38-0-x", "off")


def test_a_device_that_sleeps_reads_asleep_or_awake():
    assert zwave_sleeps("asleep") and zwave_sleeps("awake")
    assert not zwave_sleeps("alive") and not zwave_sleeps("dead") and not zwave_sleeps(None)


async def test_a_light_on_with_no_brightness_is_not_timed(hass: HomeAssistant):
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.den_light})
    await hass.async_block_till_done()
    assert house.coord._resp_state()["pending"] == {}
    assert study_counts(house)["zwave_js"]["skipped"] == {"state_written_at_once": 1}


async def test_a_light_on_with_a_brightness_is_followed(hass: HomeAssistant, freezer):
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.den_light, "brightness": 99})
    freezer.tick(0.4)
    answer(hass, house, house.den_light, "on", brightness=99)
    await hass.async_block_till_done()
    (entry,) = study_log(house)
    assert (entry["integration"], entry["outcome"], entry["ms"]) == ("zwave_js", "confirmed", 400.0)
    assert entry["extra"] == {"node_status": "alive"}
    assert entry["limit_s"] == 60.0


async def test_a_barrier_signal_is_not_timed(hass: HomeAssistant):
    house = await response_house(hass, STUDY)
    await command(hass, "switch", "turn_on", {"entity_id": house.garage_signal})
    await hass.async_block_till_done()
    assert study_counts(house)["zwave_js"]["skipped"] == {"state_written_at_once": 1}


async def test_a_sleeping_device_is_not_timed(hass: HomeAssistant):
    house = await response_house(hass, STUDY)
    hass.states.async_set(house.door_status, "asleep")
    await command(hass, "lock", "unlock", {"entity_id": house.door_lock})
    await hass.async_block_till_done()
    assert house.coord._resp_state()["pending"] == {}
    assert study_counts(house)["zwave_js"]["skipped"] == {"device_sleeps": 1}


async def test_a_lock_that_listens_is_timed(hass: HomeAssistant, freezer):
    """A lock that does not sleep answers in seconds: followed."""
    house = await response_house(hass, STUDY)
    await command(hass, "lock", "lock", {"entity_id": house.door_lock})
    await command(hass, "lock", "unlock", {"entity_id": house.door_lock})
    freezer.tick(2.0)
    answer(hass, house, house.door_lock, "unlocking")
    await hass.async_block_till_done()
    outcomes = [e["outcome"] for e in study_log(house)]
    # Locking a locked lock asks nothing; unlocking answers at "unlocking".
    assert outcomes == ["confirmed"]


async def test_a_fan_on_with_no_speed_is_not_timed(hass: HomeAssistant):
    """Home Assistant writes "on" as it sends the command."""
    house = await response_house(hass, STUDY)
    zwave = next(e for e in hass.config_entries.async_entries() if e.domain == "zwave_js")
    device, (fan_id,) = _device(
        hass, zwave, ("zwave_js", "3967862967-40"), "Ceiling Fan",
        [("fan", "zwave_js", "3967862967.40-38-0-currentValue", "ceiling_fan", {})],
    )
    house.coord._watched[device.id] = "zwave_js"
    house.coord._rebuild_registry_view()
    hass.services.async_register("fan", "turn_on", lambda call: house.calls.append(call))
    hass.states.async_set(fan_id, "off")
    await command(hass, "fan", "turn_on", {"entity_id": fan_id})
    answer(hass, house, fan_id, "on")
    await hass.async_block_till_done()
    assert house.coord._resp_state()["pending"] == {}
    assert study_counts(house)["zwave_js"]["skipped"] == {"state_written_at_once": 1}
