# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_daily_dates.py, Version: 0.33.3 (2026-12-28)

"""The dates of a daily history's entries (rules FRZ-02, STOR-16)."""

from __future__ import annotations

import copy
from datetime import date, datetime, timedelta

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
    undate_wrongly_dated,
)
from custom_components.device_sentinel.model_groups import ModelGroupMixin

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


class _House(ModelGroupMixin):
    """The start's dating step alone, on records given to it."""

    retention_days = 180

    def __init__(self, records: dict, from_0332: bool = False) -> None:
        self.data = {"devices": records}
        self._dated_by_0332 = from_0332
        self.saved = 0

    def _mark_cold_dirty(self) -> None:
        self.saved += 1


def _record(gaps: int, heard: str, **more) -> dict:
    at = datetime.fromisoformat(f"{heard}T17:00:00+00:00").timestamp()
    return {**_silent(gaps, 0, 0), "last_activity": at, "first_observed": "2026-07-11T01:17:48+00:00", **more}


DATED = {DAILY_DATES: {FAMILY_GAP: {"last": "2026-12-27", "count": 5, "skipped": []}}}


@pytest.mark.parametrize("from_0332", [False, True], ids=["not dated yet", "dated by 0.33.2"])
@pytest.mark.parametrize(("aside", "end"), [
    (None, date(2026, 10, 4)), ("2026-09-11", date(2026, 9, 11)),
], ids=["a muted device", "a device set aside"])
def test_histories_that_stopped_before_the_device_did_end_no_later_than_dates_began(freezer, from_0332, aside, end):
    """A muted wall panel last heard ten weeks after its 50 days of gaps
    ended: they were drawn as its last 50 days."""
    freezer.move_to("2026-12-28T17:00:00+00:00")
    record = _record(50, "2026-12-13")
    if aside:
        record["set_aside_since"] = datetime.fromisoformat(f"{aside}T17:00:00+00:00").timestamp()
    if from_0332:
        set_dates(record, FAMILY_GAP, [date(2026, 12, 13) - timedelta(days=i) for i in range(49, -1, -1)])
    house = _House({"panel": record, "other": _record(5, "2026-12-27", **copy.deepcopy(DATED))}, from_0332)
    house._date_silent_histories()
    dates = dates_for(record, FAMILY_GAP, 50, date(2026, 12, 27))
    assert (dates[0], dates[-1], house.saved) == (end - timedelta(days=49), end, 1)
    # Once: nothing is left to date at the next start.
    house._dated_by_0332 = False
    house._date_silent_histories()
    assert house.saved == 1


def test_a_house_whose_histories_have_no_dates_at_all_is_not_held_to_that_day(freezer):
    """It comes from a release that kept none, and ran until now."""
    freezer.move_to("2026-12-28T17:00:00+00:00")
    record = _record(50, "2026-12-13")
    _House({"panel": record})._date_silent_histories()
    assert dates_for(record, FAMILY_GAP, 50, D)[-1] == date(2026, 12, 13)


@pytest.mark.parametrize(("count", "skipped", "first"), [
    (180, [], "2026-05-01"), (50, [["2026-11-01", "2026-11-02"]], "2026-07-11"),
    (50, [], "2026-10-24"), (90, [], "2026-07-11"),
], ids=["trimmed to the days kept", "dated by its folds", "a device added since", "begins before dates did"])
def test_true_dates_are_not_taken_back(count, skipped, first):
    record = {**_record(count, "2026-12-13"), DAILY_DATES: {
        FAMILY_GAP: {"last": "2026-12-13", "count": count, "skipped": skipped}}}
    before = copy.deepcopy(record)
    assert not undate_wrongly_dated(record, date(2026, 12, 13), date.fromisoformat(first), 180)
    assert record == before
