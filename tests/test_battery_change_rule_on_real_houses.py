# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_change_rule_on_real_houses.py, Version: 0.32.4 (2026-12-20)

"""The battery change and charge rule on the kept days of real houses
(rule BAT-06).

Every battery's kept daily lows and highs, from each committed house, are
folded through the coordinator's own midnight roll, a day at a time. Each
day the device is heard at its high and then at its low, so a day's low
since its high is the whole day's low: the hardest reading for the rule.

The houses' batteries were, as far as their owners know, changed only
where a change is on record, so nothing else may be counted. A rise from
85% up, or one that is no new high in six weeks, may be asked about, and
the asking is counted so it stays rare. Then a change is planted into each
history, the device's own days after it lifted by the jump, so the cold
and the load of that house stay in, and the rule must ask about it and,
under 85%, count it once it has held two days.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DEV_BATTERY_REPLACED_AT,
    DEV_BATTERY_RISE,
    DEV_BATTERY_VALUE,
    DEV_LAST_ACTIVITY,
)
from custom_components.device_sentinel.detect_battery import note_battery_sample
from custom_components.device_sentinel.records import _new_device_record

from tests.conftest import FLEET_ABSENT, FLEET_DIR
from tests.helpers import setup_coordinator

HOUSES = ["reference", "second", "fourth", "fifth", "sixth", "seventh", "eighth"]


def _read(path: Path) -> dict:
    return json.loads(path.read_text())["data"] if path.exists() else {}


def _days(folder: Path) -> dict[str, tuple[list[tuple[date, float, float]], date | None]]:
    """Each battery's kept days, oldest first, and the day of its change on
    record, if any."""
    storage = _read(folder / "device_sentinel_storage.json") or _read(folder / "device_sentinel.storage")
    history = _read(folder / "device_sentinel_history.json") or _read(folder / "device_sentinel.history")
    out = {}
    for device_id, record in (storage.get("devices") or {}).items():
        rows = {}
        older = (history.get("battery_day_ranges") or {}).get(device_id) or []
        for row in older + (record.get("battery_day_ranges") or []):
            if row[1] is not None and row[2] is not None:
                rows[row[0]] = (date.fromisoformat(row[0]), float(row[1]), float(row[2]))
        if len(rows) < 10:
            continue
        stamp = record.get("battery_replaced_at")
        changed = dt_util.as_local(dt_util.parse_datetime(stamp)).date() if isinstance(stamp, str) else None
        out[device_id] = ([rows[d] for d in sorted(rows)], changed)
    return out


def _fold(coord, record, device_id, days) -> list[tuple[date, str]]:
    """Fold each day; return what the rule did and when."""
    seen = []
    for day, low, high in days:
        record[DEV_LAST_ACTIVITY] = dt_util.start_of_local_day(day).timestamp() + 12 * 3600
        for level in (high, high, low, low):
            record[DEV_BATTERY_VALUE] = level
            note_battery_sample(record, level)
        stamp = record[DEV_BATTERY_REPLACED_AT]
        coord._folding_day = day
        try:
            coord._roll_battery(record, device_id)
        finally:
            coord._folding_day = None
        if record[DEV_BATTERY_REPLACED_AT] != stamp:
            seen.append((day, "counted"))
        rise = record.get(DEV_BATTERY_RISE)
        if rise and rise["stage"] == "ask" and not any(what == "asked" for _d, what in seen):
            seen.append((day, "asked"))
    return seen


def _fresh(level: float) -> dict:
    record = _new_device_record("2026-07-11T00:00:00+00:00", None)
    record[DEV_BATTERY_VALUE] = level
    return record


def _houses():
    return [house for house in HOUSES if (FLEET_DIR / house).is_dir()]


@pytest.mark.parametrize("house", HOUSES)
async def test_no_battery_is_counted_where_none_was_changed(hass: HomeAssistant, house: str):
    folder = FLEET_DIR / house
    if not folder.is_dir():
        pytest.skip(FLEET_ABSENT)
    coord = await setup_coordinator(hass)
    batteries = _days(folder)
    if not batteries:
        pytest.skip(f"{house} keeps no battery days")
    wrong, asked, battery_days = [], 0, 0
    for device_id, (days, changed) in batteries.items():
        battery_days += len(days)
        for day, what in _fold(coord, _fresh(days[0][2]), f"{house}-{device_id}", days):
            near = changed is not None and abs((day - changed).days) <= 3
            if what == "counted" and not near:
                wrong.append((device_id[:8], day.isoformat()))
            if what == "asked" and not near:
                asked += 1
    print(f"{house}: {len(batteries)} batteries, {battery_days} battery-days, {asked} asked, {len(wrong)} counted in error")
    assert wrong == [], f"{house}: counted where nothing was changed"
    # Asking is for the rare rise the rule cannot be sure of: at most one
    # in a thousand battery-days.
    assert asked <= max(1, battery_days // 1000), (house, asked, battery_days)


@pytest.mark.parametrize("new_level", [100.0, 95.0])
async def test_a_change_planted_in_each_history_is_seen(hass: HomeAssistant, new_level: float):
    """A new cell fitted at every eighth day of every battery: under 85%
    it counts after two days, unless it is a rise holding alone may not
    count, and from 85% up it is asked about. None is lost."""
    houses = _houses()
    if not houses:
        pytest.skip(FLEET_ABSENT)
    coord = await setup_coordinator(hass)
    tally = {"counted": 0, "asked": 0, "missed": 0}
    missed = []
    number = 0
    for house in houses:
        for device_id, (days, changed) in _days(FLEET_DIR / house).items():
            if changed is not None:
                continue
            for at in range(8, len(days) - 3, 8):
                before = days[:at]
                old_high = max(high for _d, _l, high in before[-7:])
                if old_high >= new_level - 5:
                    continue
                jump = new_level - before[-1][2]
                # The day of the change: the old cell's morning, then the
                # new cell; the days after are the device's own, lifted.
                day, low, _high = days[at]
                planted = [*before, (day, low, new_level)]
                for later, l2, h2 in days[at + 1:at + 4]:
                    planted.append((later, min(100.0, max(l2 + jump, new_level - 3)), min(100.0, h2 + jump)))
                number += 1
                record = _fresh(planted[0][2])
                seen = _fold(coord, record, f"plant-{number}", planted[:at])
                # The new cell's morning first, then its level: a change
                # mid-day, its low since the rise the new cell's own.
                record[DEV_LAST_ACTIVITY] = dt_util.start_of_local_day(day).timestamp() + 12 * 3600
                for level in (low, low, new_level, new_level):
                    record[DEV_BATTERY_VALUE] = level
                    note_battery_sample(record, level)
                coord._folding_day = day
                coord._roll_battery(record, f"plant-{number}")
                coord._folding_day = None
                result = "counted" if record[DEV_BATTERY_REPLACED_AT] else None
                if result is None:
                    seen = _fold(coord, record, f"plant-{number}", planted[at + 1:])
                    whats = [what for _d, what in seen]
                    result = "counted" if "counted" in whats else "asked" if "asked" in whats else None
                    if result is None and (record.get(DEV_BATTERY_RISE) or {}).get("stage") == "ask":
                        result = "asked"
                if result is None:
                    missed.append((house, device_id[:8], day.isoformat(), old_high))
                    tally["missed"] += 1
                else:
                    tally[result] += 1
                    expected = "asked" if old_high >= 85.0 else None
                    if expected:
                        assert result == "asked", (house, device_id[:8], day.isoformat(), old_high)
    print(f"planted at {new_level}: {number} changes, {tally}")
    assert number > 50, number
    assert missed == [], (tally, missed[:10])


async def test_the_week_a_change_is_measured_against_ends_the_day_before(hass: HomeAssistant):
    """A planted change at 60%, through the real roll: asked about at the
    midnight of the day it rose, and counted two days on, dated that day."""
    coord = await setup_coordinator(hass)
    first = date(2026, 11, 1)
    days = [(first + timedelta(days=i), 58.0, 61.0) for i in range(7)]
    record = _fresh(61.0)
    _fold(coord, record, "plant", days)
    day = first + timedelta(days=7)
    record[DEV_LAST_ACTIVITY] = dt_util.start_of_local_day(day).timestamp() + 12 * 3600
    for level in (58.0, 58.0, 100.0, 100.0):
        record[DEV_BATTERY_VALUE] = level
        note_battery_sample(record, level)
    coord._folding_day = day
    coord._roll_battery(record, "plant")
    coord._folding_day = None
    assert record[DEV_BATTERY_REPLACED_AT] is None and record[DEV_BATTERY_RISE]["stage"] == "ask"
    _fold(coord, record, "plant", [(day + timedelta(days=i), 99.0, 100.0) for i in (1, 2)])
    assert record[DEV_BATTERY_REPLACED_AT] is not None
    assert coord._battery_answers()["plant"]["day"] == day.isoformat()
