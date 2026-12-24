# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/battery_projection.py, Version: 0.32.8 (2026-12-23)

"""How a falling cell is read, and when it reaches its target (rules
BAT-12, BAT-13).

Everything here is read from the orange line, the smoothed line the
device page draws through the daily readings (rule BAT-17): at each day
a straight line fitted to the readings 15 days either side, the nearer
ones weighing more, split where more than four days went unheard. The
line already smooths the rough days, so no reading is left out.

- The pace is the line's fall over its last 14 days and over its last
  28 days. The faster of the two is used, so the time left errs early.
- The bounce is how far the readings stray from the line, over the
  last 14 days. A battery near its end swings wider each week: it holds
  its charge at rest and sags each time the device is active.
- To the threshold, the far end is the day the line reaches it at the
  faster pace. The near end is the day the line's low side, the level
  only one reading in ten falls under, reaches it.
- To empty, both ends are read from the dips: a device stops when a dip
  reaches the end, while its usual level is still above it. The far end
  is the day an ordinary dip, the line less one bounce, reaches empty,
  and the near end the day a deep one, less two, does.
- The bounce goes on growing as it has over the last four weeks, so a
  battery that swings wildly gets early ends. The near end is never more
  than half the far end.
- The fall starts at the end of the line, not at today's reading,
  which can be high one day and 0% the next.
- Speeding up: the last 14 days fell at least half as fast again as the
  last 28. A wide, widening swing: the bounce is at least a fifth of the
  level and wider than eight weeks before.
- Worked out once for each history and reading, and kept, so the minute
  check does not pay for it.
"""

from __future__ import annotations

import math
from typing import Any

from .const import (
    BATTERY_BOUNCE_DAYS,
    BATTERY_BOUNCE_LOW_Z,
    BATTERY_BOUNCE_MIN_DAYS,
    BATTERY_DEEP_DIP_Z,
    BATTERY_DIP_Z,
    BATTERY_FALLING_MIN_PACE,
    BATTERY_FIT_MIN_DAYS,
    BATTERY_FIT_WINDOW_DAYS,
    BATTERY_NEAR_SHARE,
    BATTERY_ORANGE_GAP_DAYS,
    BATTERY_ORANGE_HALF_DAYS,
    BATTERY_PACE_LONG_DAYS,
    BATTERY_PACE_SHORT_DAYS,
    BATTERY_SPEEDING_FACTOR,
    BATTERY_SWING_BEFORE_DAYS,
    BATTERY_SWING_SHARE,
    BATTERY_WEEK_DAYS,
)
from .records import SERIES_MEMO_SIZE, series_key

# Days further than this are cut to it and drawn no further: past it
# the arithmetic is guesswork. Over a year is said as "over a year"
# (rule BAT-13).
PROJECTION_LONGEST = 3 * 365
# How many days of history the reading of a cell looks back over: the
# bounce eight weeks before, and its own 14 days, at the most.
ORANGE_LOOKBACK = BATTERY_SWING_BEFORE_DAYS + BATTERY_BOUNCE_DAYS + BATTERY_ORANGE_HALF_DAYS

_MEMO: dict[tuple[Any, ...], dict[str, Any] | None] = {}
_READ_MEMO: dict[tuple[Any, ...], dict[str, Any] | None] = {}


# A stored level is a percentage; anything far outside one is damage, and
# is left out rather than squared into an overflow.
_LEVEL_SANE = 1_000.0


def _heard(series: list[Any]) -> list[tuple[float, float]]:
    return [
        (float(i), float(v)) for i, v in enumerate(series)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
        and abs(v) <= _LEVEL_SANE
    ]


def last_stretch(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The newest run of heard days with no gap of more than four days,
    the part of the orange line that ends today (rule BAT-17)."""
    run: list[tuple[float, float]] = []
    for point in points:
        if run and point[0] - run[-1][0] > BATTERY_ORANGE_GAP_DAYS:
            run = []
        run.append(point)
    return run


def orange_at(points: list[tuple[float, float]], day: float) -> float | None:
    """The orange line at a day: a straight line through the readings 15
    days either side, each weighted by its distance (rule BAT-17), the
    same fit the device page draws."""
    sw = sx = sy = sxx = sxy = 0.0
    for j, v in points:
        d = abs(j - day) / BATTERY_ORANGE_HALF_DAYS
        if d >= 1:
            continue
        w = (1 - d * d * d) ** 3
        sw += w
        sx += w * j
        sy += w * v
        sxx += w * j * j
        sxy += w * j * v
    if sw <= 0:
        return None
    den = sw * sxx - sx * sx
    b = 0.0 if abs(den) < 1e-9 else (sw * sxy - sx * sy) / den
    return (sy - b * sx) / sw + b * day


def _bounce(points: list[tuple[float, float]], first: float, last: float) -> float | None:
    """How far the readings from first to last stray from the line: the
    spread of their misses, or None with fewer than a week of them."""
    misses = []
    for day, value in points:
        if first <= day <= last:
            line = orange_at(points, day)
            if line is not None:
                misses.append(value - line)
    if len(misses) < BATTERY_BOUNCE_MIN_DAYS:
        return None
    mean = sum(misses) / len(misses)
    return math.sqrt(sum((m - mean) ** 2 for m in misses) / len(misses))


def battery_reading(series: list[Any]) -> dict[str, Any] | None:
    """What the orange line says of a cell: where it ends, its paces,
    its bounce, and whether it is falling, speeding up, or swinging wide
    and widening (rules BAT-11, BAT-12). None until 28 of the last 42
    days were heard (rule BAT-10).

    series is the battery history one slot a day ending yesterday, None
    for a day the device was not heard (rule STOR-16).
    """
    window = series[-ORANGE_LOOKBACK - BATTERY_FIT_WINDOW_DAYS:]
    key = series_key(window)
    if key in _READ_MEMO:
        found = _READ_MEMO[key]
        return dict(found) if found is not None else None
    found = _read(window)
    _READ_MEMO[key] = found
    while len(_READ_MEMO) > SERIES_MEMO_SIZE:
        _READ_MEMO.pop(next(iter(_READ_MEMO)))
    return dict(found) if found is not None else None


def _read(window: list[Any]) -> dict[str, Any] | None:
    if len(_heard(window[-BATTERY_FIT_WINDOW_DAYS:])) < BATTERY_FIT_MIN_DAYS:
        return None
    points = last_stretch(_heard(window))
    if len(points) < BATTERY_BOUNCE_MIN_DAYS:
        return None
    end = points[-1][0]
    first = points[0][0]
    level = orange_at(points, end)
    if level is None:
        return None

    def fall(days: int) -> float | None:
        back = max(end - days, first)
        if end - back < BATTERY_PACE_SHORT_DAYS:
            return None
        then = orange_at(points, back)
        return None if then is None else (then - level) / (end - back)

    short = fall(BATTERY_PACE_SHORT_DAYS)
    long = fall(BATTERY_PACE_LONG_DAYS)
    if short is None:
        return None
    if long is None:
        long = short
    faster = max(short, long)
    bounce = _bounce(points, end - BATTERY_BOUNCE_DAYS + 1, end) or 0.0
    gap = BATTERY_PACE_LONG_DAYS
    earlier = _bounce(points, end - gap - BATTERY_BOUNCE_DAYS + 1, end - gap)
    before = _bounce(
        points, end - BATTERY_SWING_BEFORE_DAYS - BATTERY_BOUNCE_DAYS + 1, end - BATTERY_SWING_BEFORE_DAYS
    )
    falling = faster * BATTERY_WEEK_DAYS >= BATTERY_FALLING_MIN_PACE
    return {
        # Where the orange line ends, the newest heard day.
        "level": level,
        "end": end,
        # Points a day, positive for a fall.
        "short": short,
        "long": long,
        "faster": faster,
        "bounce": bounce,
        # The bounce four weeks before, for its growth; eight weeks
        # before, for a widening swing. None where not heard enough.
        "earlier": earlier,
        "before": before,
        "falling": falling,
        "speeding": falling and short > 0 and short >= BATTERY_SPEEDING_FACTOR * max(long, 0.0),
        "swing": (
            level > 0 and bounce >= BATTERY_SWING_SHARE * level
            and before is not None and bounce > before
        ),
    }


def battery_projection(
    series: list[Any], level: float, target: float = 0.0
) -> dict[str, Any] | None:
    """The range of days until a falling cell reaches target, the low
    threshold, or empty for a cell already under it (rule BAT-13).

    Returns None when the orange line cannot be read or is not falling.
    """
    key = (series_key(series[-ORANGE_LOOKBACK - BATTERY_FIT_WINDOW_DAYS:]), round(float(level), 2), round(float(target), 2))
    if key in _MEMO:
        found = _MEMO[key]
        return dict(found) if found is not None else None
    found = _project(series, float(level), float(target))
    _MEMO[key] = found
    while len(_MEMO) > SERIES_MEMO_SIZE:
        _MEMO.pop(next(iter(_MEMO)))
    return dict(found) if found is not None else None


def _project(series: list[Any], level: float, target: float) -> dict[str, Any] | None:
    read = battery_reading(series)
    # Only a falling line reaches its target (rule BAT-11).
    if read is None or not read["falling"]:
        return None
    # The line can run under 0 at its end on a battery reading 0 for days;
    # no charge is less than none.
    start = max(0.0, read["level"])
    pace = read["faster"]
    room = start - target
    # Days from the end of the line to today: the line ends on the newest
    # heard day, and the newest slot is yesterday.
    ago = float(min(len(series), ORANGE_LOOKBACK + BATTERY_FIT_WINDOW_DAYS) - read["end"])
    if room <= 0:
        far_line = near_line = 0.0
    else:
        # The readings' low side widens as the bounce has grown over the
        # last four weeks.
        earlier = read["earlier"]
        growth = max(0.0, (read["bounce"] - earlier) / BATTERY_PACE_LONG_DAYS) if earlier is not None else 0.0

        def reached(times: float) -> float:
            # The day the line less this many bounces reaches the target.
            return max(0.0, (room - times * read["bounce"]) / (pace + times * growth))

        # To empty, by the dips; to the threshold, by the line and its
        # low side (rule BAT-13).
        empty = target <= 0
        far_line = reached(BATTERY_DIP_Z if empty else 0.0)
        near_line = min(reached(BATTERY_DEEP_DIP_Z if empty else BATTERY_BOUNCE_LOW_Z), far_line)
    # Said from today, held to the longest said.
    far_day = min(max(0.0, far_line - ago), PROJECTION_LONGEST)
    near_day = min(max(0.0, near_line - ago), far_day)
    if near_day > BATTERY_NEAR_SHARE * far_day:
        near_day = BATTERY_NEAR_SHARE * far_day
        near_line = near_day + ago
    near_slope = -room / max(near_line, 0.5) if room > 0 else 0.0
    far_slope = -room / max(far_line, 0.5) if room > 0 else 0.0
    return {
        "curved": False,
        "level": level,
        # The end of the orange line, where the time left and the chart's
        # future start (rule BAT-13), and how many days before today it is.
        "start": round(start, 2),
        "from_ago": round(ago, 1),
        # Where the time left ends: the low threshold, or 0 for a cell
        # already under it.
        "target": target,
        "near": round(near_day, 1),
        "far": round(far_day, 1),
        "centre": round(far_day, 1),
        # Points a week, positive for a fall: the faster pace, which the
        # sentence above the chart says (rule BAT-12).
        "pace": round(pace * BATTERY_WEEK_DAYS, 1),
        "bounce": round(read["bounce"], 2),
        # Each end's path from the start, start + slope d + curve d², d in
        # days from the end of the line, so the chart draws what was
        # worked out rather than working it again.
        "near_path": [round(near_slope, 5), 0.0],
        "far_path": [round(far_slope, 5), 0.0],
    }


def accelerating_pace(series: list[Any]) -> float | None:
    """The fall over the last 14 days, points a week, when the cell is
    falling and speeding up, or None (rule BAT-12)."""
    read = battery_reading(series)
    if read is None or not read["speeding"]:
        return None
    return read["short"] * BATTERY_WEEK_DAYS


def time_left_range(near: float, far: float | None) -> str:
    """The range in words, as time left is said (rule BAT-13).

    "under a week", "about 4 to 5 weeks", "about 8 to 11 weeks", "about
    13 to 15 weeks", "about 9 weeks to 4 months", "about 3 to 4 months",
    "about 8 months to over a year", "about a year or more", "over a
    year". Each end is said in its own unit, so a near end inside Days
    Till Low never reads as months; an end that never empties reads as
    over a year. A near end under 13 weeks is said in weeks, and so is a
    far end beside it under four months, so no range says one span
    twice, as "about 8 weeks to 2 months" would.
    """
    near = max(0.0, near)
    far_days = PROJECTION_LONGEST + 1 if far is None else max(far, near)
    if far_days < BATTERY_WEEK_DAYS:
        return "under a week"
    if near > 365:
        return "over a year"
    month = 30.4

    def unit(days: float) -> tuple[int, str]:
        if days < 13 * BATTERY_WEEK_DAYS:
            return max(1, round(days / BATTERY_WEEK_DAYS)), "weeks"
        return max(1, round(days / month)), "months"

    def said(count: int, name: str) -> str:
        return f"{count} {name}" if count != 1 else f"1 {name[:-1]}"

    low, low_unit = unit(near)
    low_words = "under a week" if near < BATTERY_WEEK_DAYS else None
    if far_days > 365:
        if low_unit == "months" and low >= 12:
            # Not "about 12 months to over a year".
            return "about a year or more"
        start = low_words or f"about {said(low, low_unit)}"
        return f"{start} to over a year"
    high, high_unit = unit(far_days)
    if low_words:
        if high_unit == "weeks" and high <= 1:
            return "about 1 week"
        return f"under a week to about {said(high, high_unit)}"
    if low_unit != high_unit and high < 4:
        # A far end under four months next to a near end in weeks is
        # said in weeks too: "13 weeks to 3 months" says one span twice.
        high, high_unit = max(low, round(far_days / BATTERY_WEEK_DAYS)), low_unit
    if low_unit != high_unit and high * month <= low * BATTERY_WEEK_DAYS:
        # Months that round below the near end in weeks would read
        # backwards ("9 weeks to 2 months"): both ends in weeks then.
        high, high_unit = max(low, round(far_days / BATTERY_WEEK_DAYS)), low_unit
    if low_unit == high_unit:
        high = max(low, high)
        return f"about {said(low, low_unit)}" if low == high else f"about {low} to {high} {low_unit}"
    return f"about {said(low, low_unit)} to {said(high, high_unit)}"
