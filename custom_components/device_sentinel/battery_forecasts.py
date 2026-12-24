# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: battery_forecasts.py, Version: 0.32.9 (2026-12-24)

"""Each battery forecast kept, and scored when the battery gets there.

A forecast can only be checked against the day a battery really runs
down, so each one is recorded at the fold and scored later (rule BAT-15).

At each midnight, each battery Device Sentinel judges falling or
accelerating, at or under three times the low threshold, and gives a
time left from its six-week range, gains one row on its record: the day, its level, whether it was accelerating, the
level the time left runs to (the threshold) and the range in days.
When the battery reaches that level, each of its open rows is scored:
inside the range, earlier than its near end, or later than its far
end. A row whose far end has passed with the battery still above is
later at once. A battery replaced before it got there leaves its rows
scored as replaced, which says nothing about the forecast. Every
scored row also counts once in a tally for the house that never
expires, so months of evidence outlive the History setting.

A cell judged low gets forecasts to empty, from its first low until a
new battery goes in. A battery is empty only when its device stops
reporting: a reading of 0 is a sag under load, and closes nothing. So a
forecast to empty closes when the device has been unavailable or frozen
for at least FORECAST_SILENT_DAYS, or went silent that long before its
battery was replaced, on the day it was last heard; or when the battery
is replaced while still reporting, on that day, which ends the battery
at any level. A replacement before the near end was changed early;
inside or after the range it is counted apart from a device that
stopped. A forecast to empty stays open past its far end until one of
those comes. Forecasts to empty are counted in a tally of their own
(rules BAT-13, BAT-15).

Nothing here changes how a battery is judged. The tallies are there to
set the width of the range later.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .daily_dates import FAMILY_BATTERY_PREVIOUS, dates_for
from .report_battery import battery_calendar
from .const import (
    DATA_BATTERY_EMPTY_TALLY,
    DATA_BATTERY_FORECAST_TALLY,
    DATA_DEVICES,
    DEV_BATTERY_DAILY_PREVIOUS,
    DEV_BATTERY_FIRST_LOW,
    DEV_BATTERY_FORECASTS,
    DEV_BATTERY_LOW,
    DEV_BATTERY_REPLACED_AT,
    DEV_BATTERY_SINCE,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    EMPTY_TALLY_COUNTS,
    FORECAST_EARLIER,
    FORECAST_INSIDE,
    FORECAST_KEEP_ROWS,
    FORECAST_LATER,
    FORECAST_OUTCOMES,
    FORECAST_REPLACED,
    FORECAST_REPLACED_INSIDE,
    FORECAST_REPLACED_LATER,
    FORECAST_SILENT_DAYS,
    FREEZE_CATEGORY_FROZEN,
    FREEZE_CATEGORY_UNAVAILABLE,
    READING_ACCELERATING,
)

# The fields of a row, in order. A list rather than a mapping, as the
# firmware history is, so a record carries no field names per row.
ROW_DAY, ROW_LEVEL, ROW_ACCELERATING, ROW_TARGET, ROW_NEAR, ROW_FAR, ROW_OUTCOME, ROW_ARRIVED = range(8)


def _day(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _first_low_stands(record: dict[str, Any]) -> bool:
    """Whether the first-low time is after the last replacement."""
    first = _day(record.get(DEV_BATTERY_FIRST_LOW))
    replaced = _day(record.get(DEV_BATTERY_REPLACED_AT))
    return first is not None and (replaced is None or first >= replaced)


def _against(row: list[Any], made: date, when: date) -> str:
    """Where a day falls against a forecast's range."""
    took = (when - made).days
    if took < float(row[ROW_NEAR]):
        return FORECAST_EARLIER
    far = row[ROW_FAR]
    if far is not None and took > float(far):
        return FORECAST_LATER
    return FORECAST_INSIDE


def score_row(row: list[Any], arrived: date | None, today: date, replaced: date | None) -> str | None:
    """The outcome of one open forecast to the threshold, or None while
    it is still open.

    arrived is the first day after the forecast the battery read at or
    under its target; replaced, the day a new battery went in."""
    made = _day(row[ROW_DAY])
    if made is None:
        return None
    if arrived is not None and arrived > made:
        return _against(row, made, arrived)
    if replaced is not None and replaced > made:
        return FORECAST_REPLACED
    far = row[ROW_FAR]
    if far is not None and (today - made).days > float(far):
        return FORECAST_LATER
    return None


def score_empty_row(row: list[Any], stopped: date | None, replaced: date | None) -> tuple[str, str] | None:
    """The outcome of one open forecast to empty and the tally count it
    adds to, or None while it is still open (rule BAT-15).

    stopped is the day the device was last heard before it stopped
    reporting; replaced, the day a new battery went in while it still
    reported. A 0% reading is neither."""
    made = _day(row[ROW_DAY])
    if made is None:
        return None
    if stopped is not None and stopped >= made:
        outcome = _against(row, made, stopped)
        return outcome, outcome
    if replaced is not None and replaced > made:
        outcome = _against(row, made, replaced)
        if outcome == FORECAST_EARLIER:
            # Changed early: the battery was put out of use before the range.
            return FORECAST_REPLACED, FORECAST_REPLACED
        return outcome, FORECAST_REPLACED_INSIDE if outcome == FORECAST_INSIDE else FORECAST_REPLACED_LATER
    return None


def reopen_zero_closed(data: dict[str, Any]) -> int:
    """Forecasts to empty that a 0% reading closed, on a battery still in
    use, go back to open and out of the house's tally, once (rules BAT-15,
    STOR-19). Returns how many."""
    tally = data.get(DATA_BATTERY_EMPTY_TALLY)
    devices = data.get(DATA_DEVICES)
    count = 0
    if not isinstance(devices, dict):
        return 0
    for record in devices.values():
        if not isinstance(record, dict):
            continue
        rows = record.get(DEV_BATTERY_FORECASTS)
        if not isinstance(rows, list):
            continue
        replaced = _day(record.get(DEV_BATTERY_REPLACED_AT))
        for row in rows:
            if not isinstance(row, list) or len(row) <= ROW_ARRIVED:
                continue
            made = _day(row[ROW_DAY])
            outcome = row[ROW_OUTCOME]
            if (
                made is None or row[ROW_ARRIVED] is None
                or not isinstance(row[ROW_TARGET], (int, float)) or row[ROW_TARGET] > 0
                or outcome not in (FORECAST_EARLIER, FORECAST_INSIDE, FORECAST_LATER)
                or (replaced is not None and made < replaced)
            ):
                continue
            # The battery the forecast was about is still in: the only
            # thing that closed it was a reading of 0.
            row[ROW_OUTCOME] = None
            row[ROW_ARRIVED] = None
            count += 1
            if isinstance(tally, dict) and isinstance(tally.get(outcome), int) and not isinstance(tally.get(outcome), bool):
                tally[outcome] = max(0, tally[outcome] - 1)
    return count


class BatteryForecastMixin:
    """The forecast log: written and scored at the midnight fold."""

    def battery_forecasts_fold(self, day: date) -> None:
        """Score the open rows, then write today's forecasts.

        day is the day the fold closed, the newest day of each battery
        history. Scoring comes first, so a battery that reached its
        target today closes the rows before it. A forecast to the
        threshold and one to empty are written the same way and counted
        in separate tallies (rule BAT-15)."""
        tallies = {
            False: self._forecast_tally(DATA_BATTERY_FORECAST_TALLY),
            True: self._forecast_tally(DATA_BATTERY_EMPTY_TALLY, EMPTY_TALLY_COUNTS),
        }
        devices = self.data[DATA_DEVICES]  # type: ignore[attr-defined]
        for record in devices.values():
            if not isinstance(record, dict):
                continue
            # A cell already low before forecasts to empty existed has no
            # first-low time; written here so the latch outlives its
            # recovery (rule BAT-13).
            if record.get(DEV_BATTERY_LOW) and not _first_low_stands(record):
                record[DEV_BATTERY_FIRST_LOW] = record.get(DEV_BATTERY_SINCE) or dt_util.utcnow().isoformat()
            rows = record.get(DEV_BATTERY_FORECASTS)
            if not isinstance(rows, list) or not rows:
                continue
            self._score_open_rows(record, rows, day, tallies)
        try:
            judged = self._battery_rows()["falling"]  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - a log never stops the fold
            return
        stamp = day.isoformat()
        for row in judged:
            record = devices.get(row.get("device_id"))
            target = row.get("target")
            projection = row.get("projection")
            if not isinstance(record, dict) or not projection:
                continue
            if not isinstance(target, (int, float)) or target < 0:
                continue
            # A device unavailable or frozen gave no reading to forecast
            # from, and may be the battery's end (rule BAT-15).
            if record.get(DEV_FROZEN_CATEGORY) in (FREEZE_CATEGORY_UNAVAILABLE, FREEZE_CATEGORY_FROZEN):
                continue
            rows = record.setdefault(DEV_BATTERY_FORECASTS, [])
            if rows and rows[-1][ROW_DAY] == stamp:
                continue
            rows.append([
                stamp,
                round(float(row["level"]), 1),
                row.get("reading") == READING_ACCELERATING,
                round(float(target), 1),
                projection["near"],
                projection["far"],
                None,
                None,
            ])
            del rows[:-FORECAST_KEEP_ROWS]

    def _score_open_rows(
        self, record: dict[str, Any], rows: list[Any], day: date, tallies: dict[bool, dict[str, int]]
    ) -> None:
        current = self.battery_dated_levels(record)
        previous = self.battery_previous_dated_levels(record)
        # The new cell's first heard day, when it went in, unless its
        # history has been cut shorter than its life; never later than
        # the day the replacement was noticed.
        noticed = _day(record.get(DEV_BATTERY_REPLACED_AT))
        first = current[0][0] if current and previous else None
        replaced = min((when for when in (first, noticed) if when is not None), default=None)
        last_heard = previous[-1][0] if previous else None
        # The old battery gave out when its device went silent long enough
        # before the replacement; otherwise the replacement ended it.
        old_stopped = (
            last_heard if last_heard is not None and replaced is not None
            and (replaced - last_heard).days >= FORECAST_SILENT_DAYS else None
        )
        # The battery in now gave out when its device has been unavailable
        # or frozen long enough, from the day it stopped (rule BAT-15).
        since = record.get(DEV_FROZEN_SINCE)
        down = (
            dt_util.as_local(dt_util.utc_from_timestamp(float(since))).date()
            if record.get(DEV_FROZEN_CATEGORY) in (FREEZE_CATEGORY_UNAVAILABLE, FREEZE_CATEGORY_FROZEN)
            and isinstance(since, (int, float)) and not isinstance(since, bool)
            else None
        )
        now_stopped = down if down is not None and (day - down).days >= FORECAST_SILENT_DAYS else None
        for row in rows:
            if row[ROW_OUTCOME] is not None:
                continue
            made = _day(row[ROW_DAY])
            if made is None:
                continue
            target = float(row[ROW_TARGET])
            # A forecast made before the last replacement is about the
            # old cell, read from its history; one made after, the new.
            old = replaced is not None and made < replaced
            if target <= 0:
                scored = score_empty_row(
                    row, old_stopped if old else now_stopped, replaced if old else None
                )
                if scored is None:
                    continue
                outcome, counted = scored
                ended = (old_stopped if old and old_stopped is not None and old_stopped >= made
                         else replaced if old else now_stopped)
                row[ROW_OUTCOME] = outcome
                row[ROW_ARRIVED] = ended.isoformat() if ended is not None else None
                tallies[True][counted] = tallies[True].get(counted, 0) + 1
                continue
            cell = previous if old else current
            arrived = next((when for when, level in cell if when > made and level <= target), None)
            outcome = score_row(row, arrived, day, replaced)
            if outcome is None:
                continue
            row[ROW_OUTCOME] = outcome
            row[ROW_ARRIVED] = arrived.isoformat() if arrived is not None and outcome != FORECAST_REPLACED else None
            tally = tallies[False]
            if outcome in tally:
                tally[outcome] += 1

    def _forecast_tally(self, key: str, counts: tuple[str, ...] = FORECAST_OUTCOMES) -> dict[str, int]:
        """A running tally of the house's, made whole if it is missing a count."""
        tally = self.data.get(key)  # type: ignore[attr-defined]
        if not isinstance(tally, dict):
            tally = {}
            self.data[key] = tally  # type: ignore[attr-defined]
        for outcome in counts:
            if not isinstance(tally.get(outcome), int) or isinstance(tally.get(outcome), bool):
                tally[outcome] = 0
        return tally

    def battery_dated_levels(self, record: dict[str, Any]) -> list[tuple[date, float]]:
        """Each heard day of the battery history with its date, oldest
        first, ending yesterday."""
        series = battery_calendar(record)
        end = dt_util.as_local(dt_util.utcnow() - timedelta(days=1)).date()
        start = end - timedelta(days=len(series) - 1)
        return [
            (start + timedelta(days=index), float(level))
            for index, level in enumerate(series)
            if isinstance(level, (int, float)) and not isinstance(level, bool)
        ]

    def battery_previous_dated_levels(self, record: dict[str, Any]) -> list[tuple[date, float]]:
        """The replaced cell's heard days with their dates, oldest first."""
        series = list(record.get(DEV_BATTERY_DAILY_PREVIOUS) or [])
        if not series:
            return []
        current = self.battery_dated_levels(record)
        fallback = (current[0][0] if current else dt_util.as_local(dt_util.utcnow()).date()) - timedelta(days=1)
        dates = dates_for(record, FAMILY_BATTERY_PREVIOUS, len(series), fallback)
        return [
            (when, float(level))
            for when, level in zip(dates, series, strict=False)
            if isinstance(level, (int, float)) and not isinstance(level, bool)
        ]

    def battery_chart_history(
        self, device_id: str | None, record: dict[str, Any], keep: int
    ) -> tuple[list[float | None], list[dict[str, str]]]:
        """The levels a chart draws, one slot a day ending yesterday, and
        the change in it (rule BAT-17).

        The battery that was replaced is drawn before the one in the
        device, and nothing else reads it: the weeks, the falling rules
        and the forecasts stay on the battery in the device alone (rule
        BAT-06). The change is dated as the Battery last replaced row
        dates it, where that day falls between the two."""
        end = dt_util.as_local(dt_util.utcnow() - timedelta(days=1)).date()
        first = end - timedelta(days=max(1, keep) - 1)
        before = self.battery_previous_dated_levels(record)
        now = self.battery_dated_levels(record)
        levels = {day: level for day, level in before + now if first <= day <= end}
        start = min(levels, default=None)
        history: list[float | None] = (
            [levels.get(start + timedelta(days=i)) for i in range((end - start).days + 1)]
            if start is not None
            else []
        )
        entry = self._battery_entry(device_id, record) if device_id is not None else None  # type: ignore[attr-defined]
        changed: date | None = None
        if entry is not None:
            changed = date.fromisoformat(entry["day"])
        # A day that is not between the two batteries is not where the
        # curve breaks: the break is drawn where the levels put it.
        if before and (
            changed is None
            or changed <= before[-1][0]
            or (now and changed > now[0][0])
        ):
            changed = now[0][0] if now else before[-1][0] + timedelta(days=1)
        if changed is None or changed < first:
            return history, []
        done = "charged" if self._rechargeable(device_id) else "changed"  # type: ignore[attr-defined]
        return history, [{"day": changed.isoformat(), "done": done}]

    def battery_forecast_view(self, record: dict[str, Any]) -> list[dict[str, Any]]:
        """A device page's Earlier Forecasts, newest first."""
        rows = record.get(DEV_BATTERY_FORECASTS)
        if not isinstance(rows, list):
            return []
        return [
            {
                "day": row[ROW_DAY],
                "level": row[ROW_LEVEL],
                "accelerating": bool(row[ROW_ACCELERATING]),
                "target": row[ROW_TARGET],
                "left": self.battery_time_left_range(row[ROW_NEAR], row[ROW_FAR]),  # type: ignore[attr-defined]
                # The far end in days, so an open forecast to empty past it
                # says the battery is still working (rule BAT-15).
                "far": row[ROW_FAR],
                "outcome": row[ROW_OUTCOME],
                "arrived": row[ROW_ARRIVED],
            }
            for row in reversed(rows)
        ]
