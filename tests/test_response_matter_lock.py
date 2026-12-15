# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_matter_lock.py, Version: 0.31.10 (2026-12-15)

"""A Matter lock answers with locked, unlocked or open (rule SIG-27).

Home Assistant shows a Matter lock locking, unlocking or opening the
moment it sends the command, so only the lock's own report answers.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.device_sentinel.response_networks import device_answer

from .response_house import _device, answer, command, response_house


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        (["locked", "locking"], ["locked"]),
        (["open", "opening", "unlocked", "unlocking"], ["open", "unlocked"]),
        (["open", "opening"], ["open"]),
        (["locking"], None),
    ],
)
def test_a_matter_lock_is_answered_only_by_where_it_ends(states, expected):
    want = {"states": states, "checks": []}
    narrowed = device_answer("matter", "lock", want)
    assert (narrowed["states"] if narrowed else None) == expected


def test_other_locks_and_other_matter_devices_are_unchanged():
    want = {"states": ["locked", "locking"], "checks": []}
    assert device_answer("zwave_js", "lock", want) is want
    assert device_answer("mqtt", "lock", want) is want
    switch = {"states": ["on"], "checks": []}
    assert device_answer("matter", "switch", switch) is switch
    assert device_answer("matter", "lock", None) is None


async def _matter_lock(hass: HomeAssistant):
    house = await response_house(hass)
    matter = next(e for e in hass.config_entries.async_entries() if e.domain == "matter")
    device, (lock_id,) = _device(
        hass, matter, ("matter", "deviceid_00000000000004D2-0000000000000009-MatterNodeDevice"), "Back Door",
        [("lock", "matter", "00000000000004D2-0000000000000009-MatterNodeDevice-1-MatterLock-257-0", "back_door", {})],
    )
    house.coord._watched[device.id] = "matter"
    house.coord._rebuild_registry_view()
    hass.states.async_set(lock_id, "locked")
    await hass.async_block_till_done()
    return house, lock_id


async def test_unlocking_written_by_home_assistant_does_not_answer(hass: HomeAssistant, freezer):
    """Before, "unlocking" confirmed the command in about 2 ms."""
    house, lock_id = await _matter_lock(hass)
    await command(hass, "lock", "unlock", {"entity_id": lock_id})
    answer(hass, house, lock_id, "unlocking")
    await hass.async_block_till_done()
    assert house.events == []
    freezer.tick(1.8)
    answer(hass, house, lock_id, "unlocked")
    await hass.async_block_till_done()
    (event,) = house.events
    assert (event["integration"], event["outcome"]) == ("matter", "confirmed")
    taken = datetime.fromisoformat(event["reported"]) - datetime.fromisoformat(event["sent"])
    assert taken.total_seconds() == pytest.approx(1.8, abs=0.01)


async def test_a_lock_that_never_ends_its_move_has_no_response(hass: HomeAssistant, freezer):
    """Home Assistant puts the old state back after 30 seconds."""
    house, lock_id = await _matter_lock(hass)
    await command(hass, "lock", "unlock", {"entity_id": lock_id})
    answer(hass, house, lock_id, "unlocking")
    freezer.tick(30)
    async_fire_time_changed(hass)
    answer(hass, house, lock_id, "locked")
    await hass.async_block_till_done()
    assert house.events == []
    freezer.tick(31)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    (event,) = house.events
    assert event["outcome"] == "no_response"
