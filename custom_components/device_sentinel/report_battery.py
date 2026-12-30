# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: report_battery.py, Version: 0.33.8 (2026-12-30)

"""Which cells are going to be low: the rows, rates and forecast.

The dashboard's Battery Trends tab, the Battery: falling sensor, the
Problem List and the brief read the rows kept here (rule BAT-18).

One of the report modules, split by report rather than by reader,
because one writer produces both kinds and the shared helpers serve
both (rule CODE-11).

Still a file split rather than a boundary. These methods are mixed
into the coordinator and read its state freely, so `self` is the
coordinator throughout and nothing here stands alone.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any


from .battery_level import level_text
from .battery_projection import battery_projection, battery_reading, time_left_range
from homeassistant.util import dt as dt_util

from .daily_dates import FAMILY_BATTERY, on_calendar
from .const import (
    BATTERY_FIT_MIN_DAYS,
    BATTERY_FIT_WINDOW_DAYS,
    BATTERY_WEEK_DAYS,
    BATTERY_WEEKS_SHOWN,
    READING_ACCELERATING,
    READING_FALLING,
    BATTERY_STEPS_SMOOTH,
    BATTERY_LEFT_BANDS,
    BATTERY_LEFT_BEYOND,
    BATTERY_READABLE_MAX,
    BATTERY_REPORT_CEILING_FACTOR,
    CONF_BATTERY_DAYS,
    DATA_DEVICES,
    DEFAULT_BATTERY_DAYS,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    FORECAST_SILENT_DAYS,
    FREEZE_CATEGORY_FROZEN,
    FREEZE_CATEGORY_UNAVAILABLE,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_FIRST_LOW,
    DEV_BATTERY_LOW,
    DEV_BATTERY_REPLACED_AT,
    DEV_BATTERY_SINCE,
    DEV_BATTERY_VALUE,
)


def battery_weeks(series: list[float | None], count: int = BATTERY_WEEKS_SHOWN) -> list[float | None]:
    """Return the average level of each of the last whole weeks,
    oldest first, at most count of them.

    The weeks are counted back from the newest day, so the last is
    always the seven days just folded. A week not yet whole is left
    out rather than averaged over fewer days.
    """
    weeks: list[float | None] = []
    end = len(series)
    while end >= BATTERY_WEEK_DAYS and len(weeks) < count:
        week = series[end - BATTERY_WEEK_DAYS:end]
        # The series is laid out one slot a day: a day the device was
        # not heard is None, and a week averages the days it measured,
        # or has no average at all (rule BAT-05).
        measured = [v for v in week if isinstance(v, (int, float)) and not isinstance(v, bool)]
        weeks.append(sum(measured) / len(measured) if measured else None)
        end -= BATTERY_WEEK_DAYS
    weeks.reverse()
    return weeks


def battery_calendar(record: dict[str, Any]) -> list[Any]:
    """A device's battery history laid out one slot a day, ending
    yesterday: a day the device was not heard is an empty slot, so a
    fall is measured over the days it really took (rule STOR-16).
    The one way every reader gets a battery series."""
    end = dt_util.as_local(dt_util.utcnow() - timedelta(days=1)).date()
    return on_calendar(record, FAMILY_BATTERY, list(record.get(DEV_BATTERY_DAILY) or []), end)


def _moment(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def battery_latched(record: dict[str, Any]) -> bool:
    """Whether the cell has been judged low since its last replacement
    (rule BAT-13). A cell low now counts even before its first-low time
    is written, as one already low before that time was kept is."""
    if record.get(DEV_BATTERY_LOW):
        return True
    first = _moment(record.get(DEV_BATTERY_FIRST_LOW))
    if first is None:
        return False
    replaced = _moment(record.get(DEV_BATTERY_REPLACED_AT))
    return replaced is None or first > replaced


def battery_heard_days(series: list[Any]) -> int:
    """How many of the last 42 days hold a reading (rule BAT-10)."""
    return sum(
        1 for value in series[-BATTERY_FIT_WINDOW_DAYS:]
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    )


def battery_trend(
    series: list[float], level: float, smooth: bool, ceiling: float | None = None
) -> dict[str, Any]:
    """Everything the screens and the rules say about a cell's trend.

    Nothing is judged until the cell has been heard on at least 28 of
    the last 42 days, because a shorter history gives a new battery a
    time left from two weeks of readings (rule BAT-10).

    Read from the orange line (`battery_reading`): falling when it falls
    at least half a point a week at the faster of its 14-day and 28-day
    paces (rule BAT-11); speeding up, the reading "accelerating", when
    the 14-day pace is at least half as fast again as the 28-day one
    (rule BAT-12); level otherwise. Either needs a cell that reports in
    small steps (a coarse cell is judged against the low threshold
    alone), and at or under the ceiling, three times
    the low threshold: above it the weeks are kept and nothing is judged
    (rule BAT-10). The pace is the faster one, for every reading.
    """
    weeks = battery_weeks(series)
    trend: dict[str, Any] = {
        "weeks": weeks,
        # Today's reading, for the words that say which side of the line
        # it is on (rule BAT-12).
        "now": level,
        "reading": "",
        "pace": None,
        "fit": None,
        # Judged, and level: neither falling nor speeding up.
        "level": False,
        # The readings' swing wide and widening (rule BAT-12), and its
        # size now and eight weeks before, in points.
        "swing": False,
        "bounce": None,
        "bounce_before": None,
    }
    # A reading of 0 is judged as every other reading is: a battery near its end sags
    # to 0 under load and climbs back, and is empty only when its device
    # stops reporting (rule BAT-15).
    if not smooth or level < 0:
        return trend
    if ceiling is not None and level > ceiling:
        return trend
    if battery_heard_days(series) < BATTERY_FIT_MIN_DAYS:
        return trend
    read = battery_reading(series)
    if read is None:
        return trend
    trend.update(
        swing=bool(read["swing"]),
        bounce=read["bounce"],
        bounce_before=read["before"],
    )
    if read["speeding"]:
        trend.update(reading=READING_ACCELERATING, pace=read["faster"] * BATTERY_WEEK_DAYS)
    elif read["falling"]:
        trend.update(reading=READING_FALLING, pace=read["faster"] * BATTERY_WEEK_DAYS)
    else:
        trend["level"] = True
    return trend


def battery_month_drop(series: list[float]) -> float | None:
    """Points lost from the first to the last of the last four weekly
    averages, positive for a fall; None with under four weeks."""
    weeks = battery_weeks(series, 4)
    if len(weeks) < 4:
        return None
    averaged = [w for w in weeks if w is not None]
    if len(averaged) < 2:
        return None
    return averaged[0] - averaged[-1]


def battery_stopped(record: dict[str, Any], now: float) -> bool:
    """Whether the device has been unavailable or frozen for two days or
    more: its battery is taken as empty, as forecasts to empty are scored
    (rule BAT-15). A reading of 0 from a device still reporting is not."""
    since = record.get(DEV_FROZEN_SINCE)
    return (
        record.get(DEV_FROZEN_CATEGORY) in (FREEZE_CATEGORY_UNAVAILABLE, FREEZE_CATEGORY_FROZEN)
        and isinstance(since, (int, float)) and not isinstance(since, bool)
        and now - float(since) >= FORECAST_SILENT_DAYS * 86400
    )


def battery_quiet(trend: dict[str, Any]) -> dict[str, Any]:
    """A stopped device's trend: its weeks kept, nothing read from them,
    since its battery is taken as empty (rule BAT-15)."""
    return {**trend, "reading": "", "pace": None, "level": False, "swing": False}


def battery_words(trend: dict[str, Any], low: bool, below: bool = True) -> str:
    """A cell's reading in a few words, every part that was found said
    together (rule BAT-12): "Falling", "Falling, speeding up", "Stable",
    "Below the threshold and falling", "Below the threshold, falling and
    speeding up", "Below the threshold but stable". A low cell that has
    climbed back over the line says "Crossed the threshold" in their
    place, since it stays low until it is replaced (rule BAT-03). A cell
    not judged says only that part, or nothing."""
    reading = trend.get("reading")
    lead = ("Below the threshold" if below else "Crossed the threshold") if low else ""
    if reading == READING_ACCELERATING:
        return f"{lead}, falling and speeding up" if lead else "Falling, speeding up"
    if reading == READING_FALLING:
        return f"{lead} and falling" if lead else "Falling"
    if trend.get("level"):
        # "Level" is the battery's percentage, so no change is "stable"
        # (rule BAT-12).
        return f"{lead} but stable" if lead else "Stable"
    return lead


def _points(value: float, other: float | None = None) -> str:
    """A swing in points, whole unless it would read the same as the
    other swing beside it."""
    whole = round(value)
    if other is not None and round(other) == whole:
        return f"{value:.1f} points"
    return "1 point" if whole == 1 else f"{whole} points"


def battery_sentence(
    trend: dict[str, Any],
    projection: dict[str, Any] | None = None,
    threshold: float | None = None,
    low: bool = False,
) -> str:
    """What the device page says under its table (rule BAT-12): the
    reading with its pace, why a wide, widening swing matters, and when
    the battery is expected to reach its target. Empty for a cell that
    is neither falling nor below its threshold.

    "Battery charge is below the 10% threshold and falling, about 2.1
    points a week and speeding up. Its readings swing about 3 points
    from average, up from about 1 point eight weeks ago. A battery near
    its end does this: it holds its charge at rest but sags each time
    the device is active. Expected empty in about 1 to 3 weeks."
    """
    reading = trend.get("reading")
    pace = trend.get("pace")
    falling = reading in (READING_ACCELERATING, READING_FALLING) and isinstance(pace, (int, float))
    if not falling and not (low and trend.get("level")):
        return ""
    shown = None
    if isinstance(threshold, (int, float)):
        shown = int(threshold) if float(threshold).is_integer() else threshold
    line = f"the {shown}% threshold" if shown is not None else "the threshold"
    # A low cell back over the line crossed it, and stays low until it is
    # replaced (rule BAT-03).
    under = isinstance(threshold, (int, float)) and isinstance(trend.get("now"), (int, float)) \
        and trend["now"] > threshold
    below = f"crossed {line} and is" if under else f"is below {line}"
    if not falling:
        return f"Battery charge crossed {line} and is stable." if under else f"Battery charge is below {line} but stable."
    rate = f"about {pace:.1f} points a week"
    if reading == READING_ACCELERATING:
        rate += " and speeding up"
    lead = (f"Battery charge {below} falling" if under else f"Battery charge {below} and falling") if low \
        else "Battery charge is falling"
    parts = [f"{lead}, {rate}."]
    bounce, before = trend.get("bounce"), trend.get("bounce_before")
    if trend.get("swing") and isinstance(bounce, (int, float)) and isinstance(before, (int, float)):
        parts.append(
            f"Its readings swing about {_points(bounce, before)} from average, "
            f"up from about {_points(before, bounce)} eight weeks ago. A battery near its end does this: "
            "it holds its charge at rest but sags each time the device is active."
        )
    if projection:
        left = time_left_range(projection["near"], projection.get("far"))
        target = projection.get("target")
        if isinstance(target, (int, float)) and target > 0:
            aim = int(target) if float(target).is_integer() else target
            parts.append(f"Expected to reach {aim}% in {left}.")
        else:
            parts.append(f"Expected empty in {left}.")
    return " ".join(parts)


class BatteryReportMixin:
    """Which cells are going to be low: the rows, rates and forecast."""

    @staticmethod
    def _battery_slope(levels: list[float]) -> float:
        """Return points lost per day, as a median of pairwise slopes.

        Theil-Sen rather than a least-squares fit, because the shape
        this has to survive is a cell sagging under load and
        recovering: a cell can drop ten points and come back eight and
        a half the next day. A fit is dragged by both. A median of every
        pairwise slope puts them in the tails and returns what the
        other pairs agree on.

        Negative means falling, which is the ordinary direction.
        """
        n = len(levels)
        if n < 2:
            return 0.0
        slopes = [
            (levels[j] - levels[i]) / (j - i)
            for i in range(n)
            for j in range(i + 1, n)
        ]
        slopes.sort()
        middle = len(slopes) // 2
        if len(slopes) % 2:
            return slopes[middle]
        return (slopes[middle - 1] + slopes[middle]) / 2.0

    def _battery_rows(self) -> dict[str, list[dict[str, Any]]]:
        """Sort every watched cell into what Battery Trends has to say.

        Five groups, because five different things are true and one
        table cannot hold them: falling with a projection, low
        against the threshold, flat, unreadable, and devices with no
        battery at all (rule BAT-18).

        Muted devices are absent entirely. Nothing here tries to
        detect a rechargeable, because a rule watching for a jump back
        up flags a coin cell that reports one high reading while
        catching nothing muting has not caught first.
        """
        falling: list[dict[str, Any]] = []
        low: list[dict[str, Any]] = []
        flat: list[dict[str, Any]] = []
        unreadable: list[dict[str, Any]] = []
        absent: list[dict[str, Any]] = []
        for device_id, record in self.watched_records():
            if device_id in self._muted_devices:
                continue
            if self._battery_muted(device_id):
                continue
            level = record.get(DEV_BATTERY_VALUE)
            name = self._device_name(device_id)
            if level is None:
                absent.append({"device_id": device_id, "name": name})
                continue
            row = {
                # Carried so the Battery: falling sensor can name the
                # device in an automation rather than only in prose
                # (rule BAT-14).
                "device_id": device_id,
                "name": name,
                "level": float(level),
                "low": bool(record.get(DEV_BATTERY_LOW)),
                "since": record.get(DEV_BATTERY_SINCE),
            }
            if row["level"] > BATTERY_READABLE_MAX:
                unreadable.append(row)
                continue
            series = battery_calendar(record)
            row["series"] = series
            # A cell that reports in coarse steps, or has fallen by one
            # such step and not yet shown which it is, is not
            # forecast: it is judged against the low threshold alone
            # (rule BAT-09).
            row["steps"] = self.battery_steps(record)
            trend = battery_trend(
                series, row["level"], row["steps"] == BATTERY_STEPS_SMOOTH,
                self.battery_ceiling_for(device_id),
            )
            if battery_stopped(record, dt_util.utcnow().timestamp()):
                trend = battery_quiet(trend)
            row["weeks"] = trend["weeks"]
            row["reading"] = trend["reading"]
            row["fit"] = trend["fit"]
            # Every part of the reading said together, and whether its
            # readings swing wide and widening (rule BAT-12).
            row["reading_words"] = battery_words(
                trend, row["low"], row["level"] <= self.threshold_for(device_id)  # type: ignore[attr-defined]
            )
            row["swing"] = trend["swing"]
            if trend["reading"] and trend["pace"]:
                # The Problem List's forecast item and the Battery:
                # Falling sensor read a rate per day and days left. The
                # days are a range, curved where the fall is speeding
                # up; the near end decides Days Till Low (rule BAT-13).
                # A cell with too few heard days for the fit keeps its
                # straight pace, one figure.
                row["slope"] = -trend["pace"] / BATTERY_WEEK_DAYS
                target = self.battery_target(row["level"], record, device_id)
                row["target"] = target
                straight = (row["level"] - target) / (trend["pace"] / BATTERY_WEEK_DAYS)
                projection = battery_projection(series, row["level"], target)
                row["projection"] = projection
                row["days"] = projection["near"] if projection else straight
                row["days_far"] = (
                    projection["far"] if projection else straight
                )
                falling.append(row)
            elif not row["low"]:
                flat.append(row)
            if row["low"]:
                low.append(row)
        falling.sort(key=lambda r: r["days"])
        low.sort(key=lambda r: r["level"])
        flat.sort(key=lambda r: r["level"])
        return {
            "falling": falling,
            "low": low,
            "flat": flat,
            "unreadable": unreadable,
            "absent": sorted(absent, key=lambda r: r["name"] or ""),
        }

    def battery_trend_summary(self, record: dict[str, Any], device_id: str | None = None) -> dict[str, Any] | None:
        """A cell's weekly averages and trend, for the diagnostics
        download, so a capture shows the rule working without opening
        the dashboard. None for a device with no readable battery."""
        level = record.get(DEV_BATTERY_VALUE)
        if not isinstance(level, (int, float)) or not 0 <= level <= BATTERY_READABLE_MAX:
            return None
        series = battery_calendar(record)
        trend = battery_trend(
            series, float(level), self.battery_steps(record) == BATTERY_STEPS_SMOOTH,  # type: ignore[attr-defined]
            self.battery_ceiling_for(device_id),
        )
        return {
            # A week the device was never heard has no average, and
            # rounding it would fail the whole download.
            "weeks": [round(week, 2) if week is not None else None for week in trend["weeks"]],
            "reading": trend["reading"],
            "pace_per_week": round(trend["pace"], 2) if trend["pace"] else None,
        }

    def battery_reading_words(self, device_id: str) -> tuple[str, bool]:
        """A cell's reading words, and whether its readings swing wide and
        widening, as the device page says them (rule BAT-12). ("", False)
        for a device with no readable battery."""
        record = self.data[DATA_DEVICES].get(device_id) or {}  # type: ignore[attr-defined]
        level = record.get(DEV_BATTERY_VALUE)
        if not isinstance(level, (int, float)) or isinstance(level, bool) or not 0 <= level <= BATTERY_READABLE_MAX:
            return "", False
        trend = battery_trend(
            battery_calendar(record), float(level),
            self.battery_steps(record) == BATTERY_STEPS_SMOOTH,  # type: ignore[attr-defined]
            self.battery_ceiling_for(device_id),
        )
        if battery_stopped(record, dt_util.utcnow().timestamp()):
            trend = battery_quiet(trend)
        below = float(level) <= self.threshold_for(device_id)  # type: ignore[attr-defined]
        return battery_words(trend, bool(record.get(DEV_BATTERY_LOW)), below), bool(trend["swing"])

    def battery_target(
        self, level: float, record: dict[str, Any] | None = None, device_id: str | None = None
    ) -> float:
        """Where a cell's time left ends: its battery type's low threshold,
        the level a person acts on and can see arrive; 0 for a cell at or
        under it, and for one judged low since its last replacement, even
        if it reads above the threshold again (rules BAT-03, BAT-13)."""
        threshold = float(self.threshold_for(device_id))  # type: ignore[attr-defined]
        if level <= threshold or (record is not None and battery_latched(record)):
            return 0.0
        return threshold

    def battery_ceiling_for(self, device_id: str | None) -> float:
        """The level at or under which a cell is judged falling and given
        a time left: three times its type's low threshold (rule BAT-10)."""
        return BATTERY_REPORT_CEILING_FACTOR * self.threshold_for(device_id)  # type: ignore[attr-defined]

    def _battery_days(self) -> float:
        """Return how far ahead a falling cell is called out."""
        return float(
            self.entry.options.get(
                CONF_BATTERY_DAYS, DEFAULT_BATTERY_DAYS
            )
        )

    @staticmethod
    def battery_time_left_range(near: float, far: float | None) -> str:
        """The time left as a range, in the bands' words (rule BAT-13)."""
        return time_left_range(near, far)

    def battery_until_words(self, row: dict[str, Any]) -> str:
        """What a falling cell's time left reaches, with the range: "reaches
        15% in about 3 to 5 weeks", or "empty in ..." for a cell already
        under the threshold (rule BAT-13)."""
        left = self.battery_time_left_range(row["days"], row.get("days_far"))
        target = row.get("target")
        if isinstance(target, (int, float)) and target > 0:
            shown = int(target) if float(target).is_integer() else target
            return f"reaches {shown}% in {left}"
        return f"empty in {left}"

    @staticmethod
    def battery_time_left(days: float) -> str:
        """Return how long is left, in words rather than a number.

        A projection can move by about forty percent in an afternoon.
        The same relative error on a device reading 1122 days puts the
        truth between 670 and 1570, so a number claims a precision it
        does not have while words do not (rule BAT-13). Bands widen
        with distance, which is how the error behaves.
        """
        for limit, words in BATTERY_LEFT_BANDS:
            if days <= limit:
                return words
        return BATTERY_LEFT_BEYOND

    def _battery_brief_rows(self, falling: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """Return the accelerating cells close enough to warn about.

        The full warning, the Problem List, the phone, the brief and the
        Battery: falling sensor, goes only to a cell speeding up whose
        near end is inside Days Till Low (rule BAT-14). A warning on a
        cell falling at a steady pace comes true about half the time,
        since most rest between steps, and one on an accelerating cell
        85 percent. The report's own table is unfiltered on purpose, and
        a cell already under the threshold is left out, since it has its
        own row.
        """
        return [
            row
            for row in (self._battery_rows()["falling"] if falling is None else falling)
            if row["reading"] == READING_ACCELERATING
            and row["days"] <= self._battery_days() and not row["low"]
        ]

    def battery_watch_rows(self) -> list[dict[str, Any]]:
        """The cells falling at a steady pace whose near end is inside
        Days Till Low: listed as Batteries to Watch in the brief and on
        Battery Trends, with no push and no Problem List item (rule BAT-14)."""
        return [
            row
            for row in self._battery_rows()["falling"]
            if row["reading"] != READING_ACCELERATING
            and row["days"] <= self._battery_days() and not row["low"]
        ]

    def _format_battery_cell(self, record: dict[str, Any], device_id: str | None = None) -> str:
        """Render the battery as a level and its recent trend.

        Ninety daily levels will not fit in a table cell and would not
        be read if they did. What this column is for is whether a cell
        is falling and how fast, which is the level plus two changes:
        over the last week and over the last month.

        Each figure appears only once there is history to support it,
        so a fresh install shows a bare level, gains the weekly change
        after a week and the monthly one after a month.

        A reading outside nought to a hundred is shown as what it is
        rather than dressed as a percentage. It is still recorded as
        reported and classified when it is read, because a value
        discarded at the recorder cannot be recovered without waiting
        out the whole retention window again (rule STOR-15).
        """
        levels = list(record.get(DEV_BATTERY_DAILY) or [])
        level = record.get(DEV_BATTERY_VALUE)
        if level is None:
            return "-" if not levels else f"{levels[-1]:g} (stale)"
        if level > 100 or level < 0:
            return f"{level:g} out of range"
        parts = [level_text(level)]
        if level <= self.threshold_for(device_id):  # type: ignore[attr-defined]
            parts = [f"**{self.battery_level_words(device_id, level)}**"]  # type: ignore[attr-defined]
        for days, label in ((7, "wk"), (30, "mo")):
            if len(levels) >= days + 1:
                parts.append(f"{levels[-1] - levels[-1 - days]:+g}/{label}")
        return " ".join(parts)
