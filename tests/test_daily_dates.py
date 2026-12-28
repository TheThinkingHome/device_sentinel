# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_daily_dates.py, Version: 0.33.2 (2026-12-28)

"""The dates of a daily history's entries (rules FRZ-02, STOR-16)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from custom_components.device_sentinel.daily_dates import (
    DAILY_DATES,
    FAMILY_BATTERY,
    FAMILY_GAP,
    FAMILY_SIGNAL,
    date_silent_histories,
    dates_for,
    day_appended,
    entry_removed,
    set_dates,
    trimmed_to,
)

D = date(2026, 10, 3)


def _days(*offsets):
    return [D - timedelta(days=o) for o in offsets]


def test_a_block_round_trips_with_its_skipped_days():
    holder = {}
    dates = _days(9, 8, 7, 3, 2, 0)
    set_dates(holder, FAMILY_GAP, dates)
    block = holder[DAILY_DATES][FAMILY_GAP]
    assert block == {"last": "2026-10-03", "count": 6, "skipped": [["2026-09-27", "2026-09-29"], ["2026-10-02", "2026-10-02"]]}
    assert dates_for(holder, FAMILY_GAP, 6, D) == dates


def test_a_history_without_a_block_reads_as_consecutive_days():
    assert dates_for({}, FAMILY_GAP, 3, D) == _days(2, 1, 0)


def test_entries_an_older_release_appended_follow_the_newest_day():
    holder = {}
    set_dates(holder, FAMILY_GAP, _days(4, 3, 2))
    assert dates_for(holder, FAMILY_GAP, 5, D) == _days(4, 3, 2, 1, 0)


def test_a_fold_appends_today_and_records_the_skip():
    holder = {}
    set_dates(holder, FAMILY_GAP, _days(5, 4))
    day_appended(holder, FAMILY_GAP, 2, 3, D, added=True)
    assert dates_for(holder, FAMILY_GAP, 3, D) == _days(5, 4, 0)
    assert holder[DAILY_DATES][FAMILY_GAP]["skipped"] == [["2026-09-30", "2026-10-02"]]


def test_the_first_dated_fold_dates_the_old_entries_consecutively():
    holder = {}
    day_appended(holder, FAMILY_GAP, 4, 5, D, added=True)
    assert dates_for(holder, FAMILY_GAP, 5, D) == _days(4, 3, 2, 1, 0)


def test_a_trim_drops_the_oldest_dates_and_skips_older_than_the_history():
    holder = {}
    set_dates(holder, FAMILY_GAP, _days(20, 19, 10, 2, 1, 0))
    trimmed_to(holder, FAMILY_GAP, 6, 3, D)
    assert dates_for(holder, FAMILY_GAP, 3, D) == _days(2, 1, 0)
    assert holder[DAILY_DATES][FAMILY_GAP]["skipped"] == []


def test_a_removed_entry_leaves_its_day_skipped():
    holder = {}
    set_dates(holder, FAMILY_GAP, _days(3, 2, 1, 0))
    entry_removed(holder, FAMILY_GAP, 4, 1, D)
    assert dates_for(holder, FAMILY_GAP, 3, D) == _days(3, 1, 0)


def test_an_emptied_history_drops_its_block():
    holder = {}
    set_dates(holder, FAMILY_GAP, _days(1, 0))
    trimmed_to(holder, FAMILY_GAP, 2, 0, D)
    assert holder[DAILY_DATES] is None, "the record's key went missing"


@pytest.mark.parametrize("block", [
    "nonsense", {"last": "not a date", "count": 3}, {"last": "2026-10-03", "count": "3"},
    {"last": "2026-10-03", "count": 3, "skipped": [["x", "y"], [1], None, ["2026-10-02", "2026-09-01"]]},
    {"last": "2026-10-03", "count": True},
])
def test_a_damaged_block_never_raises(block):
    holder = {DAILY_DATES: {FAMILY_GAP: block}}
    dates = dates_for(holder, FAMILY_GAP, 3, D)
    assert len(dates) == 3 and dates[-1] == D


def test_a_fold_at_the_limit_adds_today_and_drops_the_oldest():
    # One added and one trimmed leaves the length where it was.
    holder = {}
    set_dates(holder, FAMILY_GAP, _days(3, 2, 1))
    day_appended(holder, FAMILY_GAP, 3, 3, D, added=True)
    assert dates_for(holder, FAMILY_GAP, 3, D) == _days(2, 1, 0)


def test_a_fold_that_adds_nothing_keeps_the_dates():
    holder = {}
    set_dates(holder, FAMILY_GAP, _days(3, 2, 1))
    day_appended(holder, FAMILY_GAP, 3, 3, D, added=False)
    assert dates_for(holder, FAMILY_GAP, 3, D) == _days(3, 2, 1)


def _silent(gaps: int, battery: int, signal: int) -> dict:
    return {
        "daily_max": [60.0] * gaps, "battery_daily_value": [0.0] * battery,
        "signal_daily_count": [500] * signal, "signal_alt": None, DAILY_DATES: None,
    }


def test_a_device_silent_since_before_dates_were_kept_ends_on_the_day_it_was_heard():
    """Its readings of last autumn are not drawn as last month's."""
    record = _silent(73, 78, 42)
    heard, yesterday = date(2026, 9, 21), date(2026, 12, 27)
    assert date_silent_histories(record, heard, yesterday)
    gaps = dates_for(record, FAMILY_GAP, 73, yesterday)
    assert (gaps[0], gaps[-1]) == (date(2026, 7, 11), heard)
    # The battery began with the gaps and was written five days longer.
    battery = dates_for(record, FAMILY_BATTERY, 78, yesterday)
    assert (battery[0], battery[-1]) == (date(2026, 7, 11), date(2026, 9, 26))
    assert dates_for(record, FAMILY_SIGNAL, 42, yesterday)[-1] == heard
    # Once: the next start finds the dates.
    assert not date_silent_histories(record, heard, yesterday)


def test_a_device_heard_yesterday_and_a_dated_history_are_left_alone():
    record = _silent(5, 0, 0)
    assert not date_silent_histories(record, D, D)
    assert record[DAILY_DATES] is None
    set_dates(record, FAMILY_GAP, _days(4, 3, 2, 1, 0))
    assert not date_silent_histories(record, D - timedelta(days=60), D)
    assert dates_for(record, FAMILY_GAP, 5, D) == _days(4, 3, 2, 1, 0)


def test_a_battery_older_than_the_gaps_never_passes_yesterday():
    record = _silent(3, 400, 0)
    assert date_silent_histories(record, D - timedelta(days=30), D)
    assert dates_for(record, FAMILY_BATTERY, 400, D)[-1] == D
