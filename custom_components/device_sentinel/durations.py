# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: durations.py, Version: 0.30.13 (2026-11-28)

"""A duration in the words a person reads, and in a table cell.

Hours lose their meaning past a couple of days: "1485.3h" tells a
person nothing they can use. Past two days a duration reads
in days, and past a week and a half in weeks, in halves, rounded down
so the number is never larger than the truth (rule GEN-09).

    60 hours   2 and a half days
    10 days    10 days
    11 days    a week and a half
    43 days    6 weeks
    62 days    8 and a half weeks

Below two days a table cell reads in the compact form, minutes then
hours (`compact_span`), which is the scale a rhythm is read
at; a sentence keeps the words above.
"""

from __future__ import annotations

from math import floor, isfinite

DAY = 86400.0
WEEK = 7 * DAY
# Two days: where hours stop being the scale a person reads.
LONG_SPAN_SECONDS = 2 * DAY
# A week and a half: where days stop and weeks begin.
WEEK_SPAN_SECONDS = 1.5 * WEEK


def _halves(value: float, noun: str) -> str:
    """Return the value in halves, rounded down, in words."""
    halves = int(value * 2)
    whole, half = divmod(halves, 2)
    if not half:
        return f"{whole} {noun}{'' if whole == 1 else 's'}"
    if whole == 0:
        return f"half a {noun}"
    if whole == 1:
        return f"a {noun} and a half"
    return f"{whole} and a half {noun}s"


def long_span(seconds: float) -> str:
    """Return a duration of two days or more, in days or weeks.

    A value that is not a real number reads as unknown rather than
    raising. Storage refuses a non-finite number, so this
    guards the paths that never touch a file.
    """
    if not isfinite(seconds):
        return "?"
    seconds = max(0.0, seconds)
    if seconds >= WEEK_SPAN_SECONDS:
        return _halves(seconds / WEEK, "week")
    return _halves(seconds / DAY, "day")


def _nearest(value: float) -> int:
    """The nearest whole number, a half rounding up, as the dashboard's
    Math.round does, so a report and the dashboard never differ by one
    (2.5h reads 3h in both).
    """
    return int(floor(value + 0.5))


def compact_span(seconds: float, cap: float | None = None) -> str:
    """A duration for a table cell or a short phrase: 45s, 45m, 17h,
    1 day 17h, 2 weeks, 9 and a half weeks.

    The one style, the dashboard's too, so the same length never reads
    "1062s", "18m" and "0.3h" in different places, and no length carries
    a decimal (rule GEN-09): seconds under ninety, minutes under an hour,
    whole hours under a day, days and hours under a week, then weeks in
    halves.

    A gap held at the retention reads "more than" it when the cap is
    given (rule FRZ-13). A value that is not a real number reads as
    unknown rather than raising.
    """
    if not isfinite(seconds):
        return "?"
    seconds = max(0.0, seconds)
    if cap is not None and seconds >= cap:
        return f"more than {cap / DAY:.0f} days"
    if seconds < 90:
        return f"{_nearest(seconds)}s"
    minutes = _nearest(seconds / 60)
    if minutes < 60:
        return f"{minutes}m"
    hours = _nearest(seconds / 3600)
    if hours < 24:
        return f"{hours}h"
    if hours < 168:
        days, rest = divmod(hours, 24)
        return f"{days} {'day' if days == 1 else 'days'}" + (f" {rest}h" if rest else "")
    # From 167.5 hours a length rounds to a week; it never reads "half
    # a week" (rule GEN-09).
    return _halves(max(seconds / WEEK, 1.0), "week")
