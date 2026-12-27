# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_push_dated_as_the_brief.py, Version: 0.33.0 (2026-12-27)

"""A push names the moment the brief names (rule NOTE-01).

When a device went matters more than when it reached the Problem List:
a device unavailable at 10:15 is pushed some minutes later, after the
three-minute check and its own wait, and the push still says 10:15, as
the brief does. A problem that began on an earlier day says the day.
"""

from __future__ import annotations

from datetime import timedelta

from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.device_sentinel import clock
from custom_components.device_sentinel.const import (
    CONF_HIGH_PRIORITY_TARGETS,
    DATA_INCIDENTS,
    INC_KIND,
    INC_SINCE,
)

from .helpers import register_device, setup_coordinator
from .outage_helpers import PIN, arm


async def _minutes(hass, freezer, count, entity_id=None):
    for _ in range(count):
        freezer.tick(timedelta(seconds=60))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()


async def test_an_unavailable_device_is_pushed_at_the_moment_it_went(hass, freezer):
    freezer.move_to(PIN)
    device, (entity_id,) = register_device(hass, "hall", name="Hall Motion")
    hass.states.async_set(entity_id, "off")
    calls = []

    async def phone(call):
        calls.append(call.data.get("message", ""))
    hass.services.async_register("notify", "phone", phone)
    coord = await setup_coordinator(hass, {CONF_HIGH_PRIORITY_TARGETS: ["notify.phone"]})
    coord._grace_until = 0.0
    arm(coord, device.id, rhythm=1800.0)
    hass.states.async_set(entity_id, "on")
    await _minutes(hass, freezer, 2)
    went = dt_util.now()
    hass.states.async_set(entity_id, "unavailable")
    await _minutes(hass, freezer, 30)
    pushed = [message for message in calls if "Hall Motion became unavailable" in message]
    assert pushed, calls
    said = clock.time_text(went)
    assert pushed[0].startswith(f"At {said}, "), (pushed[0], said)
    opened = [row for row in coord.data[DATA_INCIDENTS] if row[INC_KIND] == "unavailable"]
    assert opened and abs(opened[-1][INC_SINCE] - went.timestamp()) < 1


async def test_a_problem_from_an_earlier_day_says_its_day(hass, freezer):
    """The sentence's time is read with its day, so "At 3:12 PM" is never
    taken for today."""
    from custom_components.device_sentinel.problem_list import ProblemListMixin

    seen = []
    freezer.move_to(PIN)
    coord = await setup_coordinator(hass)
    original = ProblemListMixin._event_line

    def spy(kind, name, when, recovery, left, said=None, more=None):
        seen.append(when)
        return original(kind, name, when, recovery, left, said, more)

    coord._event_line = spy
    yesterday = (dt_util.utcnow() - timedelta(days=1)).timestamp()
    coord._collect_event("unavailable", "Garage Door", recovery=False, device_id="x", at=yesterday)
    coord._collect_event("unavailable", "Garage Door", recovery=False, device_id="y", at=dt_util.utcnow().timestamp())
    moment = dt_util.as_local(dt_util.utc_from_timestamp(yesterday))
    assert seen[0] == clock.day_time_text(moment)
    assert seen[1] == clock.time_text(dt_util.now())
