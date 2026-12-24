# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_chart_history.py, Version: 0.32.9 (2026-12-24)

"""The battery before, kept on the device page's charts, with a line on
the day it was changed or charged (rule BAT-17).

Only the charts read it: the weeks, the falling rules and the forecasts
stay on the battery in the device (rule BAT-06).
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_DAILY_PREVIOUS,
    DEV_BATTERY_VALUE,
)
from custom_components.device_sentinel.daily_dates import (
    FAMILY_BATTERY,
    FAMILY_BATTERY_PREVIOUS,
    set_dates,
)

from tests.helpers import register_device, setup_entry

OLD = [30.0, 28.0, 25.0, 21.0, 16.0, 9.0]
NEW = [98.0, 98.0, 97.0, 97.0]


async def _house(hass: HomeAssistant):
    device, (entity_id,) = register_device(hass, "door", name="Door Bedroom")
    registry = er.async_get(hass)
    registry.async_update_entity(entity_id, original_device_class="battery")
    registry.async_update_entity(entity_id, unit_of_measurement="%")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._rebuild_registry_view()
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_BATTERY_VALUE] = 97.0
    return coord, device, record


def _days(last: date, count: int) -> list[date]:
    return [last - timedelta(days=count - 1 - i) for i in range(count)]


def _yesterday() -> date:
    return dt_util.now().date() - timedelta(days=1)


def _two_batteries(record, gap: int = 0) -> date:
    """OLD then NEW, NEW ending yesterday, `gap` days with nothing heard
    between them. Returns the new battery's first day."""
    first = _yesterday() - timedelta(days=len(NEW) - 1)
    record[DEV_BATTERY_DAILY] = list(NEW)
    set_dates(record, FAMILY_BATTERY, _days(_yesterday(), len(NEW)))
    record[DEV_BATTERY_DAILY_PREVIOUS] = list(OLD)
    set_dates(record, FAMILY_BATTERY_PREVIOUS, _days(first - timedelta(days=1 + gap), len(OLD)))
    return first


async def test_the_battery_before_is_drawn_ahead_of_the_one_in_the_device(hass: HomeAssistant):
    coord, device, record = await _house(hass)
    first = _two_batteries(record)
    history, changes = coord.battery_chart_history(device.id, record, 180)
    assert history == OLD + NEW
    assert changes == [{"day": first.isoformat(), "done": "changed"}]


async def test_the_page_draws_both_and_judges_one(hass: HomeAssistant):
    """The page's charts get both; its daily series, which the weeks and
    the forecasts read, stays the battery in the device."""
    coord, device, record = await _house(hass)
    _two_batteries(record)
    page = coord.dashboard_device(device.id)["battery"]
    assert page["history"] == OLD + NEW
    assert [v for v in page["daily"] if v is not None] == NEW
    assert not page["falling"]
    assert page["left"] is None


async def test_days_with_nothing_heard_are_empty_slots(hass: HomeAssistant):
    coord, device, record = await _house(hass)
    first = _two_batteries(record, gap=3)
    history, changes = coord.battery_chart_history(device.id, record, 180)
    assert history == [*OLD, None, None, None, *NEW]
    assert changes[0]["day"] == first.isoformat()


async def test_the_owners_day_places_the_line_between_the_two(hass: HomeAssistant):
    """A day the owner gave inside the gap is where the line stands."""
    coord, device, record = await _house(hass)
    first = _two_batteries(record, gap=3)
    given = first - timedelta(days=2)
    coord.battery_answer(device.id, "date", given.isoformat())
    history, changes = coord.battery_chart_history(device.id, record, 180)
    assert changes == [{"day": given.isoformat(), "done": "changed"}]
    assert [v for v in history if v is not None] == OLD + NEW


@pytest.mark.parametrize("off", [-30, 2])
async def test_a_day_that_is_not_between_them_is_not_used(hass: HomeAssistant, off: int):
    """An entry dated inside either battery's readings would put the line
    where no battery changed: the readings decide."""
    coord, device, record = await _house(hass)
    first = _two_batteries(record)
    wrong = (first + timedelta(days=off)).isoformat()
    coord._battery_entry = lambda _device_id, _record: {"day": wrong}
    _history, changes = coord.battery_chart_history(device.id, record, 180)
    assert changes == [{"day": first.isoformat(), "done": "changed"}]


async def test_a_rechargeable_reads_charged(hass: HomeAssistant):
    coord, device, record = await _house(hass)
    first = _two_batteries(record)
    coord._rechargeable = lambda _device_id: True
    _history, changes = coord.battery_chart_history(device.id, record, 180)
    assert changes == [{"day": first.isoformat(), "done": "charged"}]


async def test_changed_today_the_whole_curve_stays(hass: HomeAssistant):
    """The day a battery goes in, none of its days is kept yet: the page
    keeps the whole old curve, which was the first thing lost before."""
    coord, device, record = await _house(hass)
    record[DEV_BATTERY_DAILY] = []
    record[DEV_BATTERY_DAILY_PREVIOUS] = list(OLD)
    set_dates(record, FAMILY_BATTERY_PREVIOUS, _days(_yesterday(), len(OLD)))
    today = dt_util.now().date().isoformat()
    history, changes = coord.battery_chart_history(device.id, record, 180)
    assert history == OLD
    assert changes == [{"day": today, "done": "changed"}]


async def test_only_the_days_the_house_keeps_are_drawn(hass: HomeAssistant):
    """Held to How Much History to Keep, and a change older than that has
    no line."""
    coord, device, record = await _house(hass)
    first = _two_batteries(record)
    history, changes = coord.battery_chart_history(device.id, record, 6)
    assert history == OLD[-2:] + NEW
    assert changes[0]["day"] == first.isoformat()
    history, changes = coord.battery_chart_history(device.id, record, 3)
    assert history == NEW[-3:]
    assert changes == []


async def test_a_battery_never_changed_has_no_line(hass: HomeAssistant):
    coord, device, record = await _house(hass)
    record[DEV_BATTERY_DAILY] = list(NEW)
    set_dates(record, FAMILY_BATTERY, _days(_yesterday(), len(NEW)))
    assert coord.battery_chart_history(device.id, record, 180) == (NEW, [])


@pytest.mark.parametrize("bad", [None, "x", [None, "7", True, float("nan")], {}])
async def test_damaged_levels_never_break_the_page(hass: HomeAssistant, bad):
    coord, device, record = await _house(hass)
    record[DEV_BATTERY_DAILY] = list(NEW)
    set_dates(record, FAMILY_BATTERY, _days(_yesterday(), len(NEW)))
    record[DEV_BATTERY_DAILY_PREVIOUS] = bad
    page = coord.dashboard_device(device.id)["battery"]
    assert page["history"][-len(NEW):] == NEW
