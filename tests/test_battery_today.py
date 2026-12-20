# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_today.py, Version: 0.32.4 (2026-12-20)

"""Today's high, low and reading now beside a battery's level (rule
BAT-17)."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.const import (
    DEV_BATTERY_DAILY,
    DEV_BATTERY_DAY_COUNTS,
    DEV_BATTERY_DAY_LEVELS,
    DEV_BATTERY_VALUE,
)
from custom_components.device_sentinel.detect_battery import battery_today

from .helpers import setup_coordinator, thresholds
from .test_falling_surfaces import _battery_device


def test_today_is_its_highest_and_lowest_level_so_far():
    """Door 2nd Bedroom: 6.5% in the morning, 1% and 0% after it."""
    record = {DEV_BATTERY_DAY_LEVELS: [6.5, 1.0, 0.0], DEV_BATTERY_DAY_COUNTS: [3, 4, 5]}
    assert battery_today(record) == {"high": 6.5, "low": 0.0}


def test_a_level_held_for_seconds_decides_neither_end():
    record = {DEV_BATTERY_DAY_LEVELS: [8.0, 6.5, 0.0, 1.0], DEV_BATTERY_DAY_COUNTS: [1, 3, 1, 2]}
    assert battery_today(record) == {"high": 6.5, "low": 1.0}


def test_a_reading_now_keeps_its_half_point():
    """Motion Hall reads 88.5%, kept as 88 for the day: the high and low
    read 88.5, not under the reading now, as the midnight roll keeps the
    half point for the high (rule BAT-02)."""
    record = {DEV_BATTERY_DAY_LEVELS: [88.0], DEV_BATTERY_DAY_COUNTS: [4], DEV_BATTERY_VALUE: 88.5}
    assert battery_today(record) == {"high": 88.5, "low": 88.5}
    # Only the end the reading rounds to takes it.
    record = {DEV_BATTERY_DAY_LEVELS: [90.0, 88.0], DEV_BATTERY_DAY_COUNTS: [3, 4], DEV_BATTERY_VALUE: 88.5}
    assert battery_today(record) == {"high": 90.0, "low": 88.5}
    record = {DEV_BATTERY_DAY_LEVELS: [90.0, 88.0], DEV_BATTERY_DAY_COUNTS: [3, 4], DEV_BATTERY_VALUE: 89.0}
    assert battery_today(record) == {"high": 90.0, "low": 88.0}


def test_nothing_heard_today_says_nothing():
    assert battery_today({}) is None
    assert battery_today({DEV_BATTERY_DAY_LEVELS: [], DEV_BATTERY_DAY_COUNTS: []}) is None
    # Out of step after a hand edit: nothing, never an error.
    assert battery_today({DEV_BATTERY_DAY_LEVELS: [5.0], DEV_BATTERY_DAY_COUNTS: [1, 2]}) is None


async def test_the_page_and_battery_trends_carry_today(hass: HomeAssistant):
    from .battery_histories import DOOR_2ND_BEDROOM

    device, entity_id = _battery_device(hass, "Door 2nd Bedroom", 0.0)
    coord = await setup_coordinator(hass, thresholds(10))
    coord._grace_until = 0.0
    record = coord.data["devices"][device.id]
    record[DEV_BATTERY_DAILY] = list(DOOR_2ND_BEDROOM)
    hass.states.async_set(entity_id, "0", {"device_class": "battery", "unit_of_measurement": "%"})
    await hass.async_block_till_done()
    record[DEV_BATTERY_VALUE] = 0.0
    record[DEV_BATTERY_DAY_LEVELS] = [6.5, 1.0, 0.0]
    record[DEV_BATTERY_DAY_COUNTS] = [3, 4, 5]
    assert coord._page_battery(record)["today"] == {"high": 6.5, "low": 0.0}
    trends = coord.battery_trends()
    row = next(r for r in trends["problems"] if r["device_id"] == device.id)
    assert row["today"] == {"high": 6.5, "low": 0.0}
    cell = next(c for c in trends["cell_rows"] if c["device_id"] == device.id)
    assert cell["today"] == {"high": 6.5, "low": 0.0}
    model = next(m for m in trends["models"] if m["lowest_id"] == device.id)
    assert model["lowest_today"] == {"high": 6.5, "low": 0.0}
