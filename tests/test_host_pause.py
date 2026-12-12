# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_host_pause.py, Version: 0.31.5 (2026-12-11)

"""Home Assistant paused, and treated as a restart (rule FRZ-21).

A host that suspends or pauses the virtual machine Home Assistant runs
in stops every minute check, and in a KVM guest the steady clock keeps
running through it, so both clocks move together and only the gap
between two checks shows. Before, every fast device was then pushed as
stopped reporting and recovered minutes later. Now the time paused
counts against no device, each clock restarts at the resume, and the
brief says Home Assistant was paused and for how long.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.device_sentinel.const import (
    CONF_HIGH_PRIORITY_TARGETS,
    DATA_DEVICES,
    DATA_SYSTEM_EVENTS,
    DEV_FROZEN_CATEGORY,
    SYS_CLOCK_RESET,
    SYS_DURATION,
    SYS_KIND,
    SYS_PAUSE,
)

from .helpers import register_device, setup_coordinator
from .outage_helpers import PIN, arm

pytestmark = pytest.mark.pause_detection


async def _house(hass, freezer):
    freezer.move_to(PIN)
    devices = [register_device(hass, f"p{index}", name=f"Plug {index}") for index in range(4)]
    calls = []

    async def phone(call):
        calls.append(call.data.get("message", ""))
    hass.services.async_register("notify", "phone", phone)
    coord = await setup_coordinator(hass, {CONF_HIGH_PRIORITY_TARGETS: ["notify.phone"]})
    coord._grace_until = 0.0
    steady = {"t": 1000.0}
    coord._monotonic = lambda: steady["t"]
    for device, _entities in devices:
        arm(coord, device.id, rhythm=600.0)
    state = {"n": 0}

    async def minutes(count):
        for _ in range(count):
            freezer.tick(timedelta(seconds=60))
            steady["t"] += 60
            state["n"] += 1
            if state["n"] % 5 == 0:
                for _device, (entity_id,) in devices:
                    hass.states.async_set(entity_id, str(state["n"]))
            async_fire_time_changed(hass, dt_util.utcnow())
            await hass.async_block_till_done()

    await minutes(30)
    return coord, devices, calls, steady, minutes


def _events(coord, kind):
    return [row for row in coord.data.get(DATA_SYSTEM_EVENTS) or [] if row.get(SYS_KIND) == kind]


@pytest.mark.parametrize("hours", [1, 2])
async def test_a_pause_flags_nothing_and_is_told(hass, freezer, hours):
    coord, devices, calls, steady, minutes = await _house(hass, freezer)
    before = len(calls)
    freezer.move_to(dt_util.utcnow() + timedelta(hours=hours))
    steady["t"] += hours * 3600
    await minutes(30)
    assert calls[before:] == []
    records = coord.data[DATA_DEVICES]
    assert not [d.name for d, _ in devices if records[d.id].get(DEV_FROZEN_CATEGORY)]
    paused = _events(coord, SYS_PAUSE)
    assert len(paused) == 1 and abs(paused[0][SYS_DURATION] - hours * 3600 - 60) < 5
    assert not _events(coord, SYS_CLOCK_RESET)
    sentence = coord._system_event_sentence_plain(paused[0])
    assert sentence.startswith(f"Home Assistant was paused for {hours}h and resumed at "), sentence


async def test_a_short_wait_is_not_a_pause(hass, freezer):
    coord, _devices, _calls, steady, minutes = await _house(hass, freezer)
    freezer.move_to(dt_util.utcnow() + timedelta(minutes=3))
    steady["t"] += 180
    await minutes(5)
    assert not _events(coord, SYS_PAUSE)


async def test_a_clock_step_is_still_a_step(hass, freezer):
    coord, _devices, calls, _steady, minutes = await _house(hass, freezer)
    before = len(calls)
    freezer.move_to(dt_util.utcnow() + timedelta(hours=2))
    await minutes(30)
    assert calls[before:] == []
    assert len(_events(coord, SYS_CLOCK_RESET)) == 1
    assert not _events(coord, SYS_PAUSE)
