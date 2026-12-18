# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_empty_forecasts.py, Version: 0.32.1 (2026-12-18)

"""Forecasts to empty after a cell's first low (rules BAT-13, BAT-15).

A battery that crosses the threshold the first time may recover over
it, but from then on the forecast runs to empty, and those forecasts
are kept and scored apart. A battery is empty only when its device
stops reporting; a reading of 0% is a sag under load. Every replacement
ends the battery too, at any level.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_BATTERY_EMPTY_TALLY,
    DATA_BATTERY_FORECAST_TALLY,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_DAILY_PREVIOUS,
    DEV_BATTERY_FIRST_LOW,
    DEV_BATTERY_FORECASTS,
    DEV_BATTERY_LOW,
    DEV_BATTERY_REPLACED_AT,
    DEV_BATTERY_SINCE,
    DEV_BATTERY_VALUE,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    FREEZE_CATEGORY_UNAVAILABLE,
)
from custom_components.device_sentinel.battery_forecasts import reopen_zero_closed
from custom_components.device_sentinel.daily_dates import FAMILY_BATTERY_PREVIOUS, set_dates
from custom_components.device_sentinel.normalise import check_records
from custom_components.device_sentinel.report_battery import battery_latched

from .helpers import register_device, registry_settled, setup_coordinator, thresholds
from .test_falling_surfaces import _battery_device

# A real S63 cell carried down: steady, then speeding up.
S63 = [73.5, 74.0, 74.0, 74.0, 74.5, 74.5, 75.0, 74.5, 74.5, 74.5, 74.5, 74.5,
       74.0, 74.0, 74.0, 74.0, 72.5, 73.0, 72.5, 72.5, 72.5, 72.0, 70.5, 70.0,
       68.5, 67.0, 67.5, 67.5, 65.0, 65.5, 65.0, 64.5, 63.0, 61.5, 60.5, 59.5,
       58.0, 57.5, 57.5]


def _yesterday() -> date:
    return dt_util.as_local(dt_util.utcnow() - timedelta(days=1)).date()


def _noon(day: date) -> float:
    """Noon on a house day, as a stored moment."""
    return dt_util.as_utc(datetime.combine(day, time(12), dt_util.get_default_time_zone())).timestamp()


def _row(made: date, near: float, far: float | None, target: float) -> list:
    return [made.isoformat(), 12.0, True, target, near, far, None, None]


async def test_the_first_low_holds_the_target_at_empty(hass: HomeAssistant):
    """Low once, the target is 0 until a new battery goes in; a tired
    cell back above the threshold stays low (rule BAT-03), and a second
    low keeps the first time."""
    device, entity_id = _battery_device(hass, "Door 2nd Bedroom", 25.0)
    coord = await setup_coordinator(hass, {**thresholds(18.0)})
    coord._grace_until = 0.0
    record = coord.data["devices"][device.id]
    assert coord.battery_target(25.0, record) == 18.0

    hass.states.async_set(entity_id, "16", {"device_class": "battery"})
    await hass.async_block_till_done()
    first = record[DEV_BATTERY_FIRST_LOW]
    assert record[DEV_BATTERY_LOW] is True and first

    hass.states.async_set(entity_id, "22", {"device_class": "battery"})
    await hass.async_block_till_done()
    assert record[DEV_BATTERY_LOW] is True, "kept until replaced"
    assert battery_latched(record) and coord.battery_target(22.0, record) == 0.0
    assert coord.battery_until_words({"days": 10, "days_far": 20, "target": 0.0}).startswith("empty in ")

    hass.states.async_set(entity_id, "15", {"device_class": "battery"})
    await hass.async_block_till_done()
    assert record[DEV_BATTERY_FIRST_LOW] == first

    # A new battery, noticed after the low, lifts the latch.
    record[DEV_BATTERY_LOW] = False
    record[DEV_BATTERY_REPLACED_AT] = (dt_util.utcnow() + timedelta(seconds=1)).isoformat()
    assert not battery_latched(record) and coord.battery_target(22.0, record) == 18.0
    assert check_records({device.id: record}) == []


async def _cell(hass: HomeAssistant, series: list[float], key: str = "e1"):
    coord = await setup_coordinator(hass, {**thresholds(15)})
    device, _ = register_device(hass, key, "Back Door")
    await registry_settled(hass)
    record = coord.data["devices"][device.id]
    record[DEV_BATTERY_DAILY] = list(series)
    record[DEV_BATTERY_VALUE] = series[-1]
    return coord, record


async def test_a_latched_cell_above_the_threshold_is_forecast_to_empty(hass: HomeAssistant):
    series = [round(level - 40.0, 1) for level in S63]  # ends at 17.5
    coord, record = await _cell(hass, series)
    record[DEV_BATTERY_FIRST_LOW] = (dt_util.utcnow() - timedelta(days=5)).isoformat()
    coord.battery_forecasts_fold(_yesterday())
    rows = record[DEV_BATTERY_FORECASTS]
    assert len(rows) == 1 and rows[0][3] == 0.0 and rows[0][1] == 17.5
    page = coord._page_battery(record)
    assert page["projection"]["target"] == 0.0
    assert check_records({"e1": record}) == []


async def test_a_reading_of_nought_closes_nothing(hass: HomeAssistant):
    """A battery that reads 0% one day and 10% the next: a sag under
    load, not its end. The forecast stays open, past its far
    end too, until the device stops or the battery is replaced (rule
    BAT-15)."""
    coord, record = await _cell(hass, [5.0] * 26 + [0.0, 10.0, 0.0, 6.0])
    yesterday = _yesterday()
    record[DEV_BATTERY_FORECASTS] = [_row(yesterday - timedelta(days=25), 5, 20, 0.0)]
    coord.battery_forecasts_fold(yesterday)
    row = record[DEV_BATTERY_FORECASTS][0]
    assert row[6] is None and row[7] is None
    assert sum(coord.data[DATA_BATTERY_EMPTY_TALLY].values()) == 0
    view = coord.battery_forecast_view(record)[0]
    assert view["outcome"] is None and view["far"] == 20


async def test_a_device_that_stops_reporting_ends_its_battery(hass: HomeAssistant):
    """Unavailable for two days or more: the battery ended on the day the
    device stopped, scored against each open forecast (rule BAT-15)."""
    coord, record = await _cell(hass, [5.0] * 30)
    yesterday = _yesterday()
    stopped = yesterday - timedelta(days=2)
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_UNAVAILABLE
    record[DEV_FROZEN_SINCE] = _noon(stopped)
    record[DEV_BATTERY_FORECASTS] = [
        _row(stopped - timedelta(days=12), 5, 20, 0.0),
        _row(stopped - timedelta(days=3), 5, 20, 0.0),
        _row(stopped - timedelta(days=30), 5, 20, 0.0),
    ]
    coord.battery_forecasts_fold(yesterday)
    outcomes = [(row[6], row[7]) for row in record[DEV_BATTERY_FORECASTS]]
    assert outcomes == [("inside", stopped.isoformat()), ("earlier", stopped.isoformat()),
                        ("later", stopped.isoformat())]
    tally = coord.data[DATA_BATTERY_EMPTY_TALLY]
    assert (tally["inside"], tally["earlier"], tally["later"]) == (1, 1, 1)
    # Kept apart from the forecasts to the threshold.
    assert coord.data[DATA_BATTERY_FORECAST_TALLY]["inside"] == 0
    assert check_records({"e1": record}) == []


async def test_a_day_unavailable_closes_nothing(hass: HomeAssistant):
    coord, record = await _cell(hass, [5.0] * 30)
    yesterday = _yesterday()
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_UNAVAILABLE
    record[DEV_FROZEN_SINCE] = _noon(yesterday - timedelta(days=1))
    record[DEV_BATTERY_FORECASTS] = [_row(yesterday - timedelta(days=12), 5, 20, 0.0)]
    coord.battery_forecasts_fold(yesterday)
    assert record[DEV_BATTERY_FORECASTS][0][6] is None


async def _replaced(hass: HomeAssistant, silent_days: int):
    """An old cell last heard silent_days before a new one went in, the
    new one heard for the last three days."""
    coord, record = await _cell(hass, [100.0, 100.0, 100.0])
    yesterday = _yesterday()
    rise = yesterday - timedelta(days=2)
    last_heard = rise - timedelta(days=silent_days)
    old = [round(30.0 - 0.5 * day, 1) for day in range(30)]
    record[DEV_BATTERY_DAILY_PREVIOUS] = old
    set_dates(record, FAMILY_BATTERY_PREVIOUS, [last_heard - timedelta(days=29 - i) for i in range(30)])
    record[DEV_BATTERY_REPLACED_AT] = f"{rise.isoformat()}T09:00:00+00:00"
    made = last_heard - timedelta(days=10)
    record[DEV_BATTERY_FORECASTS] = [
        _row(made, 7, 14, 0.0),
        _row(made, 30, 60, 15.0),
    ]
    coord.battery_forecasts_fold(yesterday)
    return coord, record, last_heard


async def test_a_device_silent_before_its_replacement_ran_out_when_last_heard(hass: HomeAssistant):
    coord, record, last_heard = await _replaced(hass, silent_days=4)
    empty, threshold = record[DEV_BATTERY_FORECASTS]
    assert empty[6] == "inside" and empty[7] == last_heard.isoformat()
    # A forecast to the threshold is not judged by the silence: the old
    # cell read 15.5 last, so it was replaced first.
    assert threshold[6] == "replaced" and threshold[7] is None
    assert coord.data[DATA_BATTERY_EMPTY_TALLY]["inside"] == 1
    assert coord.data[DATA_BATTERY_FORECAST_TALLY]["replaced"] == 1


async def test_a_battery_replaced_while_the_device_still_spoke_ends_there(hass: HomeAssistant):
    """Replaced 11 days after a forecast of 7 to 14 days, the device still
    reporting: the battery ended inside the range, counted apart from a
    device that stopped (rule BAT-15)."""
    coord, record, last_heard = await _replaced(hass, silent_days=1)
    row = record[DEV_BATTERY_FORECASTS][0]
    assert row[6] == "inside" and row[7] == (last_heard + timedelta(days=1)).isoformat()
    tally = coord.data[DATA_BATTERY_EMPTY_TALLY]
    assert tally["replaced_inside"] == 1 and tally["inside"] == 0


async def test_a_battery_changed_before_the_range_was_changed_early(hass: HomeAssistant):
    """Every replacement ends its battery, at any level: one put in before
    the near end counts as changed early (rule BAT-15)."""
    coord, record = await _cell(hass, [100.0, 100.0, 100.0])
    yesterday = _yesterday()
    rise = yesterday - timedelta(days=2)
    record[DEV_BATTERY_DAILY_PREVIOUS] = [40.0] * 30
    set_dates(record, FAMILY_BATTERY_PREVIOUS, [rise - timedelta(days=30 - i) for i in range(30)])
    record[DEV_BATTERY_REPLACED_AT] = f"{rise.isoformat()}T09:00:00+00:00"
    record[DEV_BATTERY_FORECASTS] = [_row(rise - timedelta(days=5), 20, 40, 0.0)]
    coord.battery_forecasts_fold(yesterday)
    row = record[DEV_BATTERY_FORECASTS][0]
    assert row[6] == "replaced" and row[7] == rise.isoformat()
    assert coord.data[DATA_BATTERY_EMPTY_TALLY]["replaced"] == 1
    assert coord.battery_forecast_view(record)[0]["outcome"] == "replaced"


def test_rows_a_reading_of_nought_closed_open_again():
    """Once: a forecast to empty closed by a 0% reading on a battery still
    in use goes back to open and out of the tally. A row about an old
    battery, one closed later with no arrival, and a forecast to the
    threshold are left alone (rules BAT-15, STOR-19)."""
    zero = ["2026-12-01", 9.0, False, 0.0, 10.0, 30.0, "earlier", "2026-12-12"]
    inside = ["2026-11-20", 12.0, False, 0.0, 20.0, 30.0, "inside", "2026-12-12"]
    old = ["2026-10-01", 5.0, False, 0.0, 5.0, 20.0, "inside", "2026-10-15"]
    passed = ["2026-09-01", 9.0, False, 0.0, 5.0, 20.0, "later", None]
    threshold = ["2026-12-01", 15.0, False, 10.0, 5.0, 20.0, "earlier", "2026-12-03"]
    data = {
        DATA_BATTERY_EMPTY_TALLY: {"earlier": 24, "inside": 1, "later": 3, "replaced": 0},
        "devices": {"d": {DEV_BATTERY_REPLACED_AT: "2026-10-20T09:00:00+00:00",
                          DEV_BATTERY_FORECASTS: [old, passed, zero, inside, threshold]}},
    }
    assert reopen_zero_closed(data) == 2
    assert zero[6:] == [None, None] and inside[6:] == [None, None]
    assert old[6] == "inside" and passed[6] == "later" and threshold[6] == "earlier"
    assert data[DATA_BATTERY_EMPTY_TALLY] == {"earlier": 23, "inside": 0, "later": 3, "replaced": 0}


async def test_the_load_reopens_once(hass: HomeAssistant, hass_storage):
    from custom_components.device_sentinel.const import (
        BATTERY_ZERO_REOPENED_MARK,
        DATA_BATTERY_ZERO_REOPENED,
        DATA_DEVICES,
        STORAGE_KEY,
    )
    from custom_components.device_sentinel.records import _new_device_record

    from .helpers import setup_entry

    device, _ = register_device(hass, "e9", "Door 2nd Bedroom")
    record = _new_device_record("2026-08-01T00:00:00+00:00", None)
    record[DEV_BATTERY_FORECASTS] = [["2026-12-01", 9.0, False, 0.0, 10.0, 30.0, "earlier", "2026-12-12"]]
    hass_storage[STORAGE_KEY] = {
        "version": 1, "key": STORAGE_KEY,
        "data": {DATA_DEVICES: {device.id: record},
                 DATA_BATTERY_EMPTY_TALLY: {"earlier": 1, "inside": 0, "later": 0, "replaced": 0}},
    }
    coord = (await setup_entry(hass)).runtime_data
    assert coord.data[DATA_DEVICES][device.id][DEV_BATTERY_FORECASTS][0][6] is None
    assert coord.data[DATA_BATTERY_EMPTY_TALLY]["earlier"] == 0
    assert coord.data[DATA_BATTERY_ZERO_REOPENED] == BATTERY_ZERO_REOPENED_MARK


async def test_a_cell_low_before_the_upgrade_gains_its_first_low(hass: HomeAssistant):
    coord, record = await _cell(hass, [12.0] * 30)
    record[DEV_BATTERY_LOW] = True
    record[DEV_BATTERY_SINCE] = "2026-10-01T06:00:00+00:00"
    record[DEV_BATTERY_FIRST_LOW] = None
    coord.battery_forecasts_fold(_yesterday())
    assert record[DEV_BATTERY_FIRST_LOW] == "2026-10-01T06:00:00+00:00"
    record[DEV_BATTERY_LOW] = False
    assert battery_latched(record)


async def test_a_forecast_after_a_replacement_is_about_the_new_cell(hass: HomeAssistant):
    """The new cell's kept history can be shorter than its life; the
    replacement is still dated no later than it was noticed, so a
    forecast made after it is never scored on the old cell's days."""
    coord, record = await _cell(hass, [100.0, 100.0, 100.0])
    yesterday = _yesterday()
    record[DEV_BATTERY_DAILY_PREVIOUS] = [10.0] * 30
    record[DEV_BATTERY_REPLACED_AT] = f"{(yesterday - timedelta(days=20)).isoformat()}T09:00:00+00:00"
    record[DEV_BATTERY_FORECASTS] = [_row(yesterday - timedelta(days=10), 30, 60, 15.0)]
    coord.battery_forecasts_fold(yesterday)
    assert record[DEV_BATTERY_FORECASTS][0][6] is None


async def test_no_forecast_is_written_while_the_device_is_down(hass: HomeAssistant):
    """A device unavailable or frozen gave no reading, and may be the
    battery's end: the fold writes no forecast for it (rule BAT-15)."""
    coord, record = await _cell(hass, [round(level - 40.0, 1) for level in S63])
    yesterday = _yesterday()
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_UNAVAILABLE
    record[DEV_FROZEN_SINCE] = _noon(yesterday)
    coord.battery_forecasts_fold(yesterday)
    assert not record.get(DEV_BATTERY_FORECASTS)
    record[DEV_FROZEN_CATEGORY] = None
    coord.battery_forecasts_fold(yesterday)
    assert len(record[DEV_BATTERY_FORECASTS]) == 1


async def test_batteries_with_problems_says_empty_only_once_the_device_stopped(hass: HomeAssistant):
    """TIME LEFT reads "empty" for a device down two days or more, and a
    reading of 0 from a device still reporting keeps its range (rules
    BAT-13, BAT-15)."""
    from .battery_histories import DOOR_2ND_BEDROOM

    device, entity_id = _battery_device(hass, "Door 2nd Bedroom", 0.0)
    coord = await setup_coordinator(hass, thresholds(10))
    coord._grace_until = 0.0
    record = coord.data["devices"][device.id]
    record[DEV_BATTERY_DAILY] = DOOR_2ND_BEDROOM + [0.0]
    record[DEV_BATTERY_VALUE] = 0.0
    hass.states.async_set(entity_id, "0", {"device_class": "battery", "unit_of_measurement": "%"})
    await hass.async_block_till_done()
    row = next(r for r in coord.battery_trends()["problems"] if r["device_id"] == device.id)
    assert row["stopped"] is False and row["left"] == "empty in about 1 week"
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_UNAVAILABLE
    record[DEV_FROZEN_SINCE] = dt_util.utcnow().timestamp() - 86400
    assert next(r for r in coord.battery_trends()["problems"] if r["device_id"] == device.id)["stopped"] is False
    record[DEV_FROZEN_SINCE] = dt_util.utcnow().timestamp() - 3 * 86400
    row = next(r for r in coord.battery_trends()["problems"] if r["device_id"] == device.id)
    assert row["stopped"] is True and row["words"] == "Below the threshold" and row["swing"] is False


async def test_the_device_page_says_empty_once_the_device_stopped(hass: HomeAssistant):
    """Door 2nd Bedroom's page keeps its range at 0% while it reports, and
    reads empty, with nothing forecast, once its device has been down two
    days (rule BAT-15)."""
    from .battery_histories import DOOR_2ND_BEDROOM

    coord, record = await _cell(hass, DOOR_2ND_BEDROOM + [0.0])
    record[DEV_BATTERY_VALUE] = 0.0
    record[DEV_BATTERY_LOW] = True
    page = coord._page_battery(record)
    assert page["stopped"] is False and page["projection"] and page["left"].startswith("about")
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_UNAVAILABLE
    record[DEV_FROZEN_SINCE] = dt_util.utcnow().timestamp() - 3 * 86400
    page = coord._page_battery(record)
    assert page["stopped"] is True and page["left"] == "empty"
    assert page["projection"] is None and page["sentence"] == ""
    assert page["words"] == "Below the threshold" and page["reading"] == ""

