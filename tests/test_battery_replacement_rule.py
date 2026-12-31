# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_replacement_rule.py, Version: 0.33.12 (2026-12-30)

"""A new or charged battery, told from a dip, a sag, a swing or a flip
(rule BAT-06).

The battery level is sampled each moment the device is heard: its own
battery report and every time it speaks. A day's low and high count only
levels heard at two moments or more, so a value held for seconds decides
nothing.

A battery is changed or charged when the day's high and its low since the
rise both climb above the highest high and the highest low of the week
before by half the room left to 100 (a quarter for a rechargeable cell),
never less than 5 points. Every such rise is asked about. Proof counts it
at once: the device announcing itself as it starts up again, a jump in its
voltage, or a return from an outage at a higher level. Under 85% it also
counts after two whole days holding above the old high, unless it is a
small rise that is no new high over six weeks, a rise seen only against
the last two days, or a device of the same model rose the same day.

In each test a day is a list of the levels the device was heard holding,
in order; a level repeated is a level heard at that many moments. Each day
is folded at its own midnight.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DEV_BATTERY_BACK,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_DAILY_PREVIOUS,
    DEV_BATTERY_DAY_COUNTS,
    DEV_BATTERY_DAY_LEVELS,
    DEV_BATTERY_DAY_RANGES,
    DEV_BATTERY_REPLACED_AT,
    DEV_BATTERY_RISE,
    DEV_BATTERY_VALUE,
    DEV_BATTERY_VOLTS_LAST,
    DEV_LAST_ACTIVITY,
)
from custom_components.device_sentinel.detect_battery import (
    battery_day_range,
    note_battery_sample,
    note_battery_volts,
    rise_need,
)

from tests.helpers import setup_coordinator

FIRST = date(2026, 11, 1)


def _record(start: float):
    from custom_components.device_sentinel.records import _new_device_record

    record = _new_device_record("2026-07-11T00:00:00+00:00", None)
    record[DEV_BATTERY_VALUE] = start
    note_battery_sample(record, start)
    return record


def _noon(day: date) -> float:
    return dt_util.start_of_local_day(day).timestamp() + 12 * 3600


def _days(coord, record, days, first: date = FIRST, volts=None):
    """Fold each day at its own midnight; `volts` gives a day's voltages."""
    for index, heard in enumerate(days):
        day = first + timedelta(days=index)
        record[DEV_LAST_ACTIVITY] = _noon(day)
        for level in heard:
            record[DEV_BATTERY_VALUE] = level
            note_battery_sample(record, level)
        for value in (volts or {}).get(index, []):
            record[DEV_BATTERY_VOLTS_LAST] = None
            note_battery_volts(record, value)
        coord._folding_day = day
        try:
            coord._roll_battery(record, "dev-battery")
        finally:
            coord._folding_day = None
    return first + timedelta(days=len(days))


def _held(level: float, moments: int = 6) -> list[float]:
    return [level] * moments


def _week(level: float, days: int = 6) -> list[list[float]]:
    return [_held(level) for _ in range(days)]


# Two whole days at a new cell's level after the day it rose.
TWO = [[100.0] * 6, [100.0] * 6]


async def _run(hass: HomeAssistant, start: float, days, rechargeable: bool = False, volts=None):
    coord = await setup_coordinator(hass)
    if rechargeable:
        coord._rechargeable = lambda _device_id: True
    record = _record(start)
    _days(coord, record, days, volts=volts)
    return coord, record


async def _replaced(hass: HomeAssistant, start: float, days, **kwargs) -> bool:
    _coord, record = await _run(hass, start, days, **kwargs)
    return record[DEV_BATTERY_REPLACED_AT] is not None


def _stage(record) -> str | None:
    rise = record.get(DEV_BATTERY_RISE)
    return rise["stage"] if rise else None


def test_the_rise_needed():
    """Half the room left to 100, a quarter for a rechargeable cell, never
    under five points."""
    assert rise_need(30.0, False) == 35.0
    assert rise_need(80.0, False) == 10.0
    assert rise_need(92.0, False) == 5.0
    assert rise_need(30.0, True) == 17.5
    assert rise_need(96.0, True) == 5.0


# ------------------------------------------------------------ not a new cell


async def test_a_lock_low_warning_held_over_one_midnight(hass: HomeAssistant):
    """A lock near 40% sends its low warning (level 0) one evening; its
    next report, the next morning, reads 40 again."""
    _coord, record = await _run(hass, 40.0, [
        *_week(40.0), _held(40.0, 4) + _held(0.0, 3),
        _held(0.0, 2) + _held(40.0, 5), _held(40.0), _held(40.0),
    ])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_lock_low_warning_held_a_whole_day(hass: HomeAssistant):
    _coord, record = await _run(hass, 40.0, [
        *_week(40.0), _held(40.0, 4) + _held(0.0, 3), _held(0.0),
        _held(0.0, 2) + _held(40.0, 5), _held(40.0), _held(40.0),
    ])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_coin_cell_cold_sag_held_over_one_midnight(hass: HomeAssistant):
    _coord, record = await _run(hass, 100.0, [
        *_week(100.0), _held(100.0, 4) + _held(70.0, 3),
        _held(70.0, 2) + _held(100.0, 5), _held(100.0), _held(100.0),
    ])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_coin_cell_that_swings_once_a_day(hass: HomeAssistant):
    """100 each afternoon, 70 each night; a warm night reads 100 at
    midnight."""
    swing = _held(100.0, 4) + _held(70.0, 3)
    _coord, record = await _run(hass, 70.0, [
        swing, swing, swing, swing, _held(70.0, 2) + _held(100.0, 5), swing, swing,
    ])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_battery_swinging_7_to_12_points(hass: HomeAssistant):
    """A real mmWave sensor's readings over five days, one report each."""
    _coord, record = await _run(hass, 98.0, [
        [98.5, 97.0, 93.5, 98.5, 97.5, 98.5, 95.5, 97.5, 98.0, 97.5],
        [98.5, 93.0, 97.0, 98.0, 93.0, 97.5, 95.5, 98.0, 96.0, 98.0],
        [97.5, 92.5, 96.5, 98.0, 92.0, 97.5, 96.0, 97.5, 86.5],
        [96.5, 92.0, 95.5, 97.0, 96.5],
        [94.0, 91.5, 96.0, 92.0, 95.5],
    ])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_warm_drift_near_full_is_not_a_rise(hass: HomeAssistant):
    """92 to 96: four points, under the five a rise needs."""
    _coord, record = await _run(hass, 92.0, [*_week(92.0), _held(96.0), _held(96.0)])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_warm_drift_in_the_middle_is_not_a_rise(hass: HomeAssistant):
    _coord, record = await _run(hass, 72.0, [
        *_week(72.0), _held(70.0, 3) + _held(75.0, 3), _held(75.0), _held(78.0), _held(80.0),
    ])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_lock_rebounding_after_its_motor_runs(hass: HomeAssistant):
    """A garage lock's high comes back from 88 to 92 after the motor runs:
    a third of the room, short of half."""
    day = _held(88.0, 3) + _held(84.0, 2) + _held(88.0, 3)
    _coord, record = await _run(hass, 88.0, [day] * 6 + [_held(84.0, 3) + _held(92.0, 3) + _held(88.0, 3), day])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_high_that_climbs_while_the_low_does_not_is_no_new_cell(hass: HomeAssistant):
    """A warm afternoon lifts the high by half the room, but the low the
    same day and the whole next day stay where they were."""
    _coord, record = await _run(hass, 40.0, [
        *_week(40.0), _held(40.0, 4) + _held(75.0, 3) + _held(40.0, 3), _held(40.0), _held(40.0),
    ])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_rise_that_falls_back_while_it_holds_is_not_counted(hass: HomeAssistant):
    """60 to 85 must hold two whole days; the next whole day is back at 60,
    so nothing is counted and the question goes."""
    coord, record = await _run(hass, 60.0, [*_week(60.0), _held(60.0, 2) + _held(85.0, 4)])
    assert _stage(record) == "ask"
    _days(coord, record, [_held(60.0)], first=FIRST + timedelta(days=7))
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_a_low_that_dips_back_starts_the_hold_again(hass: HomeAssistant):
    """A day whose low falls back under the old high while its high stays
    above it is no day held: the count starts again and the question stays."""
    coord, record = await _run(hass, 60.0, [*_week(60.0), _held(60.0, 2) + _held(85.0, 4)])
    _days(coord, record, [_held(85.0), _held(85.0, 3) + _held(58.0, 3), _held(85.0)], first=FIRST + timedelta(days=7))
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"
    assert record[DEV_BATTERY_RISE]["held"] == 1
    _days(coord, record, [_held(85.0)], first=FIRST + timedelta(days=10))
    assert record[DEV_BATTERY_REPLACED_AT] is not None


async def test_an_asked_rise_from_88_that_falls_back_is_dropped(hass: HomeAssistant):
    """Asked at 88%; the next whole day reads 88 again: the rise is gone."""
    coord, record = await _run(hass, 88.0, [*_week(88.0), _held(88.0, 2) + _held(100.0, 4)])
    _days(coord, record, [_held(88.0)], first=FIRST + timedelta(days=7))
    assert _stage(record) is None and record[DEV_BATTERY_REPLACED_AT] is None


# ------------------------------------------------------------- a new cell


async def test_a_plain_change(hass: HomeAssistant):
    """30 to 100: asked about at the midnight of the day it rose, and
    counted from that day once it has held two whole days."""
    coord, record = await _run(hass, 31.0, [*_week(31.0), _held(30.0, 2) + _held(100.0, 4)])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"
    assert record[DEV_BATTERY_RISE]["sure"] is True
    _days(coord, record, [_held(100.0)], first=FIRST + timedelta(days=7))
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"
    _days(coord, record, [_held(100.0)], first=FIRST + timedelta(days=8))
    assert record[DEV_BATTERY_REPLACED_AT] is not None and _stage(record) is None
    assert coord._battery_answers()["dev-battery"]["day"] == (FIRST + timedelta(days=6)).isoformat()
    assert coord._battery_answers()["dev-battery"]["waiting"] is False
    assert record[DEV_BATTERY_DAILY] == [100.0, 100.0, 100.0]


async def test_a_change_at_80(hass: HomeAssistant):
    assert await _replaced(hass, 81.0, [*_week(80.0), _held(80.0, 2) + _held(100.0, 4), *TWO])


async def test_a_change_at_84_counts_on_its_own(hass: HomeAssistant):
    assert await _replaced(hass, 84.0, [*_week(84.0), _held(84.0, 2) + _held(100.0, 4), *TWO])


async def test_a_new_battery_reading_85_waits_two_whole_days(hass: HomeAssistant):
    """60 to 85: asked about, then counted from the day it rose once it
    has held two whole days."""
    coord, record = await _run(hass, 60.0, [*_week(60.0), _held(60.0, 2) + _held(85.0, 4)])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"
    _days(coord, record, [_held(85.0)], first=FIRST + timedelta(days=7))
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"
    _days(coord, record, [_held(84.0)], first=FIRST + timedelta(days=8))
    assert record[DEV_BATTERY_REPLACED_AT] is not None and _stage(record) is None
    assert coord._battery_answers()["dev-battery"]["day"] == (FIRST + timedelta(days=6)).isoformat()
    # The day it rose and the two after are the new cell's.
    assert record[DEV_BATTERY_DAILY] == [85.0, 85.0, 84.0]


async def test_a_cell_that_collapsed_then_was_changed_is_asked_about(hass: HomeAssistant):
    """An Aqara coin cell reads 98 by day and 93 on cold nights, falls to
    60 and 40 at two midnights, and the person fits a new cell: against the
    week it rose nothing, against its last two days it rose 60 points."""
    swing = _held(98.0, 4) + _held(93.0, 3)
    _coord, record = await _run(hass, 98.0, [
        swing, swing, swing, swing, _held(93.0, 2) + _held(60.0, 4), _held(60.0, 2) + _held(40.0, 4),
        _held(40.0, 2) + _held(100.0, 4),
    ])
    assert record[DEV_BATTERY_REPLACED_AT] is None
    assert _stage(record) == "ask" and record[DEV_BATTERY_RISE]["days"] == 2


@pytest.mark.parametrize(("warm", "cold", "back", "asked"), [
    (90.0, 80.0, 90.0, False),   # ten points down in the cold, and back
    (97.0, 90.0, 97.0, False),   # a coin cell between two steps
    (90.0, 80.0, 89.0, False),
    (90.0, 66.0, 90.0, False),   # 24 points
    (90.0, 65.0, 90.0, True),    # 25 points is a battery that collapsed
    (98.0, 40.0, 97.0, True),    # and a new one may read less than the old
    (87.0, 74.0, 88.0, True),    # a small fall, then higher than the week: a charge
    (90.0, 80.0, 100.0, True),
])
async def test_a_cold_spell_is_not_a_new_battery(hass: HomeAssistant, warm, cold, back, asked):
    """An outdoor sensor falls for two cold days and comes back to a level
    it had that week when the weather warms (rule BAT-06)."""
    _coord, record = await _run(hass, warm, [*_week(warm, 5), _held(cold), _held(cold), _held(back)])
    assert (_stage(record) == "ask") is asked
    assert record[DEV_BATTERY_REPLACED_AT] is None


async def test_a_collapse_on_the_last_day_is_asked_about(hass: HomeAssistant):
    """Ten points down one day and 25 more the next: the fall is measured to
    the day before the rise, not to the better of the two days."""
    _coord, record = await _run(hass, 100.0, [*_week(100.0, 5), _held(90.0), _held(65.0), _held(100.0)])
    assert _stage(record) == "ask" and record[DEV_BATTERY_RISE]["days"] == 2


async def test_the_decks_own_days(hass: HomeAssistant):
    """The kept lows and highs of an outdoor motion sensor over 33 winter
    days, none of them a battery change."""
    days = [
        (87, 92), (92, 92), (92, 92), (92, 92), (92, 92), (92, 92), (92, 92), (85, 92), (92, 92), (92, 92), (89, 92),
        (89, 93), (93, 93), (85, 93), (90, 93), (90, 93), (86, 90), (85, 90), (82, 85), (82, 82), (82, 90), (81, 87),
        (81, 90), (90, 90), (90, 90), (90, 90), (87, 87), (84, 84), (80, 80), (80, 80), (90, 90), (90, 90), (90, 90),
    ]
    coord, record = await _run(hass, 92.0, [])
    for number in range(len(days)):
        low, high = days[number]
        _days(coord, record, [_held(float(high), 3) + _held(float(low), 3)], first=FIRST + timedelta(days=number))
        assert _stage(record) != "ask", number


async def test_a_three_level_cell_changed_after_two_days_at_10(hass: HomeAssistant):
    """A Tuya cell that reports 100, 50 or 10, changed after a week at 10."""
    assert await _replaced(hass, 10.0, [*_week(10.0), _held(10.0, 2) + _held(100.0, 4), *TWO])


async def test_one_stray_low_on_the_new_cell_does_not_lose_the_change(hass: HomeAssistant):
    """A reconnect reads 0 for one moment after the change: that day's low
    cannot show the rise, so the next whole day's low decides, and the
    change is dated the day it rose."""
    coord, record = await _run(hass, 31.0, [
        *_week(31.0), _held(30.0, 2) + _held(100.0, 3) + [0.0] + _held(100.0, 3), _held(100.0), _held(100.0),
    ])
    assert record[DEV_BATTERY_REPLACED_AT] is not None
    assert coord._battery_answers()["dev-battery"]["day"] == (FIRST + timedelta(days=6)).isoformat()


async def test_one_stray_high_the_day_before_does_not_hide_the_change(hass: HomeAssistant):
    assert await _replaced(hass, 31.0, [
        *_week(31.0, 5), _held(30.0, 3) + [100.0] + _held(30.0, 2), _held(30.0, 2) + _held(100.0, 4), *TWO,
    ])


async def test_a_change_late_in_the_day_is_dated_the_next_day(hass: HomeAssistant):
    """Changed at 23:55: the new cell was heard at one moment only that
    day, which decides nothing, so the change shows the next day and is
    dated then."""
    coord, record = await _run(hass, 31.0, [*_week(31.0), _held(30.0, 6) + [100.0]])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None
    _days(coord, record, [_held(100.0), *TWO], first=FIRST + timedelta(days=7))
    assert record[DEV_BATTERY_REPLACED_AT] is not None
    assert coord._battery_answers()["dev-battery"]["day"] == (FIRST + timedelta(days=7)).isoformat()


async def test_a_confirmed_change_keeps_the_old_history(hass: HomeAssistant):
    coord, record = await _run(hass, 31.0, [*_week(31.0, 3), _held(30.0, 2) + _held(100.0, 4), *TWO])
    assert record[DEV_BATTERY_DAILY] == [100.0, 100.0, 100.0]
    assert record[DEV_BATTERY_DAILY_PREVIOUS] == [31.0, 31.0, 31.0]


async def test_a_second_change_needs_three_days_of_the_new_cell(hass: HomeAssistant):
    """Right after a change the new cell has no week of its own yet: the
    old cell's days are never read against it."""
    coord, record = await _run(hass, 31.0, [*_week(31.0), _held(30.0, 2) + _held(100.0, 4), *TWO])
    first_stamp = record[DEV_BATTERY_REPLACED_AT]
    assert first_stamp is not None
    _days(coord, record, [_held(100.0), _held(100.0)], first=FIRST + timedelta(days=9))
    assert record[DEV_BATTERY_REPLACED_AT] == first_stamp and _stage(record) is None


# ------------------------------------------------------ rechargeable cells


async def test_a_partial_charge_counts_at_a_quarter_of_the_room(hass: HomeAssistant):
    """A rechargeable cell at 30% charged to 50%: 20 points, over a
    quarter of the room (17.5), held two days."""
    coord, record = await _run(hass, 30.0, [*_week(30.0), _held(30.0, 2) + _held(50.0, 4), _held(50.0), _held(49.0)],
                               rechargeable=True)
    assert record[DEV_BATTERY_REPLACED_AT] is not None


async def test_the_same_rise_on_a_replaceable_cell_is_not_counted(hass: HomeAssistant):
    _coord, record = await _run(hass, 30.0, [*_week(30.0), _held(30.0, 2) + _held(50.0, 4), _held(50.0), _held(49.0)])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


# ------------------------------------------------------ what is asked


async def test_a_change_at_88_is_asked_about(hass: HomeAssistant):
    _coord, record = await _run(hass, 88.0, [*_week(88.0), _held(88.0, 2) + _held(100.0, 4)])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"
    rise = record[DEV_BATTERY_RISE]
    assert (rise["from"], rise["high"], rise["low"], rise["days"]) == (88.0, 100.0, 100.0, 7)


async def test_walters_lock_93_to_100_is_asked_about(hass: HomeAssistant):
    """The lock changed at 93% that the first rule missed."""
    _coord, record = await _run(hass, 93.0, [*_week(93.0), _held(93.0, 2) + _held(100.0, 4)])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"


async def test_a_coin_cell_flipping_back_to_an_old_high_is_asked_about(hass: HomeAssistant):
    """A coin cell flips between 90 and 97 as its voltage moves a tenth of a
    volt: after a week at 90, a day at 97 is no new high over six weeks."""
    _coord, record = await _run(hass, 97.0, [*_week(97.0, 3), *_week(90.0, 7), _held(97.0)])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"


async def test_a_small_rise_below_85_that_is_no_new_high_is_asked_about(hass: HomeAssistant):
    """75 for three days, 60 for a week, back to 81: 21 points is over half
    the room from 60 (20), but 81 is no new high over six weeks."""
    _coord, record = await _run(hass, 75.0, [*_week(81.0, 3), *_week(60.0, 7), _held(60.0, 2) + _held(81.0, 4)])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"


async def test_an_open_question_stays_and_its_low_follows_the_days(hass: HomeAssistant):
    coord, record = await _run(hass, 88.0, [*_week(88.0), _held(88.0, 2) + _held(100.0, 4)])
    _days(coord, record, [_held(100.0, 3) + _held(97.0, 3), _held(99.0)], first=FIRST + timedelta(days=7))
    assert _stage(record) == "ask" and record[DEV_BATTERY_RISE]["low"] == 97.0
    assert record[DEV_BATTERY_REPLACED_AT] is None


# ------------------------------------------------------------- proof


async def test_a_jump_in_voltage_the_next_whole_day_is_proof(hass: HomeAssistant):
    """Asked at 88%; the next whole day's lowest voltage stands 0.2 V over
    the week's highest: counted from the day it rose."""
    volts = {i: [2.95, 2.98] for i in range(6)}
    volts[6] = [2.95, 3.15]
    volts[7] = [3.15, 3.2]
    coord, record = await _run(hass, 88.0, [*_week(88.0), _held(88.0, 2) + _held(100.0, 4), _held(100.0)], volts=volts)
    assert record[DEV_BATTERY_REPLACED_AT] is not None and _stage(record) is None
    assert coord._battery_answers()["dev-battery"]["day"] == (FIRST + timedelta(days=6)).isoformat()


async def test_a_voltage_that_does_not_clear_the_week_is_no_proof(hass: HomeAssistant):
    volts = {i: [2.95, 3.05] for i in range(6)}
    volts[6] = [2.95, 3.05]
    volts[7] = [3.0, 3.1]
    _coord, record = await _run(hass, 88.0, [*_week(88.0), _held(88.0, 2) + _held(100.0, 4), _held(100.0)], volts=volts)
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"


async def test_back_from_an_outage_at_a_higher_level_is_proof(hass: HomeAssistant):
    coord, record = await _run(hass, 88.0, [*_week(88.0)])
    coord.note_battery_back("dev-battery", record, 100.0)
    assert _stage(record) == "proven"
    _days(coord, record, [_held(100.0)], first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is not None


async def test_back_from_an_outage_at_the_same_level_is_no_proof(hass: HomeAssistant):
    coord, record = await _run(hass, 88.0, [*_week(88.0)])
    coord.note_battery_back("dev-battery", record, 90.0)
    assert _stage(record) is None


async def test_back_from_an_outage_answers_an_open_question(hass: HomeAssistant):
    coord, record = await _run(hass, 88.0, [*_week(88.0), _held(88.0, 2) + _held(100.0, 4)])
    assert _stage(record) == "ask"
    coord.note_battery_back("dev-battery", record, 100.0)
    assert _stage(record) == "proven"
    _days(coord, record, [_held(100.0)], first=FIRST + timedelta(days=7))
    assert record[DEV_BATTERY_REPLACED_AT] is not None
    assert coord._battery_answers()["dev-battery"]["day"] == (FIRST + timedelta(days=6)).isoformat()


async def _back(hass, before=20.0):
    """A battery sensor that goes away as its device does and comes back
    later. The week before, it held
    `before`. Returns the coordinator, the record and the device's id."""
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    source = MockConfigEntry(domain="zha", title="ZHA")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("zha", "r")}, name="Motion R")
    reg = er.async_get(hass)
    motion = reg.async_get_or_create("binary_sensor", "zha", "r_m", device_id=device.id, config_entry=source).entity_id
    battery = reg.async_get_or_create(
        "sensor", "zha", "r_b", device_id=device.id, config_entry=source,
        original_device_class="battery", unit_of_measurement="%").entity_id
    hass.states.async_set(motion, "off")
    hass.states.async_set(battery, str(before))
    coord = await setup_coordinator(hass)
    coord._grace_until = 0.0
    record = coord.data[DATA_DEVICES][device.id]
    first = dt_util.now().date() - timedelta(days=6)
    for index in range(6):
        day = first + timedelta(days=index)
        record[DEV_LAST_ACTIVITY] = _noon(day)
        for level in _held(before):
            record[DEV_BATTERY_VALUE] = level
            note_battery_sample(record, level)
        coord._folding_day = day
        try:
            coord._roll_battery(record, device.id)
        finally:
            coord._folding_day = None
    hass.states.async_set(motion, "unavailable")
    hass.states.async_set(battery, "unavailable")
    await hass.async_block_till_done()
    return coord, record, device.id, motion, battery


async def _comes_back(hass, freezer, ids, readings):
    """Each (seconds waited, level) after the device is heard again."""
    motion, battery = ids
    first = True
    for wait, level in readings:
        freezer.tick(wait)
        hass.states.async_set(battery, str(level), force_update=True)
        if first:
            hass.states.async_set(motion, "off")
            first = False
        await hass.async_block_till_done()


@pytest.mark.parametrize("readings", [
    [(30, 100.0)],
    # ZHA hands back the old level, then the new one seconds later.
    [(30, 20.0), (10, 100.0)],
    [(30, 20.0), (0, 50.0), (10, 100.0)],
    [(30, 20.0), (3600, 100.0)],
    [(30, 20.0), (3600, 21.0), (599, 100.0)],
])
async def test_the_old_level_first_does_not_hide_a_new_battery(hass: HomeAssistant, freezer, readings):
    """A device back from an outage with a new battery: proven whichever
    level came first, so nothing is asked (rule BAT-06)."""
    coord, record, device_id, *ids = await _back(hass)
    await _comes_back(hass, freezer, ids, readings)
    assert _stage(record) == "proven"
    assert coord.battery_question(device_id) is None
    assert not record[DEV_BATTERY_BACK]


@pytest.mark.parametrize("readings", [
    [(30, 20.0), (10, 22.0)],
    # Ten minutes after the first new level, the look is over.
    [(30, 20.0), (10, 21.0), (601, 100.0)],
    # And a day after the return, whatever came.
    [(30, 20.0), (86401, 100.0)],
])
async def test_a_level_long_after_the_return_is_no_proof(hass: HomeAssistant, freezer, readings):
    _coord, record, _device_id, *ids = await _back(hass)
    await _comes_back(hass, freezer, ids, readings)
    assert _stage(record) != "proven"


async def test_a_second_outage_opens_the_look_again(hass: HomeAssistant, freezer):
    _coord, record, _device_id, *ids = await _back(hass)
    await _comes_back(hass, freezer, ids, [(30, 21.0), (700, 22.0)])
    assert _stage(record) is None and not record[DEV_BATTERY_BACK]
    for entity in ids:
        hass.states.async_set(entity, "unavailable")
    await hass.async_block_till_done()
    await _comes_back(hass, freezer, ids, [(30, 22.0), (10, 100.0)])
    assert _stage(record) == "proven"


async def test_a_restart_inside_the_look_starts_it_again(hass: HomeAssistant, freezer):
    """Only the flag is stored; the times start again from it."""
    coord, record, _device_id, *ids = await _back(hass)
    await _comes_back(hass, freezer, ids, [(30, 20.0)])
    assert record[DEV_BATTERY_BACK] is True
    coord._battery_back_looks.clear()
    await _comes_back(hass, freezer, ids, [(600, 100.0)])
    assert _stage(record) == "proven"


# --------------------------------------------- the device starting up again


def _joined(record, day: date, hour: int = 12) -> None:
    from custom_components.device_sentinel.const import DEV_BATTERY_JOINED

    record[DEV_BATTERY_JOINED] = dt_util.start_of_local_day(day).timestamp() + hour * 3600


async def test_an_announce_the_day_it_rose_counts_at_once(hass: HomeAssistant):
    """The battery was out and the device started up again, then rose 30 to
    100: counted at that midnight, never asked about."""
    coord = await setup_coordinator(hass)
    record = _record(31.0)
    _days(coord, record, _week(31.0))
    _joined(record, FIRST + timedelta(days=6), 10)
    _days(coord, record, [_held(30.0, 2) + _held(100.0, 4)], first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is not None and _stage(record) is None
    assert coord._battery_answers()["dev-battery"]["day"] == (FIRST + timedelta(days=6)).isoformat()


async def test_an_announce_counts_a_rise_from_88_too(hass: HomeAssistant):
    """From 85% up holding never counts, but a device that started up again
    is proof at any level."""
    coord = await setup_coordinator(hass)
    record = _record(88.0)
    _days(coord, record, _week(88.0))
    _joined(record, FIRST + timedelta(days=6))
    _days(coord, record, [_held(88.0, 2) + _held(100.0, 4)], first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is not None and _stage(record) is None


async def test_an_announce_late_the_night_before_counts(hass: HomeAssistant):
    """Changed just before midnight: the device announced itself the day
    before the rise shows."""
    coord = await setup_coordinator(hass)
    record = _record(88.0)
    _days(coord, record, _week(88.0))
    _joined(record, FIRST + timedelta(days=5), 23)
    _days(coord, record, [_held(88.0, 2) + _held(100.0, 4)], first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is not None


async def test_an_older_announce_is_no_proof(hass: HomeAssistant):
    """An announce two days before the rise belongs to something else."""
    coord = await setup_coordinator(hass)
    record = _record(88.0)
    _days(coord, record, _week(88.0))
    _joined(record, FIRST + timedelta(days=4))
    _days(coord, record, [_held(88.0, 2) + _held(100.0, 4)], first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"


async def test_an_announce_with_no_rise_counts_nothing(hass: HomeAssistant):
    """The same battery put back, or a device rejoining after a power cut:
    the level does not rise, so nothing is counted or asked."""
    coord = await setup_coordinator(hass)
    record = _record(81.0)
    _days(coord, record, _week(81.0))
    coord.note_battery_joined("dev-battery", record)
    _days(coord, record, [_held(79.0), _held(79.0), _held(79.0)], first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) is None


async def test_an_announce_answers_an_open_question(hass: HomeAssistant):
    """Asked at 88%; the device then starts up again: the question goes at
    once and the change is counted from the day it rose."""
    coord, record = await _run(hass, 88.0, [*_week(88.0), _held(88.0, 2) + _held(100.0, 4)])
    assert _stage(record) == "ask"
    coord.note_battery_joined("dev-battery", record)
    assert _stage(record) == "proven"
    assert coord.battery_question("dev-battery") is None
    _days(coord, record, [_held(100.0)], first=FIRST + timedelta(days=7))
    assert record[DEV_BATTERY_REPLACED_AT] is not None
    assert coord._battery_answers()["dev-battery"]["day"] == (FIRST + timedelta(days=6)).isoformat()


async def test_a_bridge_announce_reaches_the_battery_whatever_the_pairing(hass: HomeAssistant):
    """Through the Zigbee2MQTT bridge reader, with pairing closed: the
    device's announce is kept against the right device only."""
    import json
    from types import SimpleNamespace

    from custom_components.device_sentinel.const import DEV_BATTERY_JOINED, STACK_Z2M
    from custom_components.device_sentinel.stack_z2m import Z2MBridgeReader

    from tests.helpers import register_device

    left, _ = register_device(hass, "left", "Window Dining Room Left")
    right, _ = register_device(hass, "right", "Window Dining Room Right")
    coord = await setup_coordinator(hass)
    for device, ieee in ((left, "0x00000000000000a1"), (right, "0x00000000000000a2")):
        coord._watched[device.id] = "mqtt"
        coord._stack_keys[device.id] = (STACK_Z2M, ieee)
    reader = Z2MBridgeReader(coord.hass)
    reader.set_announce_recorder(coord._record_announced)
    coord._bridge_readers[STACK_Z2M] = reader
    assert not reader.pairing_active_within(300, dt_util.utcnow().timestamp())
    payload = json.dumps({"type": "device_announce", "data": {"ieee_address": "0x00000000000000a1"}})
    try:
        reader._on_event(SimpleNamespace(payload=payload, topic="zigbee2mqtt/bridge/event"))
    finally:
        del coord._bridge_readers[STACK_Z2M]
    devices = coord.data[DATA_DEVICES]
    assert devices[left.id][DEV_BATTERY_JOINED] is not None
    assert devices[right.id][DEV_BATTERY_JOINED] is None


# --------------------------------------------------- an update the same day


def _updated(record, day: date) -> None:
    from custom_components.device_sentinel.const import DEV_FIRMWARE_HISTORY

    record[DEV_FIRMWARE_HISTORY] = [["1.00.69", 1790350744.0], ["1.00.70", _noon(day)]]


async def test_a_firmware_update_the_day_it_rose_is_not_counted_by_holding(hass: HomeAssistant):
    """New firmware that works the level out differently lifts it: the rise
    holds, but it is asked about, never counted on its own."""
    coord = await setup_coordinator(hass)
    record = _record(60.0)
    _days(coord, record, _week(60.0))
    _updated(record, FIRST + timedelta(days=6))
    _days(coord, record, [_held(60.0, 2) + _held(85.0, 4), _held(85.0), _held(85.0), _held(85.0)],
          first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"


async def test_an_announce_after_a_firmware_update_is_no_proof(hass: HomeAssistant):
    """A device updated over the air restarts and announces itself: with
    the update that day, the announce proves nothing."""
    coord = await setup_coordinator(hass)
    record = _record(88.0)
    _days(coord, record, _week(88.0))
    _updated(record, FIRST + timedelta(days=6))
    _joined(record, FIRST + timedelta(days=6), 14)
    _days(coord, record, [_held(88.0, 2) + _held(100.0, 4)], first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"


async def test_an_older_firmware_update_changes_nothing(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    record = _record(88.0)
    _days(coord, record, _week(88.0))
    _updated(record, FIRST + timedelta(days=3))
    _joined(record, FIRST + timedelta(days=6), 14)
    _days(coord, record, [_held(88.0, 2) + _held(100.0, 4)], first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is not None


async def test_an_announce_answering_a_question_after_an_update_brings_it_back(hass: HomeAssistant):
    """Asked at 88%; the firmware is updated and the device announces
    itself: the question goes for the moment and comes back at midnight."""
    coord, record = await _run(hass, 88.0, [*_week(88.0), _held(88.0, 2) + _held(100.0, 4)])
    _updated(record, FIRST + timedelta(days=7))
    coord.note_battery_joined("dev-battery", record)
    assert _stage(record) == "proven"
    _days(coord, record, [_held(100.0)], first=FIRST + timedelta(days=7))
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"


@pytest.mark.parametrize(("changed", "counted"), [(6, False), (5, False), (2, True), (None, True)])
async def test_a_zigbee2mqtt_update_the_day_it_rose_is_not_counted_by_holding(hass: HomeAssistant, changed, counted):
    """Zigbee2MQTT updated the day of the rise or the day before: holding
    counts nothing. An update days earlier, or none, changes nothing."""
    coord = await setup_coordinator(hass)
    when = None if changed is None else _noon(FIRST + timedelta(days=changed))
    coord.bridge_version_changed_at = lambda _device_id: when
    record = _record(60.0)
    _days(coord, record, [*_week(60.0), _held(60.0, 2) + _held(85.0, 4), _held(85.0), _held(85.0)])
    assert (record[DEV_BATTERY_REPLACED_AT] is not None) is counted


async def test_the_bridge_version_and_its_change_are_kept(hass: HomeAssistant):
    """Through the Zigbee2MQTT bridge reader: the first version heard is no
    change; a new one is, and when it came is kept for the device's
    bridge; the same version again changes nothing."""
    import json
    from types import SimpleNamespace

    from custom_components.device_sentinel.const import DATA_BRIDGE_SEEN, STACK_Z2M
    from custom_components.device_sentinel.stack_z2m import Z2MBridgeReader

    from tests.helpers import register_device

    device, _ = register_device(hass, "temp", "Temperature Laundry")
    coord = await setup_coordinator(hass)
    coord._watched[device.id] = "mqtt"
    coord._stack_keys[device.id] = (STACK_Z2M, "0x00000000000000c1")
    reader = Z2MBridgeReader(coord.hass)
    reader.set_version_recorder(coord._record_bridge_version)
    coord._bridge_readers[STACK_Z2M] = reader

    def info(version):
        reader._on_info(SimpleNamespace(payload=json.dumps({"version": version}), topic="zigbee2mqtt/bridge/info"))

    try:
        info("2.7.1")
        assert coord.data[DATA_BRIDGE_SEEN][STACK_Z2M]["version"] == "2.7.1"
        assert coord.bridge_version_changed_at(device.id) is None
        info("2.7.2")
        changed = coord.bridge_version_changed_at(device.id)
        assert changed is not None
        info("2.7.2")
        assert coord.bridge_version_changed_at(device.id) == changed
    finally:
        del coord._bridge_readers[STACK_Z2M]


# ------------------------------------------------- devices of the same model


def _other_rise(day: date) -> dict:
    return {"day": day.isoformat(), "from": 60.0, "low_from": 60.0, "need": 20.0, "high": 85.0, "low": 85.0,
            "at": None, "stage": "ask", "held": 0, "volts_from": None, "days": 7, "sure": True}


@pytest.mark.parametrize(("other_key", "counted"), [("maker|model", False), ("maker|other", True)])
async def test_a_model_that_rose_together_is_not_counted_by_holding(hass: HomeAssistant, other_key, counted):
    """A bridge or firmware that changes how the level is worked out lifts
    every device of the model on the same day: holding counts none of
    them, and the question stays. A device of another model rising the
    same day changes nothing."""
    coord = await setup_coordinator(hass)
    keys = {"dev-battery": "maker|model", "dev-other": other_key}
    coord._power_key = keys.get
    other = _record(60.0)
    other[DEV_BATTERY_RISE] = _other_rise(FIRST + timedelta(days=6))
    coord.data[DATA_DEVICES]["dev-other"] = other
    record = _record(60.0)
    _days(coord, record, [*_week(60.0), _held(60.0, 2) + _held(85.0, 4), _held(85.0), _held(85.0)])
    assert (record[DEV_BATTERY_REPLACED_AT] is not None) is counted
    if not counted:
        assert _stage(record) == "ask"


async def test_a_model_already_counted_that_day_holds_the_next_back(hass: HomeAssistant):
    """The first device of the model counted the same day leaves its day in
    the answers: the second waits for proof or a person."""
    coord = await setup_coordinator(hass)
    coord._power_key = lambda _device_id: "maker|model"
    coord._battery_answers()["dev-other"] = {"day": (FIRST + timedelta(days=6)).isoformat(), "waiting": False}
    coord.data[DATA_DEVICES]["dev-other"] = _record(60.0)
    record = _record(60.0)
    _days(coord, record, [*_week(60.0), _held(60.0, 2) + _held(85.0, 4), _held(85.0), _held(85.0)])
    assert record[DEV_BATTERY_REPLACED_AT] is None and _stage(record) == "ask"


# --------------------------------------------------- an older release's state


@pytest.mark.parametrize("pending", [30.0, None])
async def test_the_older_releases_candidate_is_set_aside(hass: HomeAssistant, pending):
    from custom_components.device_sentinel.const import DEV_BATTERY_PENDING_HIGH, DEV_BATTERY_REPLACED_PENDING

    coord = await setup_coordinator(hass)
    record = _record(31.0)
    record[DEV_BATTERY_REPLACED_PENDING] = pending
    record[DEV_BATTERY_PENDING_HIGH] = pending
    _days(coord, record, [_held(31.0)])
    assert record[DEV_BATTERY_REPLACED_PENDING] is None and record[DEV_BATTERY_PENDING_HIGH] is None


# --------------------------------------------------------------- the day


async def test_a_value_heard_once_decides_nothing(hass: HomeAssistant):
    record = _record(60.0)
    for level in (60.0, 60.0, 0.0, 60.0, 61.0, 61.0):
        record[DEV_BATTERY_VALUE] = level
        note_battery_sample(record, level)
    assert battery_day_range(record) == (60.0, 61.0)


async def test_the_day_starts_with_the_level_held(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    record = _record(55.0)
    _days(coord, record, [_held(55.0)])
    assert record[DEV_BATTERY_DAY_LEVELS] == [55.0]
    assert record[DEV_BATTERY_DAY_COUNTS] == [1]
    assert [row[1:3] for row in record[DEV_BATTERY_DAY_RANGES]] == [[55.0, 55.0]]


async def test_each_moment_the_device_speaks_is_a_sample(hass: HomeAssistant, freezer):
    """Through the state machine: a battery report, then the device's
    other entity speaking, each counts the level it holds."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from tests.test_battery import _battery_device

    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 80, percentage=True, binary=False)
    eids["plain"] = er.async_get(hass).async_get_or_create(
        "sensor", "test", "bat80_motion", device_id=device.id, config_entry=source,
    ).entity_id
    coord = await setup_coordinator(hass)
    coord._grace_until = 0.0
    hass.states.async_set(eids["pct"], "71")
    await hass.async_block_till_done()
    record = coord.data[DATA_DEVICES][device.id]
    before = dict(zip(record[DEV_BATTERY_DAY_LEVELS], record[DEV_BATTERY_DAY_COUNTS], strict=True))
    assert before.get(71.0, 0) >= 1
    # Within the minute of the battery's own report: the same moment.
    hass.states.async_set(eids["plain"], "a")
    await hass.async_block_till_done()
    same = dict(zip(record[DEV_BATTERY_DAY_LEVELS], record[DEV_BATTERY_DAY_COUNTS], strict=True))
    assert same[71.0] == before[71.0]
    # Each later minute the device speaks is another moment.
    for value in ("b", "c"):
        freezer.tick(61)
        hass.states.async_set(eids["plain"], value)
        await hass.async_block_till_done()
    after = dict(zip(record[DEV_BATTERY_DAY_LEVELS], record[DEV_BATTERY_DAY_COUNTS], strict=True))
    assert after[71.0] == before[71.0] + 2


# ------------------------------------------------------- a damaged rise


GOOD_RISE = {"day": "2026-12-19", "from": 88.0, "low_from": 86.0, "need": 6.0, "high": 100.0, "low": 99.0,
             "at": 1797700000.0, "stage": "ask", "held": 0, "volts_from": 3.0, "days": 7,
             "sure": False}


@pytest.mark.parametrize("bad", [
    {"stage": "maybe"}, {"held": 3}, {"held": True}, {"day": "yesterday"}, {"high": 101.0}, {"from": "88"},
    {"days": 3}, {"at": "noon"}, {"volts_from": -1.0}, {"extra": 1}, {"sure": 1}, {"stage": "hold"},
])
def test_a_damaged_rise_is_refused_by_the_storage_check(bad):
    from custom_components.device_sentinel.normalise import battery_rise_ok, check_records
    from custom_components.device_sentinel.records import _new_device_record

    assert battery_rise_ok(GOOD_RISE)
    rise = {**GOOD_RISE, **bad}
    assert not battery_rise_ok(rise)
    record = _new_device_record("2026-07-11T00:00:00+00:00", None)
    record[DEV_BATTERY_RISE] = rise
    assert any(field == DEV_BATTERY_RISE for _d, field, _why in check_records({"dev": record}))


def test_a_rise_missing_a_key_is_refused():
    from custom_components.device_sentinel.normalise import battery_rise_ok

    for key in GOOD_RISE:
        assert not battery_rise_ok({k: v for k, v in GOOD_RISE.items() if k != key}), key


async def test_a_damaged_rise_is_read_as_none_and_the_days_go_on(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    record = _record(31.0)
    _days(coord, record, _week(31.0))
    record[DEV_BATTERY_RISE] = {"stage": "ask"}
    _days(coord, record, [_held(30.0, 2) + _held(100.0, 4), *TWO], first=FIRST + timedelta(days=6))
    assert record[DEV_BATTERY_REPLACED_AT] is not None
