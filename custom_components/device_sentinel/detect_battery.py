# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: detect_battery.py, Version: 0.33.12 (2026-12-30)

"""Battery: the level threshold and what is tracked.

A cell is judged twice, and the second judgment is the one a
percentage cannot make. The threshold answers which cells are low
now. The daily record answers which are about to be: a lithium coin
cell holds a near-full charge for its whole life and then falls to
nothing in days, so a cell reading 82 percent and falling can have
less life left than one sitting at 24 percent that has not moved in
a month. A projection landing inside the chosen horizon is flagged
while the number still looks comfortable.

Time left is said in words rather than a count of days on purpose.
The projection is a range from the cell's own six weeks (rule BAT-13), not a
date: a failing cell often does not keep the pace it was fitted on,
so it ranks which cell to replace first.

One of six subject modules split out of coordinator.py. The seam is
the subject, chosen by measuring which methods call which: the three
detectors reach out fewer than ten times each (rule CODE-11).

A file split rather than a boundary. These are mixins on the
coordinator and read its state freely, so `self` is the
coordinator throughout and nothing here stands alone.
"""

from __future__ import annotations

from datetime import date, timedelta

import math

from typing import Any

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .daily_dates import (
    FAMILY_BATTERY,
    FAMILY_BATTERY_PREVIOUS,
    dates_for,
    day_appended,
    set_dates,
)
from .report_battery import battery_latched
from .const import (
    LOGNORMAL_RESTART_BATTERY,
    BATTERY_DAY_LEVELS_KEPT,
    BATTERY_RISE_COLLAPSED,
    BATTERY_RISE_FLOOR,
    BATTERY_RISE_GUARD_BELOW,
    BATTERY_RISE_GUARD_DAYS,
    BATTERY_RISE_HOLD_DAYS,
    BATTERY_RISE_MIN_DAYS,
    BATTERY_RISE_RECENT_DAYS,
    BATTERY_RISE_SHARE,
    BATTERY_RISE_SHARE_RECHARGEABLE,
    BATTERY_RISE_SURE_BELOW,
    BATTERY_RISE_WEEK,
    BATTERY_VOLTS_PROOF,
    DEV_BATTERY_BACK,
    DEV_BATTERY_JOINED,
    DEV_BATTERY_DAY_AFTER_HIGH,
    DEV_BATTERY_RISE,
    DEV_BATTERY_TEMP_AT_VOLTS_HIGH,
    DEV_BATTERY_TEMP_AT_VOLTS_LOW,
    DEV_BATTERY_TEMP_TODAY_HIGH,
    DEV_BATTERY_TEMP_TODAY_LOW,
    BATTERY_SAMPLE_REPEATS,
    DEV_BATTERY_COARSE_DROPS,
    DEV_BATTERY_RAW_SCALE,
    DEV_BATTERY_RAW_FIRST_DAY,
    DEV_BATTERY_RAW_CLEARED,
    DEV_BATTERY_DAILY_PREVIOUS,
    BATTERY_COARSE_CONFIRM,
    BATTERY_COARSE_STEP,
    BATTERY_STEPS_COARSE,
    BATTERY_STEPS_NEVER,
    BATTERY_STEPS_NEVER_DAYS,
    BATTERY_STEPS_SMOOTH,
    BATTERY_STEPS_UNKNOWN,
    DEV_BATTERY_REPLACED_PENDING,
    DEV_BATTERY_DAY_LEVELS,
    DEV_BATTERY_DAY_COUNTS,
    DEV_BATTERY_DAY_SPOKEN,
    DEV_BATTERY_VOLTS_LAST,
    DEV_BATTERY_DAY_RANGES,
    DEV_BATTERY_RANGE_HIGHS,
    DEV_BATTERY_RANGE_LOWS,
    DEV_BATTERY_VOLTS_TODAY_HIGH,
    DEV_BATTERY_VOLTS_TODAY_LOW,
    DEV_BATTERY_PENDING_HIGH,
    DEV_BATTERY_REPLACED_AT,
    SYS_BATTERY_REPLACED,
    SYS_SCOPE_SYSTEM,
    BATTERY_BACK_LOOK_SECONDS,
    BATTERY_BACK_WAIT_SECONDS,
    BATTERY_CLEAR_MARGIN,
    BATTERY_LEVEL_HIGHEST,
    BATTERY_RAW_HIGHEST,
    BATTERY_RAW_PROOF,
    BATTERY_LEVEL_LOWEST,
    CONF_BATTERY_MUTED_DEVICES,
    CONF_BATTERY_MUTED_INTEGRATIONS,
    CONF_BATTERY_MUTED_LABELS,
    DATA_DEVICES,
    COIN_CORRECT_BELOW_C,
    DEV_BATTERY_EVIDENCE,
    COIN_REFERENCE_C,
    COIN_VOLTS_PER_DEGREE,
    LITHIUM_CLEAR_VOLTS,
    LITHIUM_LOW_VOLTS,
    COARSE_LOW_VOLTS,
    COIN_NEW_VOLTS,
    COIN_SPENT_VOLTS,
    COARSE_VOLTS_DAYS,
    DEV_FIRMWARE_HISTORY,
    LOW_THRESHOLD_KEYS,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_FIRST_LOW,
    DEV_BATTERY_LOW,
    DEV_BATTERY_SINCE,
    DEV_BATTERY_VALUE,
    DEV_BATTERY_VOLTS_FALLING_SINCE,
    LOGGER,
    DEV_LAST_ACTIVITY,
)
from .battery_level import level_text
from .records import BAD_STATES, SERIES_MEMO_SIZE, restart_lognormal, series_key
from .normalise import battery_rise_ok, day_range_row_ok
from .device_fields import area_name_of

# A day range's row: [day, lowest level, highest level, lowest voltage,
# highest voltage] (rules BAT-06, BAT-16).
RANGE_DAY, RANGE_LOW, RANGE_HIGH, RANGE_VOLTS_LOW, RANGE_VOLTS_HIGH = range(5)
RANGE_FIELDS = 5


def mark_raw_battery(record: dict[str, Any]) -> bool:
    """Mark a record as on Zigbee's raw battery scale and halve what
    it already stored (rule BAT-02). Idempotent: a record already
    marked is left alone. Returns whether it marked it."""
    if record.get(DEV_BATTERY_RAW_SCALE):
        return False
    record[DEV_BATTERY_RAW_SCALE] = True
    record[DEV_BATTERY_RAW_FIRST_DAY] = None
    if record.get(DEV_BATTERY_RAW_CLEARED):
        # Proved again after a clear: everything stored since is in
        # percent already, so halving it would halve it twice.
        record[DEV_BATTERY_RAW_CLEARED] = False
        return True
    for field in (
        DEV_BATTERY_DAILY, DEV_BATTERY_DAILY_PREVIOUS, DEV_BATTERY_DAY_LEVELS,
    ):
        series = record.get(field)
        if isinstance(series, list):
            record[field] = [
                v / 2.0
                if isinstance(v, (int, float)) and not isinstance(v, bool)
                else v
                for v in series
            ]
    # The day ranges' levels, not their voltages.
    rows = record.get(DEV_BATTERY_DAY_RANGES)
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, list) and len(row) == RANGE_FIELDS:
                for column in (RANGE_LOW, RANGE_HIGH):
                    if _level(row[column]):
                        row[column] = row[column] / 2.0
    for field in (
        DEV_BATTERY_VALUE, DEV_BATTERY_REPLACED_PENDING, DEV_BATTERY_PENDING_HIGH,
    ):
        value = record.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            record[field] = value / 2.0
    return True


def clear_raw_battery(record: dict[str, Any], why: str) -> bool:
    """Clear a raw-scale mark so the device is measured again: at a
    battery change, and at a firmware update, either of which can
    change the scale a device reports on. The history already stored
    stays in percent. Until the scale is proved again, a reading over
    100 is ignored. Returns whether a mark was cleared (rule BAT-02)."""
    if not record.get(DEV_BATTERY_RAW_SCALE):
        return False
    record[DEV_BATTERY_RAW_SCALE] = False
    record[DEV_BATTERY_RAW_FIRST_DAY] = None
    record[DEV_BATTERY_RAW_CLEARED] = True
    LOGGER.info(
        "device_sentinel: the raw battery scale mark was cleared after "
        "%s; the device is measured again",
        why,
    )
    return True


def raw_battery_history(record: dict[str, Any]) -> bool:
    """Whether a stored record carries a battery level only the raw
    scale can explain: over 100 and at most 200 (rule BAT-02)."""
    if record.get(DEV_BATTERY_RAW_SCALE):
        return False
    values: list[Any] = [record.get(DEV_BATTERY_VALUE), record.get(DEV_BATTERY_REPLACED_PENDING)]
    for field in (DEV_BATTERY_DAILY, DEV_BATTERY_DAILY_PREVIOUS):
        series = record.get(field)
        if isinstance(series, list):
            values.extend(series)
    numbers = [
        v for v in values
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    ]
    # Stored history counts as proof the same way live readings do:
    # daily levels over 110 on two different days (rule BAT-02). A
    # record whose levels leave the raw scale altogether is not raw; it
    # is the range check's to repair.
    if not all(0.0 <= v <= BATTERY_RAW_HIGHEST for v in numbers):
        return False
    daily = record.get(DEV_BATTERY_DAILY)
    proving_days = (
        sum(
            1 for v in daily
            if isinstance(v, (int, float)) and not isinstance(v, bool)
            and BATTERY_RAW_PROOF < v <= BATTERY_RAW_HIGHEST
        )
        if isinstance(daily, list)
        else 0
    )
    return proving_days >= 2


# The steps memo: a series' fingerprint and stored count, and the answer.
_STEPS_MEMO: dict[tuple[Any, ...], str] = {}


def _battery_steps_of(series: tuple[float, ...], stored: int) -> str:
    """How a cell reports, worked out once per series.

    Asked for every battery device every minute by the problem list
    and the notification card; its answer changes only when the
    series or the stored count does.
    """
    big_drops = 0
    smooth = False
    for before, after in zip(series, series[1:]):
        change = after - before
        if change == 0:
            continue
        if abs(change) < BATTERY_COARSE_STEP:
            smooth = True
        elif change <= -BATTERY_COARSE_STEP:
            big_drops += 1
    if smooth:
        return BATTERY_STEPS_SMOOTH
    drops = max(stored, big_drops)
    if drops >= BATTERY_COARSE_CONFIRM:
        return BATTERY_STEPS_COARSE
    if drops == 0 and len(series) >= BATTERY_STEPS_NEVER_DAYS and len(set(series)) == 1:
        return BATTERY_STEPS_NEVER
    return BATTERY_STEPS_UNKNOWN

def _level(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _moment(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _levels_and_counts(record: dict[str, Any]) -> tuple[list[float], list[int]]:
    levels = record.get(DEV_BATTERY_DAY_LEVELS)
    counts = record.get(DEV_BATTERY_DAY_COUNTS)
    if not isinstance(levels, list) or not isinstance(counts, list) or len(levels) != len(counts):
        # Out of step after a hand edit or a hostile file: start the day again.
        return [], []
    kept = [
        (float(level), count)
        for level, count in zip(levels, counts, strict=True)
        if _level(level) and isinstance(count, int) and not isinstance(count, bool) and count > 0
    ]
    return [level for level, _ in kept], [count for _, count in kept]


def note_battery_sample(record: dict[str, Any], level: Any) -> None:
    """Note one moment the battery was heard holding this level: its own
    report, or any time the device spoke while the level stood (rule
    BAT-06). A value that is not a level, as a binary battery's flag is,
    is not noted."""
    if not _level(level):
        return
    levels, counts = _levels_and_counts(record)
    # Whole numbers: at most 101 levels a day, and none dropped.
    level = float(round(level))
    if level in levels:
        counts[levels.index(level)] += 1
    elif len(levels) < BATTERY_DAY_LEVELS_KEPT:
        levels.append(level)
        counts.append(1)
    record[DEV_BATTERY_DAY_LEVELS] = levels
    record[DEV_BATTERY_DAY_COUNTS] = counts
    note_after_high(record, level)


def battery_spoken(record: dict[str, Any]) -> bool:
    """Whether the battery has reported a new level or voltage today
    (rule BAT-06). A record from before the flag was kept has spoken once
    it holds more than the level carried in."""
    spoken = record.get(DEV_BATTERY_DAY_SPOKEN)
    if isinstance(spoken, bool):
        return spoken
    levels, _counts = _levels_and_counts(record)
    return len(levels) > 1


def battery_spoke(record: dict[str, Any], level: Any) -> None:
    """The battery's own new report. The day's first sets the level
    carried in at midnight aside: today's high and low start from it, as
    a level repeated in the device's other messages says nothing new
    (rule BAT-06)."""
    if not _level(level):
        return
    if not battery_spoken(record):
        # The level carried in at midnight is the day's first entry.
        levels, counts = _levels_and_counts(record)
        record[DEV_BATTERY_DAY_LEVELS] = levels[1:]
        record[DEV_BATTERY_DAY_COUNTS] = counts[1:]
        record[DEV_BATTERY_DAY_SPOKEN] = True
        # The level carried in set aside, the day's high starts again.
        record[DEV_BATTERY_DAY_AFTER_HIGH] = []
    note_battery_sample(record, level)


def battery_day_range(record: dict[str, Any]) -> tuple[float, float] | None:
    """The day's lowest and highest level, counting only levels the
    device was heard holding at two moments or more, so a value held for
    seconds decides nothing; a day with none such counts every level
    (rule BAT-06)."""
    levels, counts = _levels_and_counts(record)
    if not levels:
        return None
    held = [level for level, count in zip(levels, counts, strict=True) if count >= BATTERY_SAMPLE_REPEATS]
    chosen = held or levels
    return min(chosen), max(chosen)


def battery_today(record: dict[str, Any]) -> dict[str, float] | None:
    """Today's highest and lowest level so far, as the dashboard shows
    them beside the reading now (rule BAT-17): the high as the daily
    series takes it, the low as the day's range does. None until the
    device is heard today. The day keeps whole numbers; a reading now
    that rounds to the high or the low keeps its half point there, as
    the midnight roll keeps it for the high (rule BAT-02)."""
    high = battery_day_high(record)
    span = battery_day_range(record)
    if high is None or span is None:
        return None
    high = float(high)
    low = min(float(span[0]), high)
    now = record.get(DEV_BATTERY_VALUE)
    if _level(now):
        if float(round(now)) == high:
            high = float(now)
        if float(round(now)) == low:
            low = float(now)
        low = min(low, high)
    return {"high": round(high, 1), "low": round(low, 1)}


def battery_day_high(record: dict[str, Any]) -> float | None:
    """The day's highest level for the daily series (rule BAT-05), or None.

    The level carried in at midnight starts each day once, before the
    device has said anything. Until the battery reports a new level or
    voltage it is the day's level, once the device is heard at all, or a
    device not heard that day would read yesterday's level as today's.
    The battery's first new report sets it aside (rule BAT-06). Of the
    levels then, one held at two moments or more decides, as the day's
    range does."""
    levels, counts = _levels_and_counts(record)
    spoken = battery_spoken(record)
    heard = [
        (level, count) for index, (level, count) in enumerate(zip(levels, counts, strict=True))
        if spoken or index > 0 or count >= BATTERY_SAMPLE_REPEATS
    ]
    if not heard:
        return None
    held = [level for level, count in heard if count >= BATTERY_SAMPLE_REPEATS]
    return max(held or [level for level, _count in heard])


def note_battery_volts(record: dict[str, Any], volts: Any, celsius: Any = None) -> None:
    """Note one moment the device was heard at this battery voltage: the
    day's lowest and highest are kept (rule BAT-16), each with the
    device's own temperature at that moment, None without one, for the
    coin cell work to come. The day's lowest and highest temperature are
    kept as well."""
    note_battery_degrees(record, celsius)
    if not _level(volts):
        return
    volts = float(volts)
    # A voltage other than the last one heard is the battery's own
    # report, even when its percentage stayed the same; the same voltage
    # repeated in the device's other messages is not (rule BAT-06).
    last: Any = record.get(DEV_BATTERY_VOLTS_LAST)
    if _level(last) and float(last) != volts:
        battery_spoke(record, record.get(DEV_BATTERY_VALUE))
    record[DEV_BATTERY_VOLTS_LAST] = volts
    low: Any = record.get(DEV_BATTERY_VOLTS_TODAY_LOW)
    high: Any = record.get(DEV_BATTERY_VOLTS_TODAY_HIGH)
    fresh = not _level(low) or not _level(high) or low > high
    if fresh:
        # Out of step after a hand edit or a hostile file, or the day's
        # first: start the day again.
        low = high = volts
    degrees = _celsius(celsius)
    # A temperature is kept with the moment the day's lowest or highest
    # was set, or with the first moment after it heard at the same
    # voltage, so a day begun before a temperature was read still gets
    # one (rules BAT-16, BAT-03).
    if fresh or volts < float(low) or (volts == float(low) and record.get(DEV_BATTERY_TEMP_AT_VOLTS_LOW) is None):
        record[DEV_BATTERY_TEMP_AT_VOLTS_LOW] = degrees
    if fresh or volts > float(high) or (volts == float(high) and record.get(DEV_BATTERY_TEMP_AT_VOLTS_HIGH) is None):
        record[DEV_BATTERY_TEMP_AT_VOLTS_HIGH] = degrees
    record[DEV_BATTERY_VOLTS_TODAY_LOW] = min(float(low), volts)
    record[DEV_BATTERY_VOLTS_TODAY_HIGH] = max(float(high), volts)


def corrected_volts(
    volts: float, celsius: Any, per_degree: float = COIN_VOLTS_PER_DEGREE,
) -> tuple[float, float | None]:
    """A battery's voltage as it would read at 20 °C, and the temperature
    it was corrected for; the voltage as read, and None, at 10 °C or warmer
    or with no temperature (rule BAT-03). The cold lowers the voltage for as
    long as the cell is cold and the loss comes back when it warms, so a
    healthy cell outdoors in winter would otherwise read as nearly empty."""
    degrees = _celsius(celsius)
    if degrees is None or degrees >= COIN_CORRECT_BELOW_C:
        return volts, None
    return round(volts + per_degree * (COIN_REFERENCE_C - degrees), 3), degrees


def _celsius(value: Any) -> float | None:
    """A temperature as kept, or None for anything that is not one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return round(float(value), 1) if -100.0 <= value <= 150.0 else None


def note_battery_degrees(record: dict[str, Any], celsius: Any) -> None:
    """Widen the day's lowest and highest temperature (rule BAT-16)."""
    degrees = _celsius(celsius)
    if degrees is None:
        return
    low: Any = record.get(DEV_BATTERY_TEMP_TODAY_LOW)
    high: Any = record.get(DEV_BATTERY_TEMP_TODAY_HIGH)
    if _celsius(low) is None or _celsius(high) is None or low > high:
        low = high = degrees
    record[DEV_BATTERY_TEMP_TODAY_LOW] = min(float(low), degrees)
    record[DEV_BATTERY_TEMP_TODAY_HIGH] = max(float(high), degrees)


def _rows(record: dict[str, Any]) -> list[list[Any]]:
    """The day ranges, oldest first, each row sound (rules BAT-06, BAT-16)."""
    rows = record.get(DEV_BATTERY_DAY_RANGES)
    if not isinstance(rows, list):
        return []
    return [row for row in rows if day_range_row_ok(row)]


def _firmware_day(record: dict[str, Any]) -> str | None:
    """The local day of the device's last firmware update, or None when
    it has had none since it was first seen (rule BAT-03)."""
    history = record.get(DEV_FIRMWARE_HISTORY)
    if not isinstance(history, list) or len(history) < 2:
        return None
    last = history[-1]
    if not isinstance(last, (list, tuple)) or len(last) != 2 or not _level(last[1]):
        return None
    return dt_util.as_local(dt_util.utc_from_timestamp(float(last[1]))).date().isoformat()


def volts_coarse(record: dict[str, Any]) -> bool:
    """Whether every voltage the device was heard at, today and on the
    last COARSE_VOLTS_DAYS kept days after its last firmware update, is a
    whole tenth of a volt (rule BAT-03)."""
    seen: list[Any] = [record.get(DEV_BATTERY_VOLTS_TODAY_LOW), record.get(DEV_BATTERY_VOLTS_TODAY_HIGH)]
    updated = _firmware_day(record)
    for row in _rows(record)[-COARSE_VOLTS_DAYS:]:
        if updated is not None and str(row[RANGE_DAY]) <= updated:
            continue
        seen += [row[RANGE_VOLTS_LOW], row[RANGE_VOLTS_HIGH]]
    values = [float(value) for value in seen if _level(value)]
    return bool(values) and all(abs(value * 10 - round(value * 10)) < 1e-6 for value in values)


def volts_text(volts: float, coarse: bool) -> str:
    """A voltage as written: "2.9" for a device that reports tenths,
    "2.965" where it reports millivolts, "3.00" otherwise."""
    if coarse:
        return f"{volts:.1f}"
    return f"{volts:.3f}" if round(volts * 1000) % 10 else f"{volts:.2f}"


def coin_low_volts(record: dict[str, Any]) -> float:
    """The voltage at or under which a coin cell's voltage is falling:
    just under 2.9 V, or 2.8 V for a device that reports only in tenths
    (rule BAT-03)."""
    return COARSE_LOW_VOLTS if volts_coarse(record) else LITHIUM_LOW_VOLTS


def close_battery_day(record: dict[str, Any], day: date, keep: int, *, judge_heard: bool = True) -> None:
    """At midnight a device heard that day keeps the day's lowest and
    highest level and voltage as one dated row, the rows are held to How
    Much History to Keep, and a new day starts with the level the battery
    holds now (rules BAT-06, BAT-16).

    A day the device was not heard holds only the level carried in at
    midnight and measured nothing, so it writes no row, as it writes no
    daily level (rule BAT-05)."""
    rows = _rows(record)
    heard = record.get(DEV_LAST_ACTIVITY)
    start = dt_util.start_of_local_day(day).timestamp()
    was_heard = not judge_heard or (
        isinstance(heard, (int, float)) and not isinstance(heard, bool) and heard >= start
    )
    levels = battery_day_range(record)
    low: Any = record.get(DEV_BATTERY_VOLTS_TODAY_LOW)
    high: Any = record.get(DEV_BATTERY_VOLTS_TODAY_HIGH)
    volts = (round(float(low), 3), round(float(high), 3)) if _level(low) and _level(high) and low <= high else None
    stamp = day.isoformat()
    if was_heard and (levels is not None or volts is not None):
        row = [
            stamp,
            levels[0] if levels else None, levels[1] if levels else None,
            volts[0] if volts else None, volts[1] if volts else None,
        ]
        if judge_heard and rows and rows[-1][RANGE_DAY] == stamp:
            # One day folded twice, as a restart across midnight can give:
            # one row holding both parts of the day.
            rows[-1] = _merged(rows[-1], row)
        else:
            rows.append(row)
    if keep > 0:
        del rows[:-keep]
    record[DEV_BATTERY_DAY_RANGES] = rows
    record[DEV_BATTERY_DAY_LEVELS] = []
    record[DEV_BATTERY_DAY_COUNTS] = []
    record[DEV_BATTERY_DAY_SPOKEN] = False
    record[DEV_BATTERY_DAY_AFTER_HIGH] = []
    record[DEV_BATTERY_VOLTS_TODAY_LOW] = None
    record[DEV_BATTERY_VOLTS_TODAY_HIGH] = None
    note_battery_sample(record, record.get(DEV_BATTERY_VALUE))


def _merged(old: list[Any], new: list[Any]) -> list[Any]:
    """Two rows of one day as one: the lower low and the higher high, for
    the level and for the voltage, each pair kept whole."""
    out = [new[RANGE_DAY]]
    for low, high in ((RANGE_LOW, RANGE_HIGH), (RANGE_VOLTS_LOW, RANGE_VOLTS_HIGH)):
        pairs = [(row[low], row[high]) for row in (old, new) if row[low] is not None]
        out += [min(p[0] for p in pairs), max(p[1] for p in pairs)] if pairs else [None, None]
    return out


def highs_into_daily(record: dict[str, Any], last_day: date) -> bool:
    """The daily series' days that have a kept day range take the day's
    highest level in place of the one held at midnight, once, at the
    upgrade (rules BAT-05, STOR-19). The day ranges are kept for the
    same days as the series, so the history a forecast reads is the new
    measure from the start. Returns whether anything changed."""
    series = record.get(DEV_BATTERY_DAILY)
    if not isinstance(series, list) or not series:
        return False
    highs = {
        row[RANGE_DAY]: float(row[RANGE_HIGH])
        for row in _rows(record) if _level(row[RANGE_HIGH])
    }
    if not highs:
        return False
    changed = False
    before: float | None = None
    for index, day in enumerate(dates_for(record, FAMILY_BATTERY, len(series), last_day)):
        value = series[index]
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            before = None
            continue
        high = highs.get(day.isoformat())
        # A kept high equal to the day before's level may be only the
        # level carried in at midnight, never heard that day: the level
        # held at midnight stays, as before. The level carried in is the
        # one held at the midnight before, never that day's high. A level
        # held that rounds to the high keeps its half step, as the
        # nightly roll does (rule BAT-05).
        if high is not None and high != before and float(round(value)) != high:
            series[index] = high
            changed = True
        before = float(value)
    return changed


def ranges_from_old_lists(record: dict[str, Any], last_day: date) -> bool:
    """Make the three-day lows and highs an older release kept into dated
    rows, the newest on last_day, the day of the last midnight before the
    file was saved, and remove them (rule STOR-19). A day already in the
    rows, as after a return from an older release, keeps its row.
    Returns whether anything was made."""
    lows = record.pop(DEV_BATTERY_RANGE_LOWS, None)
    highs = record.pop(DEV_BATTERY_RANGE_HIGHS, None)
    if (
        not isinstance(lows, list) or not isinstance(highs, list) or len(lows) != len(highs)
        or not lows or not all(_level(v) for v in (*lows, *highs))
    ):
        return False
    rows = _rows(record)
    have = {row[RANGE_DAY] for row in rows}
    made = False
    for back, (low, high) in enumerate(reversed(list(zip(lows, highs, strict=True)))):
        stamp = (last_day - timedelta(days=back)).isoformat()
        if stamp in have or float(low) > float(high):
            continue
        rows.append([stamp, float(low), float(high), None, None])
        made = True
    rows.sort(key=lambda row: row[RANGE_DAY])
    record[DEV_BATTERY_DAY_RANGES] = rows
    return made


def note_after_high(record: dict[str, Any], level: float) -> None:
    """Widen the day's highest level so far and the lowest heard since it
    first appeared (rule BAT-06): the low of a day a cell was changed is
    then the new cell's, not the morning's old readings."""
    found: Any = record.get(DEV_BATTERY_DAY_AFTER_HIGH)
    now = dt_util.utcnow().timestamp()
    if not (isinstance(found, list) and len(found) == 3 and all(_level(v) for v in found)):
        found = None
    if found is None or level > found[0]:
        record[DEV_BATTERY_DAY_AFTER_HIGH] = [level, level, now]
    elif level < found[1]:
        record[DEV_BATTERY_DAY_AFTER_HIGH] = [found[0], level, found[2]]


def rise_low(record: dict[str, Any], high: float) -> tuple[float | None, float | None]:
    """The day's low since its high first appeared, and that moment
    (rule BAT-06). The day's own low where the high was not heard as a
    level of its own, and never below the day's low, so a level held
    for seconds decides nothing."""
    span = battery_day_range(record)
    day_low = float(span[0]) if span is not None else None
    found: Any = record.get(DEV_BATTERY_DAY_AFTER_HIGH)
    if isinstance(found, list) and len(found) == 3 and all(_level(v) for v in found) and found[0] >= high - 0.5:
        low = float(found[1]) if day_low is None else max(float(found[1]), day_low)
        return low, float(found[2])
    return day_low, None


def rise_need(old_high: float, rechargeable: bool) -> float:
    """The rise a new or charged cell must show over the week's highest
    high and highest low: half the room left to 100, a quarter for a
    rechargeable cell, and never under five points (rule BAT-06)."""
    share = BATTERY_RISE_SHARE_RECHARGEABLE if rechargeable else BATTERY_RISE_SHARE
    return max(BATTERY_RISE_FLOOR, (100.0 - old_high) * share)


def week_before(
    record: dict[str, Any], day: date, first: date | None,
    days: int = BATTERY_RISE_WEEK, least: int = BATTERY_RISE_MIN_DAYS,
) -> tuple[float, float, float | None] | None:
    """The highest high, the highest low and the highest voltage of the
    kept days before `day` that belong to the cell in the device, the
    newest `days` of them; None with fewer than `least` (rule BAT-06)."""
    stamp = day.isoformat()
    start = first.isoformat() if first is not None else ""
    rows = [
        row for row in _rows(record)
        if row[RANGE_LOW] is not None and start <= str(row[RANGE_DAY]) < stamp
    ][-days:]
    if len(rows) < least:
        return None
    volts = [float(row[RANGE_VOLTS_HIGH]) for row in rows if _level(row[RANGE_VOLTS_HIGH])]
    return (
        max(float(row[RANGE_HIGH]) for row in rows),
        max(float(row[RANGE_LOW]) for row in rows),
        max(volts) if volts else None,
    )


def battery_rise(record: dict[str, Any]) -> dict[str, Any] | None:
    """The rise being judged, or None; a damaged one reads as none."""
    found = record.get(DEV_BATTERY_RISE)
    return dict(found) if battery_rise_ok(found) else None


class BatteryMixin:
    """Battery: the level threshold and what is tracked."""

    def _roll_battery(self, record: dict[str, Any], device_id: str = "") -> None:
        """The midnight roll: the rise is judged against the days kept
        before this one, and then this day's range is kept and a new day
        starts (rule BAT-06)."""
        try:
            self._roll_battery_day(record, device_id)
        finally:
            # Outside a fold, as a roll run on its own is, the day is
            # yesterday and was heard, as the roll itself takes it.
            folding = getattr(self, "_folding_day", None)
            day = folding or dt_util.as_local(dt_util.utcnow() - timedelta(minutes=1)).date()
            close_battery_day(
                record, day, int(getattr(self, "retention_days", 0) or 0), judge_heard=folding is not None,
            )

    def _roll_battery_day(self, record: dict[str, Any], device_id: str = "") -> None:
        """Append today's battery level to the daily discharge series.

        One point per day, sampled here at the rollover: the value,
        not the delta, so the series is self-describing (89, 89, 88,
        80, 65) and a missed midnight leaves a gap the velocity flag
        can later divide across rather than a false cliff. Only records
        when there is a level to record, so a device without a battery
        keeps an empty series. The trend is judged from this series:
        falling, accelerating and the time left (rule BAT-05).
        """
        level = record.get(DEV_BATTERY_VALUE)
        if level is None:
            return
        # The day's highest level, not the one held at midnight: a cold
        # night or a reading taken as the radio sends pulls a level down
        # for a while, and the highest of the day is the cell's own
        # (rule BAT-05). A day with no range kept keeps the level held.
        high = battery_day_high(record)
        # The day's levels are kept as whole numbers; the level held now
        # keeps its half step when it is that high (rule BAT-02).
        if high is not None and float(round(level)) != high:
            level = high
        day = getattr(self, "_folding_day", None)
        if day is not None:
            # A day the device was not heard measured nothing: the level
            # held is yesterday's, and writing it again would invent a
            # flat day and then a cliff. The day is left out, and its
            # date reads as skipped (rule BAT-05).
            heard = record.get(DEV_LAST_ACTIVITY)
            start = dt_util.start_of_local_day(day).timestamp()
            if not isinstance(heard, (int, float)) or isinstance(heard, bool) or heard < start:
                return
        before = len(record.get(DEV_BATTERY_DAILY) or [])
        replaced_before = record.get(DEV_BATTERY_REPLACED_AT)
        added = False
        try:
            self._roll_battery_level(record, device_id, level)
            # Every way through the roll adds the day's level;
            # at the History days limit it also trims one, so the length
            # alone cannot say a day was added.
            added = True
        finally:
            after = len(record.get(DEV_BATTERY_DAILY) or [])
            if record.get(DEV_BATTERY_REPLACED_AT) != replaced_before:
                # A new cell: its history restarted at the entries
                # carried across, whose dates the split already wrote.
                before = max(0, after - 1)
            added = added or after > before
            if day is not None and (added or after != before):
                day_appended(record, FAMILY_BATTERY, before, after, day, added=added)

    def _roll_battery_level(self, record: dict[str, Any], device_id: str, level: Any) -> None:
        """The battery roll proper, once the day has a level to record."""
        series = record.setdefault(DEV_BATTERY_DAILY, [])
        previous = next(
            (v for v in reversed(series) if isinstance(v, (int, float))),
            None,
        )
        # The older release's one-night candidate gives way to the rise
        # the day ranges judge (rule BAT-06).
        record[DEV_BATTERY_REPLACED_PENDING] = None
        record[DEV_BATTERY_PENDING_HIGH] = None
        day = getattr(self, "_folding_day", None) or dt_util.as_local(
            dt_util.utcnow() - timedelta(minutes=1)
        ).date()
        counted = self._judge_battery_rise(record, device_id, float(level), day)
        if counted is not None:
            self._count_new_cell(record, device_id, counted, float(level), day)
            series = record[DEV_BATTERY_DAILY]
        else:
            self._note_battery_step(record, previous, level)
        series.append(level)
        del series[:-self.retention_days]

    def _cell_first_day(self, record: dict[str, Any], day: date, device_id: str = "") -> date | None:
        """The first day of the cell in the device: its first kept daily
        entry, the day before `day` being the newest, or the day its
        replacement was given or found, whichever is later; None when
        neither is known."""
        series = record.get(DEV_BATTERY_DAILY) or []
        found: list[date] = []
        if series:
            dates = dates_for(record, FAMILY_BATTERY, len(series), day - timedelta(days=1))
            found += dates[:1]
        entry = self._battery_answers().get(device_id) if device_id else None  # type: ignore[attr-defined]
        if isinstance(entry, dict) and isinstance(entry.get("day"), str):
            try:
                found.append(date.fromisoformat(str(entry["day"])[:10]))
            except ValueError:
                pass
        return max(found) if found else None

    def _judge_battery_rise(
        self, record: dict[str, Any], device_id: str, high: float, day: date,
    ) -> date | None:
        """Judge the day that ends now for a new or charged cell (rule
        BAT-06), and return the day the new cell began when one is counted.

        The day's high and its low since the rise must both climb above
        the highest high and the highest low of the week before by
        `rise_need`. Every such rise is asked about, and proof counts it
        at once: the device announcing itself as it starts up again, a
        whole day's lowest voltage BATTERY_VOLTS_PROOF above the week's
        highest, or the device back from an outage at a higher level.
        Under BATTERY_RISE_SURE_BELOW a rise also counts once it has held
        BATTERY_RISE_HOLD_DAYS whole days above the old high, unless it is
        a small rise that is no new high over six weeks, was measured
        against the last two days, or a device of the same model rose the
        same day. A whole day back at or under the old high ends the rise
        and its question. A day whose low has not shown the rise yet is
        judged again on the next day's whole low.
        """
        rise = battery_rise(record)
        span = battery_day_range(record)
        volts_low: Any = record.get(DEV_BATTERY_VOLTS_TODAY_LOW)
        if rise is not None:
            stage = rise["stage"]
            rise_day = date.fromisoformat(rise["day"])
            if stage == "proven":
                if self._updated_near(record, device_id, rise_day):
                    # The device or its bridge was updated: a restart
                    # then is no proof, and the question comes back.
                    rise["stage"] = "ask"
                    record[DEV_BATTERY_RISE] = rise
                    return None
                record[DEV_BATTERY_RISE] = None
                return rise_day
            if stage == "ask":
                if (
                    _level(volts_low) and rise["volts_from"] is not None
                    and float(volts_low) >= float(rise["volts_from"]) + BATTERY_VOLTS_PROOF
                    and rise_day < day
                ):
                    record[DEV_BATTERY_RISE] = None
                    return rise_day
                day_low = float(span[0]) if span is not None else None
                if rise_day < day and high <= float(rise["from"]):
                    # A whole day back at or under the old high: the rise
                    # is gone, and so is the question.
                    record[DEV_BATTERY_RISE] = None
                    return None
                if day_low is not None:
                    rise["low"] = min(float(rise["low"]), day_low)
                if rise["sure"] and rise_day < day:
                    # Whole days with the low and the high above the
                    # old high; a day that falls back starts the count
                    # again, and the question stays.
                    held = day_low is not None and day_low > rise["from"] and high > rise["from"]
                    rise["held"] = min(int(rise["held"]) + 1, BATTERY_RISE_HOLD_DAYS) if held else 0
                    if (
                        rise["held"] >= BATTERY_RISE_HOLD_DAYS
                        and not self._model_rose_same_day(device_id, rise_day)
                        and not self._updated_near(record, device_id, rise_day)
                    ):
                        record[DEV_BATTERY_RISE] = None
                        return rise_day
                record[DEV_BATTERY_RISE] = rise
                return None
            day_low = float(span[0]) if span is not None else None
            held = day_low is not None and day_low > rise["from"] and high > rise["from"]
            # stage "low": the day of the rise held the old cell's
            # readings; this whole day's low decides.
            if day_low is not None and day_low - rise["low_from"] >= rise["need"] and held:
                rise["low"] = day_low
                return self._rise_verdict(record, device_id, rise, day, held_today=True)
            record[DEV_BATTERY_RISE] = None
            return None
        first = self._cell_first_day(record, day, device_id)
        week = week_before(record, day, first)
        if week is None:
            return None
        rechargeable = self._rechargeable(device_id)  # type: ignore[attr-defined]
        old_high, old_low, volts_from = week
        need = rise_need(old_high, rechargeable)
        days = BATTERY_RISE_WEEK
        if high - old_high < need:
            # A cell that collapsed in its last days, then was changed:
            # measured against those days alone, and asked about
            # (rule BAT-06).
            recent = week_before(record, day, first, BATTERY_RISE_RECENT_DAYS, BATTERY_RISE_RECENT_DAYS)
            if recent is None:
                return None
            last = week_before(record, day, first, 1, 1)
            fell = old_high - last[0] if last is not None else 0.0
            if fell < BATTERY_RISE_COLLAPSED and high <= old_high:
                # A small fall, and back to a level of the week: the same
                # battery, warm again.
                return None
            old_high, old_low, _volts = recent
            need = rise_need(old_high, rechargeable)
            if high - old_high < need:
                return None
            days = BATTERY_RISE_RECENT_DAYS
        low, at = rise_low(record, high)
        rise = {
            "day": day.isoformat(), "from": old_high, "low_from": old_low, "need": round(need, 2),
            "high": high, "low": low if low is not None else high, "at": at,
            "stage": "low", "held": 0, "volts_from": volts_from, "days": days, "sure": False,
        }
        if low is None or low - old_low < need:
            record[DEV_BATTERY_RISE] = rise
            return None
        return self._rise_verdict(record, device_id, rise, day, held_today=False)

    def _rise_verdict(
        self, record: dict[str, Any], device_id: str, rise: dict[str, Any], day: date, *, held_today: bool,
    ) -> date | None:
        """A rise both lows and highs show: counted at once when the device
        announced itself as it started up again, otherwise asked about,
        and marked whether holding alone may count it (rule BAT-06)."""
        rise_day = date.fromisoformat(rise["day"])
        if self._joined_for(record, rise_day) and not self._updated_near(record, device_id, rise_day):
            record[DEV_BATTERY_RISE] = None
            return rise_day
        gain = float(rise["high"]) - float(rise["from"])
        series = [float(v) for v in (record.get(DEV_BATTERY_DAILY) or []) if _level(v)]
        # The six weeks before the day of the rise, not the days after it.
        back = (day - rise_day).days
        before = series[:len(series) - back] if back > 0 else series
        six = before[-BATTERY_RISE_GUARD_DAYS:]
        flip = gain < BATTERY_RISE_GUARD_BELOW and bool(six) and float(rise["high"]) <= max(six)
        recent = rise["days"] != BATTERY_RISE_WEEK
        rise["sure"] = not (flip or recent or float(rise["from"]) >= BATTERY_RISE_SURE_BELOW)
        rise["stage"] = "ask"
        rise["held"] = 1 if held_today and rise["sure"] else 0
        record[DEV_BATTERY_RISE] = rise
        return None

    @staticmethod
    def _joined_for(record: dict[str, Any], rise_day: date) -> bool:
        """Whether the device announced itself on the day of the rise or
        the day before it, as a device does when its battery is put back
        (rule BAT-06)."""
        joined = record.get(DEV_BATTERY_JOINED)
        if not _moment(joined):
            return False
        start = dt_util.start_of_local_day(rise_day - timedelta(days=1)).timestamp()
        end = dt_util.start_of_local_day(rise_day + timedelta(days=1)).timestamp()
        return start <= float(joined) < end

    def _updated_near(self, record: dict[str, Any], device_id: str, rise_day: date) -> bool:
        """Whether the device's firmware or its Zigbee2MQTT bridge's version
        changed from the day before the rise on: an update can change how
        the level is worked out, and restarts the device, so neither a
        restart nor holding counts the rise then (rule BAT-06)."""
        since = rise_day - timedelta(days=1)
        firmware = _firmware_day(record)
        if firmware is not None and date.fromisoformat(firmware) >= since:
            return True
        changed_at = getattr(self, "bridge_version_changed_at", None)
        when = changed_at(device_id) if callable(changed_at) and device_id else None
        if when is None:
            return False
        return dt_util.as_local(dt_util.utc_from_timestamp(float(when))).date() >= since

    def _model_rose_same_day(self, device_id: str, rise_day: date) -> bool:
        """Whether another device of the same model rose on the same day:
        a bridge or firmware that changed how the level is worked out
        lifts them all together, so holding alone counts none of them
        (rule BAT-06)."""
        key_of = getattr(self, "_power_key", None)
        if not callable(key_of) or not device_id:
            return False
        key = key_of(device_id)
        if key is None:
            return False
        when = rise_day.isoformat()
        answers = self._battery_answers()  # type: ignore[attr-defined]
        for other, record in (self.data.get(DATA_DEVICES) or {}).items():  # type: ignore[attr-defined]
            if other == device_id or not isinstance(record, dict):
                continue
            rise = battery_rise(record)
            entry = answers.get(other)
            same = (rise is not None and rise["day"] == when) or (
                isinstance(entry, dict) and str(entry.get("day") or "")[:10] == when
            )
            if same and key_of(other) == key:
                return True
        return False

    def note_battery_joined(self, device_id: str, record: dict[str, Any]) -> None:
        """The device announced itself as it started up again, as it does
        when its battery was out: a rise already asked about is proven,
        and one found later on the same day or the next is counted at
        once (rule BAT-06)."""
        record[DEV_BATTERY_JOINED] = dt_util.utcnow().timestamp()
        rise = battery_rise(record)
        if rise is not None and rise["stage"] == "ask":
            rise["stage"] = "proven"
            record[DEV_BATTERY_RISE] = rise

    def note_battery_back(self, device_id: str, record: dict[str, Any], level: float) -> None:
        """A new battery level soon after the device came back from an
        outage: a level the week's highest high is short of by the rise a
        new cell needs is proof of one, and ends the look (rule BAT-06)."""
        today = dt_util.now().date()
        rise = battery_rise(record)
        if rise is not None and rise["stage"] == "ask":
            if level - float(rise["from"]) >= float(rise["need"]):
                rise["stage"] = "proven"
                record[DEV_BATTERY_RISE] = rise
                record[DEV_BATTERY_BACK] = None
            return
        if rise is not None:
            return
        week = week_before(record, today, self._cell_first_day(record, today, device_id))
        if week is None:
            return
        old_high, old_low, volts_from = week
        need = rise_need(old_high, self._rechargeable(device_id))  # type: ignore[attr-defined]
        if level - old_high >= need:
            record[DEV_BATTERY_RISE] = {
                "day": today.isoformat(), "from": old_high, "low_from": old_low, "need": round(need, 2),
                "high": level, "low": level, "at": dt_util.utcnow().timestamp(),
                "stage": "proven", "held": 0, "volts_from": volts_from, "days": BATTERY_RISE_WEEK,
                "sure": False,
            }
            record[DEV_BATTERY_BACK] = None

    def _battery_back_look(self, device_id: str, new_level: bool) -> bool:
        """Whether a level is read as one after an outage (rule BAT-06).

        The level a device comes back with can be the one it went with,
        handed back from memory, and the new battery's own level follows.
        So the old level uses nothing up, and each new one counts for ten
        minutes after the first. The times are not stored: a restart
        starts them again, from the flag that is."""
        now = dt_util.utcnow().timestamp()
        looks = self.__dict__.setdefault("_battery_back_looks", {})
        back, first = looks.get(device_id) or (now, None)
        if now > (back + BATTERY_BACK_WAIT_SECONDS if first is None else first + BATTERY_BACK_LOOK_SECONDS):
            looks.pop(device_id, None)
            return False
        looks[device_id] = (back, now if new_level and first is None else first)
        return True

    def _count_new_cell(
        self, record: dict[str, Any], device_id: str, rise_day: date, level: float, day: date,
    ) -> None:
        """A new or charged cell, counted from the day it began (rule BAT-06).

        The days before it are kept, unread, and the cell in the device
        starts at that day, so nothing learned about its predecessor is
        projected onto it. A person's day given just before stands."""
        series = record.setdefault(DEV_BATTERY_DAILY, [])
        # The newest kept entry is the day before the one ending now.
        dates = dates_for(record, FAMILY_BATTERY, len(series), day - timedelta(days=1))
        # Entries on or after the day the cell began belong to it.
        cut = next((i for i, d in enumerate(dates) if d >= rise_day), len(series))
        carried = series[cut:]
        # The old battery's last level: a midnight can be sure of a change
        # only a day or two after it, when the newest days are the new one's.
        before = next((v for v in reversed(series[:cut]) if _level(v)), level)
        kept_previous: list[Any] = []
        kept_dates: list[Any] = []
        entered = self._battery_answers().get(device_id)  # type: ignore[attr-defined]
        same = self._entered_just_before(device_id, rise_day)  # type: ignore[attr-defined]
        waiting = isinstance(entered, dict) and bool(entered.get("waiting"))
        if same or waiting:
            kept_previous = list(record.get(DEV_BATTERY_DAILY_PREVIOUS) or [])
            kept_dates = dates_for(
                record, FAMILY_BATTERY_PREVIOUS, len(kept_previous),
                (dates[0] if dates else day) - timedelta(days=1),
            )
        record[DEV_BATTERY_DAILY_PREVIOUS] = kept_previous + list(series[:cut])
        set_dates(record, FAMILY_BATTERY_PREVIOUS, kept_dates + dates[:cut])
        set_dates(record, FAMILY_BATTERY, dates[cut:])
        replaced_before = record.get(DEV_BATTERY_REPLACED_AT)
        # When the battery that ends went in, read before this
        # replacement takes its place (rule BAT-08).
        started = self.battery_start(device_id, record)  # type: ignore[attr-defined]
        record[DEV_BATTERY_REPLACED_AT] = dt_util.utcnow().isoformat()
        self._note_detected_replacement(  # type: ignore[attr-defined]
            record, device_id, rise_day, replaced_before,
        )
        # The battery that ended, for the lives log (rule BAT-08). A rise
        # that is the replacement the person already dated is the same
        # battery: its row is written again to their day.
        if same and isinstance(entered, dict):
            self.battery_life_redated(  # type: ignore[attr-defined]
                device_id, record, date.fromisoformat(str(entered["day"])[:10]), started, True,
            )
        else:
            self.battery_life_ended(device_id, record, rise_day, started)  # type: ignore[attr-defined]
        # A fresh cell can change how often a device reports, so the
        # Log-Normal Percentile counts again from here (rule FRZ-05).
        restart_lognormal(record, LOGNORMAL_RESTART_BATTERY)
        # A new battery is measured afresh (rules BAT-02, BAT-09).
        clear_raw_battery(record, "a battery change")
        record[DEV_BATTERY_COARSE_DROPS] = 0
        record[DEV_BATTERY_LOW] = False
        record[DEV_BATTERY_SINCE] = None
        record[DEV_BATTERY_VOLTS_FALLING_SINCE] = None
        record[DEV_BATTERY_RISE] = None
        record[DEV_BATTERY_JOINED] = None
        record[DEV_BATTERY_DAILY] = carried
        self._record_system_event(  # type: ignore[attr-defined]
            SYS_BATTERY_REPLACED,
            scope=SYS_SCOPE_SYSTEM,
            detail=f"{device_id} {float(before):.0f} {level:.0f}",
        )

    @staticmethod
    def _note_battery_step(
        record: dict[str, Any], previous: Any, level: float
    ) -> None:
        """Count a coarse fall, or clear the count on a smaller change.

        A fall of BATTERY_COARSE_STEP points or more from one day to
        the next is counted; any change smaller than that returns the
        cell to smooth, which is also how a cell whose integration
        starts reporting finer is re-evaluated. A day that did not
        change says nothing (rule BAT-09).
        """
        if not isinstance(previous, (int, float)):
            return
        change = level - previous
        if change == 0:
            return
        drops = record.get(DEV_BATTERY_COARSE_DROPS)
        drops = drops if isinstance(drops, int) and not isinstance(drops, bool) else 0
        if abs(change) < BATTERY_COARSE_STEP:
            record[DEV_BATTERY_COARSE_DROPS] = 0
        elif change <= -BATTERY_COARSE_STEP:
            record[DEV_BATTERY_COARSE_DROPS] = drops + 1

    @staticmethod
    def battery_steps(record: dict[str, Any]) -> str:
        """Return how a cell reports: smooth, coarse, never changed, or not enough data.

        Some cells report in 10-point steps, and a trend reads a
        single step as a steep fall. A cell is coarse after two falls of
        five points or more with no smaller change in its retained
        history, which is at least 30 days; a battery that accelerates
        toward empty shows smaller changes on its way down, so it never
        qualifies, and neither does one that has never changed. Its
        forecast is
        withheld from the first such fall, and once coarse it is
        judged against the low threshold alone (rule BAT-09).

        The stored count keeps a second step that lands after the
        first has aged out; the history's own count covers a cell
        whose steps were recorded before the count existed.
        """
        series = tuple(
            value
            for value in (record.get(DEV_BATTERY_DAILY) or [])
            if isinstance(value, (int, float))
        )
        stored = record.get(DEV_BATTERY_COARSE_DROPS)
        if not isinstance(stored, int) or isinstance(stored, bool):
            stored = 0
        key = (series_key(series), stored)
        found = _STEPS_MEMO.get(key)
        if found is None:
            found = _battery_steps_of(series, stored)
            _STEPS_MEMO[key] = found
            while len(_STEPS_MEMO) > SERIES_MEMO_SIZE:
                _STEPS_MEMO.pop(next(iter(_STEPS_MEMO)))
        return found

    @staticmethod
    def _is_battery(ent: er.RegistryEntry) -> bool:
        """Recognize a battery entity from its registry device class.

        Percentage batteries are sensors with device_class battery;
        binary low flags are binary_sensors with device_class battery.
        Chargers, battery_charging flags, and the like carry other
        device classes and are correctly ignored. Foreign batteries, a
        phone's car and its paired watch, arrive on an integration the
        exclude list refuses whole, so no name test is needed here
        (rule BAT-01).
        """
        if str(ent.original_device_class or ent.device_class) != "battery":
            return False
        return ent.entity_id.startswith(("sensor.", "binary_sensor."))

    @property
    def low_thresholds(self) -> dict[str, float]:
        """Each battery type's low line, as set or by default (rule BAT-03)."""
        options = self.entry.options
        return {
            group: float(options.get(key, default))
            for group, (key, default) in LOW_THRESHOLD_KEYS.items()
        }

    def threshold_for(self, device_id: str | None) -> float:
        """The low line this device's battery is judged by: its own, set
        on its page, else its type's, alkaline, lithium and other, or
        rechargeable (rule BAT-03)."""
        own = self.device_low_at(device_id)  # type: ignore[attr-defined]
        if own is not None:
            return float(own)
        return self.low_thresholds[self.battery_group_of(device_id)]  # type: ignore[attr-defined]

    def crossed_words(self, device_id: str | None, when: str = "") -> str:
        """What put a battery on the list, with the line it reached:
        "dropped to its 10% threshold on Dec 26" (rule BAT-03). `when` is
        "on Dec 26" or "at 06:23", or empty where it is not known."""
        line = level_text(self.threshold_for(device_id))
        return f"dropped to its {line} threshold{' ' if when else ''}{when}"

    def reads_above(self, device_id: str | None, level: Any) -> bool:
        """Whether a low battery reads above its threshold now, as a weak
        one does between loads (rule BAT-03)."""
        return bool(level_text(level)) and float(level) > self.threshold_for(device_id)

    def reads_renewed(self, device_id: str | None, level: Any) -> bool:
        """Whether a battery on the list reads past the line a new or
        charged one clears it at (rule BAT-03)."""
        return bool(level_text(level)) and float(level) > self.threshold_for(device_id) + BATTERY_CLEAR_MARGIN

    def battery_level_words(self, device_id: str | None, level: Any) -> str:
        """The level of a low battery as every surface says it: "9%", or
        "9%, 2.4 V" for a coin cell whose voltage is also under 2.9 V, the
        voltage beside the percentage it is listed by (rule BAT-03)."""
        shown = level_text(level)
        if not shown or not device_id:
            return shown
        record = self.data[DATA_DEVICES].get(device_id) or {}  # type: ignore[attr-defined]
        volts = self.coin_volts_under(device_id, record)
        return f"{shown}, {volts} V" if volts else shown

    def coin_volts_under(self, device_id: str, record: dict[str, Any]) -> str | None:
        """A coin cell's resting voltage to a tenth, "2.6", when it is at
        or under its line, else None. To a tenth on every device, so a
        cell just under the line reads 2.9 V everywhere (rule BAT-03)."""
        view = self.resting_volts_view(device_id, record)
        clear = LITHIUM_CLEAR_VOLTS if record.get(DEV_BATTERY_VOLTS_FALLING_SINCE) else 0.0
        if not view or not view["judged"] or view["corrected"] > coin_low_volts(record) + clear:
            return None
        return f"{view['volts']:.1f}"

    def volts_falling_text(self, device_id: str, record: dict[str, Any]) -> str | None:
        """A coin cell's resting voltage to a tenth, "2.6", or None."""
        view = self.resting_volts_view(device_id, record)
        return f"{view['volts']:.1f}" if view else None

    def volts_falling_words(self, device_id: str, record: dict[str, Any]) -> str:
        """What a falling voltage is said as after "battery": "voltage is
        falling, 2.6 V (new 3.0, spent 2.0)" (rule BAT-03)."""
        shown = self.volts_falling_text(device_id, record)
        volts = f", {shown} V" if shown else ""
        return f"voltage is falling{volts} (new {COIN_NEW_VOLTS:.1f}, spent {COIN_SPENT_VOLTS:.1f})"

    def resting_volts(self, device_id: str | None, record: dict[str, Any]) -> float | None:
        """A coin cell's resting voltage as judged: the higher of today's
        highest and the last day's, each corrected for the cold, so a
        reading taken in a transmit's sag or on a frozen night decides
        nothing. None for a device that is not one coin cell, or reports
        no voltage (rule BAT-03)."""
        if not self.coin_cell(device_id):  # type: ignore[attr-defined]
            return None
        view = self.resting_volts_view(device_id, record)
        return view["corrected"] if view else None

    def resting_volts_view(self, device_id: str | None, record: dict[str, Any]) -> dict[str, Any] | None:
        """The resting voltage as read, as corrected for the cold, the
        temperature it was corrected for (None when it was not), and
        whether it judges the battery low, for one coin cell or AA and AAA
        cells with a count. None for any other battery (rule BAT-03)."""
        per_degree = self.volts_per_degree(device_id)  # type: ignore[attr-defined]
        if per_degree is None:
            return None
        heard = [(record.get(DEV_BATTERY_VOLTS_TODAY_HIGH), record.get(DEV_BATTERY_TEMP_AT_VOLTS_HIGH))]
        rows = _rows(record)
        if rows:
            # The last day's highest, with the temperature its evidence row
            # kept at that moment (rule BAT-16).
            day = rows[-1][RANGE_DAY]
            evidence = next((
                row for row in reversed(record.get(DEV_BATTERY_EVIDENCE) or [])
                if isinstance(row, list) and len(row) == 8 and row[0] == day
            ), None)
            heard.append((rows[-1][RANGE_VOLTS_HIGH], evidence[7] if evidence else None))
        best: dict[str, Any] | None = None
        for volts, celsius in heard:
            if not _level(volts):
                continue
            corrected, degrees = corrected_volts(float(volts), celsius, per_degree)
            if best is None or corrected > best["corrected"]:
                best = {"volts": float(volts), "corrected": corrected, "celsius": degrees}
        if best is not None:
            best["judged"] = bool(self.coin_cell(device_id))  # type: ignore[attr-defined]
        return best

    @callback
    def _evaluate_battery(
        self, device_id: str, notify_on_change: bool = False, rejudge: bool = False
    ) -> None:
        """Judge one device's battery against the threshold.

        Flag at or below the threshold; once flagged, stay flagged until
        the battery is replaced or recharged (rule BAT-03). A tired cell
        at rest climbs back a few points and falls again, so only a
        reading past the threshold plus the clear margin, the rise a
        new cell gives, clears it here; a replacement detected at the
        day's end, confirmed or dated by a person clears it as well.

        below-threshold-since: the first crossing stamps the time,
        later evaluations carry it, recovery clears it. It lives in
        storage, so it survives restarts by construction.

        An unavailable or unknown battery value changes nothing: the
        last verdict holds, because liveness is the freeze detector's
        job and a dead reading is not a level reading.

        `rejudge` is a person's change: a line lowered in settings or by
        a battery type set on the device page says a level above it is
        no longer low, so a low cell is then judged by the new line
        alone. A line that moves on its own, as when the type a device
        reports arrives after a restart, never clears it.
        """
        election = self._battery_entity.get(device_id)
        record = self.data[DATA_DEVICES].get(device_id)
        if election is None or record is None:
            return
        battery_entity_id, is_binary = election
        state = self.hass.states.get(battery_entity_id)
        if state is None or state.state in BAD_STATES:
            return

        was_low = bool(record.get(DEV_BATTERY_LOW))
        if is_binary:
            is_low = state.state == "on"
            level = None
        else:
            try:
                level = float(state.state)
            except ValueError:
                return
            if not math.isfinite(level):
                # Infinity and NaN parse as floats and are not levels.
                # A cell reporting -inf sits below every threshold, and
                # the card's int(level) would raise OverflowError
                # (rule BAT-02).
                LOGGER.debug(
                    "Battery reading refused as not a number: %s is %s",
                    battery_entity_id,
                    state.state,
                )
                return
            if not record.get(DEV_BATTERY_RAW_SCALE) and (
                BATTERY_RAW_PROOF < level <= BATTERY_RAW_HIGHEST
            ):
                # Evidence of Zigbee's raw half-percent scale: no
                # percentage exceeds 100. Proof takes a reading over 110
                # on two different days, so a percent device that
                # glitches once is never halved (rule BAT-02).
                today = dt_util.now().date().isoformat()
                first = record.get(DEV_BATTERY_RAW_FIRST_DAY)
                if first is None:
                    record[DEV_BATTERY_RAW_FIRST_DAY] = today
                elif first != today:
                    mark_raw_battery(record)
                    LOGGER.info(
                        "device_sentinel: %s reported %s, over 110 on a "
                        "second day (first on %s), so it reports "
                        "Zigbee's raw battery scale of 0 to 200; its "
                        "readings are halved from now on",
                        battery_entity_id,
                        state.state,
                        first,
                    )
            if record.get(DEV_BATTERY_RAW_SCALE):
                level = level / 2.0
            if not BATTERY_LEVEL_LOWEST <= level <= BATTERY_LEVEL_HIGHEST:
                # Finite, and still not a percentage: ignored, never
                # brought into range, and the last verdict holds
                # (rule BAT-02).
                LOGGER.debug(
                    "device_sentinel: %s reported %s, which is outside "
                    "0 to 100%%; ignored",
                    battery_entity_id,
                    state.state,
                )
                return
            threshold = self.threshold_for(device_id)
            seen = self.__dict__.setdefault("_battery_line_seen", {})
            lowered = rejudge and threshold < seen.get(device_id, threshold)
            seen[device_id] = threshold
            if was_low and lowered:
                is_low = level <= threshold
            elif was_low:
                # Clears only past the threshold plus 25, a new or
                # recharged cell (rule BAT-03): 13.5 percent at a
                # threshold of 10 still reads low.
                is_low = level <= threshold + BATTERY_CLEAR_MARGIN
            else:
                is_low = level <= threshold
            # A coin cell's voltage under 2.9 V is a state of its own,
            # not low: it is near its end whatever its percentage says
            # (rule BAT-03).
            self._judge_volts_falling(device_id, record, is_low)

        previous = record.get(DEV_BATTERY_VALUE)
        new_level = previous != level
        changed = is_low != was_low or new_level
        record[DEV_BATTERY_VALUE] = level
        if record.get(DEV_BATTERY_BACK) and level is not None:
            # A level after an outage the device went into as a whole: a
            # new one that clears the rise a new cell needs is proof of
            # one; the same level says nothing (rule BAT-06).
            if not self._battery_back_look(device_id, new_level):
                record[DEV_BATTERY_BACK] = None
            elif new_level:
                self.note_battery_back(device_id, record, float(level))
        if new_level:
            # The battery's own report of a new level is one moment it
            # was heard holding it, and the day's first sets the level
            # carried in at midnight aside; each later moment the device
            # speaks is another (rule BAT-06). A first level ever heard
            # replaces nothing.
            if _level(previous):
                battery_spoke(record, level)
            else:
                note_battery_sample(record, level)
            # The report is this minute's moment heard (rule BAT-06).
            sampled = getattr(self, "_battery_sampled_at", None)
            if isinstance(sampled, dict):
                sampled[device_id] = dt_util.utcnow().timestamp()
        if is_low and not was_low and self._in_startup_grace():
            # A battery that reads low for the first time inside the
            # startup window is held, not flagged, because at a restart
            # an entity can restore a stale or transient low before its
            # first real reading corrects it. Freeze judgments hold
            # through the same window (rules BAT-03, WATCH-10). A cell
            # that is genuinely low still reads low when the window shuts,
            # and the next evaluation flags it then. A flag already
            # standing from before the restart is untouched: this
            # holds new flags only, so a real low battery never
            # unflags at a reboot.
            record[DEV_BATTERY_VALUE] = level
            if changed:
                self._dirty = True
            return
        if is_low and not was_low:
            # The first low since the last replacement starts the time
            # left running to empty (rule BAT-13). Before the flag is
            # set, so the latch reads the flag's old state.
            if not battery_latched(record):
                record[DEV_BATTERY_FIRST_LOW] = dt_util.utcnow().isoformat()
            record[DEV_BATTERY_LOW] = True
            record[DEV_BATTERY_SINCE] = dt_util.utcnow().isoformat()
            LOGGER.debug(
                "Battery low: %s at %s (threshold %s)",
                battery_entity_id,
                "on" if is_binary else level,
                self.threshold_for(device_id),
            )
        elif was_low and not is_low:
            record[DEV_BATTERY_LOW] = False
            record[DEV_BATTERY_SINCE] = None
            LOGGER.debug(
                "Battery recovered: %s at %s",
                battery_entity_id,
                "off" if is_binary else level,
            )
        if is_low != was_low:
            # A flag flip reaches the list at once, both ways: the
            # item appears the moment the cell crosses the line and
            # deletes the moment it clears the margin. The flip and
            # its since stamp must survive a reboot, so it is
            # critical for the save tier too.
            self._critical = True
            self._sync_problem_list()
        if changed:
            self._dirty = True
            if notify_on_change:
                self._notify()

    @callback
    def _judge_volts_falling(self, device_id: str, record: dict[str, Any], is_low: bool) -> None:
        """Mark or clear a coin cell whose voltage is falling.

        At or under just below 2.9 V, or 2.8 V for a device that reports
        only tenths, and cleared above it by the margin. A cell already
        low by its percentage is low, not falling: one line says both
        (rule BAT-03). A new mark waits out the startup window, as a new
        low does."""
        volts = self.resting_volts(device_id, record)
        was = record.get(DEV_BATTERY_VOLTS_FALLING_SINCE) is not None
        falling = (
            not is_low
            and volts is not None
            and volts <= coin_low_volts(record) + (LITHIUM_CLEAR_VOLTS if was else 0.0)
        )
        if falling == was:
            return
        if falling and self._in_startup_grace():
            return
        record[DEV_BATTERY_VOLTS_FALLING_SINCE] = dt_util.utcnow().isoformat() if falling else None
        self._dirty = True
        self._critical = True
        self._sync_problem_list()

    @callback
    def _evaluate_all_batteries(self, rejudge: bool = False) -> None:
        """Judge every elected battery; used at setup, on options changes
        and when a power answer changes, so a line slid upward flags at
        once and, after a person's change, one slid down below a low cell
        clears it (rule BAT-03)."""
        for device_id in self._battery_entity:
            self._evaluate_battery(device_id, rejudge=rejudge)

    @property
    def battery_low_list(self) -> list[dict[str, Any]]:
        """Return the low list, one row per device, area then name.

        Row shape follows the blueprint contract: name, entity_id,
        area, level, since (below-threshold-since), last_seen (the
        battery entity's own last report), age.

        The blueprint contract's kind field is left out, because
        nothing read it and the problem kinds have one vocabulary
        (rule LIST-02).
        """
        dev_reg = dr.async_get(self.hass)
        rows: list[dict[str, Any]] = []
        for device_id, (entity_id, is_binary) in (
            self._battery_entity.items()
        ):
            # Judgment suppression: the verdict is still computed and
            # stored (observation), it is just never reported here.
            # Battery-only muting stack on top of the global list.
            if (
                device_id in self._muted_devices
                or self._battery_muted(device_id)
            ):
                continue
            record = self.data[DATA_DEVICES].get(device_id)
            if not record or not record.get(DEV_BATTERY_LOW):
                continue
            device = dev_reg.async_get(device_id)
            # Named by the ladder, never the raw id (rule DEV-01).
            device_name = self._device_name(device_id)
            # The area Home Assistant places it in, a child device's
            # parent's when it has none of its own (rule DEV-18).
            area_name = (area_name_of(self.hass, device) if device else None) or "Unassigned"
            state = self.hass.states.get(entity_id)
            since = record.get(DEV_BATTERY_SINCE)
            since_dt = dt_util.parse_datetime(since) if since else None
            rows.append(
                {
                    "name": device_name,
                    "device_id": device_id,
                    "entity_id": entity_id,
                    "area": area_name,
                    "level": record.get(DEV_BATTERY_VALUE),
                    # As every surface says it: the voltage where the
                    # voltage holds the cell low (rule BAT-03).
                    "words": self.battery_level_words(device_id, record.get(DEV_BATTERY_VALUE)),
                    "since": since,
                    "last_seen": (
                        state.last_reported.isoformat()
                        if state and state.last_reported
                        else None
                    ),
                    "age": (
                        dt_util.get_age(since_dt) if since_dt else "unknown"
                    ),
                }
            )
        rows.sort(key=lambda row: (row["area"], row["name"]))
        return rows

    @property
    def battery_falling_list(self) -> list[dict[str, Any]]:
        """The Battery: falling sensor's cells."""
        return self.battery_falling_rows()

    def battery_falling_rows(self, falling: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """Return accelerating cells that reach their target inside Days
        Till Low Warning, and coin cells whose voltage is falling.

        The Battery: falling sensor. A different set from Battery:
        Low and a different question: low is a level that has been
        crossed, falling is a level that is going to be (rule BAT-14).
        Only a cell at or under three times the low threshold is judged
        falling at all, because further up no history yet says when a
        battery will reach it (rule BAT-10). Only a cell speeding up is
        counted here (rule BAT-14).

        Read from the battery rows Battery Trends shows, so the sensor,
        that page and the daily brief cannot disagree about which cells
        are near the end or how long they have. Cells already low are
        absent: they have their own count, and one thing should be
        counted once. `falling` is those rows where a caller has them.
        """
        rows: list[dict[str, Any]] = []
        for row in self._battery_brief_rows(falling):
            left = self.battery_time_left_range(row["days"], row.get("days_far"))  # type: ignore[attr-defined]
            # The clause with its target: "reaches 15% in ..." (rule BAT-13).
            until = self.battery_until_words(row)  # type: ignore[attr-defined]
            clause = until or (f"empty in {left}" if left else None)
            rows.append({
                "device_id": row.get("device_id"),
                "name": row["name"],
                "level": row["level"],
                "per_day": round(row["slope"], 2),
                "left": left,
                "until": until,
                "volts": False,
                "since": None,
                # Every surface says it after "battery" (rule BAT-14).
                "words": "falling and speeding up" + (f", {clause}" if clause else ""),
            })
        # A coin cell whose voltage is falling joins the count, with no
        # time left until there is data to forecast from. An
        # accelerating cell is said once, as accelerating (rule BAT-03).
        listed = {row["device_id"] for row in rows}
        for device_id in list(self._battery_entity):
            record = self.data[DATA_DEVICES].get(device_id) or {}
            since = record.get(DEV_BATTERY_VOLTS_FALLING_SINCE)
            if (
                not since
                or device_id in listed
                or record.get(DEV_BATTERY_LOW)
                or device_id in self._muted_devices
                or self._battery_muted(device_id)
            ):
                continue
            rows.append({
                "device_id": device_id,
                "name": self._device_name(device_id),
                "level": record.get(DEV_BATTERY_VALUE),
                "per_day": None,
                "left": None,
                "until": None,
                "volts": True,
                "since": since,
                "volts_text": self.volts_falling_text(device_id, record),
                "words": self.volts_falling_words(device_id, record),
            })
        return rows

    @property
    def battery_low_count(self) -> int:
        """Return the number of devices currently battery-low."""
        return sum(
            1
            for device_id in self._battery_entity
            if device_id not in self._muted_devices
            and not self._battery_muted(device_id)
            and (self.data[DATA_DEVICES].get(device_id) or {}).get(
                DEV_BATTERY_LOW
            )
        )

    def _battery_muted(self, device_id: str) -> bool:
        """Return whether a device is muted from battery judgment
        only. Device-level, so a battery-entity re-election
        cannot dodge it; the integration test uses the owning domain,
        so one tick covers a whole family of phones. The label test
        reads the device's own labels, which is how a device can be
        muted from battery judgment without opening this dialog
        (rule BAT-04)."""
        options = self.entry.options
        if self._watched.get(device_id) in options.get(
            CONF_BATTERY_MUTED_INTEGRATIONS, []
        ):
            return True
        if self._device_labels.get(device_id, frozenset()) & set(
            options.get(CONF_BATTERY_MUTED_LABELS, [])
        ):
            return True
        if device_id in options.get(CONF_BATTERY_MUTED_DEVICES, []):
            return True
        # A hub's mute covers the devices it controls (rule STACK-09).
        return self.hub_mutes(device_id, self._battery_muted)  # type: ignore[attr-defined]

    @property
    def detected_batteries(self) -> list[dict[str, Any]]:
        """Return every device with an elected battery, for the
        options picker: what you see is what is being judged.

        The plain name: the picker adds the integration once, so a
        name that already carried it would read "(zha) (zha)" (rule
        DEV-04).
        """
        rows = [
            {
                "device_id": device_id,
                "name": self._device_names.get(device_id, device_id),
                "entity_id": entity_id,
                "integration": self._watched.get(device_id, "?"),
                "labels": self._device_labels.get(
                    device_id, frozenset()
                ),
            }
            for device_id, (entity_id, _) in self._battery_entity.items()
        ]
        rows.sort(key=lambda row: row["name"].lower())
        return rows

    @staticmethod
    def _is_battery_percentage(ent: er.RegistryEntry) -> bool:
        """Recognize a battery-percentage sensor, muting the binary
        low flag. The percentage is what feeds the discharge series."""
        if str(ent.original_device_class or ent.device_class) != "battery":
            return False
        return ent.entity_id.startswith("sensor.")
