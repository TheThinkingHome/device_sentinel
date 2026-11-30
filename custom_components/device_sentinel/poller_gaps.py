# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: poller_gaps.py, Version: 0.30.15 (2026-11-30)

"""The gaps between the updates of an integration that reports on a
schedule, counted by day (rule UP-20).

An integration such as Tado or Alarm.com sends all its devices' news
together, so Device Sentinel can tell when the integration stops, not
when one device does (rule UP-17). The stop is judged against the
integration's usual gap between updates. That gap was once the
devices' longest daily gaps, which a cold spell shortened: Tado asks its
cloud every 5 minutes while a room heats and every 30 while none does,
so after days of heating the first quiet night read as a stop.

Each gap between two updates is rounded to a step of its band, and each
day keeps the steps it saw, never how often:

- under 5 minutes, 1-minute steps, "Under 1" up to 4;
- 5 minutes to 1 hour, 5-minute steps;
- 1 to 3 hours, 15-minute steps;
- over 3 hours, 1-hour steps, then "Over 24 h".

A step is regular when it was seen on 10 of the last 180 days, which
keeps a slow speed through weeks without it, or on 3 of the last 14,
which learns a new slower speed within days. The longest regular step
of each is read, and the longer of the two is the gap; twice it, and
never under 10 minutes, is the stop. A gap seen on two days of an
outage is never regular. Where the integration's speed is known, as
Tado's 30 minutes is, the gap is never shorter than that. While nothing
is regular yet, the gap found the old way is used, so an integration
is never left unwatched after the update.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import (
    DATA_POLLER_GAP_DAYS,
    GAP_LONG_DAYS,
    GAP_LONG_REGULAR,
    GAP_OVER_DAY_MINUTES,
    GAP_SHORT_DAYS,
    GAP_SAME_UPDATE_SECONDS,
    GAP_SHORT_REGULAR,
    WATCH_STOP_FACTOR,
    WATCH_STOP_FLOOR,
)
from .stacks import poll_gap_floor


def _nearest(value: float, step: int) -> int:
    """`value` rounded to the nearest multiple of `step`, a half going up."""
    return int(math.floor(value / step + 0.5)) * step


def gap_step(seconds: Any) -> int | None:
    """The step a gap is counted under, in minutes, 0 for "Under 1".

    Rounded to the nearest step of its band, so 62 minutes counts as 1
    hour and 1 hour 40 minutes as 1 hour 45.
    None for a gap that cannot be read.
    """
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return None
    if seconds != seconds or seconds < 0 or seconds == math.inf:
        return None
    minutes = seconds / 60.0
    if minutes < 4.5:
        return _nearest(minutes, 1)
    if minutes < 62.5:
        return _nearest(minutes, 5)
    if minutes < 187.5:
        return _nearest(minutes, 15)
    if minutes < 24.5 * 60:
        return _nearest(minutes, 60)
    return GAP_OVER_DAY_MINUTES


def step_words(minutes: int) -> str:
    """A step as the chart and the page say it."""
    if minutes <= 0:
        return "Under 1 min"
    if minutes >= GAP_OVER_DAY_MINUTES:
        return "Over 24 h"
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h" if not rest else f"{hours} h {rest}"


def gap_words(minutes: int) -> str:
    """A step as a sentence says it: "30 minutes", "under 1 minute"."""
    if minutes <= 0:
        return "under 1 minute"
    if minutes >= GAP_OVER_DAY_MINUTES:
        return "over 24 hours"
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    hours, rest = divmod(minutes, 60)
    said = f"{hours} hour{'s' if hours != 1 else ''}"
    return said if not rest else f"{said} {rest} minutes"


# The bands of steps, with how a page names each where its chart uses it.
_BANDS = (
    (0, 4, "1-minute steps", "under 5 minutes"),
    (5, 60, "5-minute steps", "up to an hour"),
    (75, 180, "15-minute steps", "up to 3 hours"),
    (240, GAP_OVER_DAY_MINUTES, "1-hour steps", "beyond 3 hours"),
)


def steps_words(steps: list[int]) -> str | None:
    """The steps an integration's chart uses, as its page says them:
    "in 5-minute steps" for Tado, or each band it uses with its range
    where it uses more than one. None for a chart with no bars."""
    used = [band for band in _BANDS if any(band[0] <= step <= band[1] for step in steps)]
    if not used:
        return None
    if len(used) == 1:
        return f"in {used[0][2]}"
    parts = [f"{name} {reach}" for _low, _high, name, reach in used]
    return "in " + ", ".join(parts[:-1]) + ", and " + parts[-1]


def steps_up_to(top: int) -> list[int]:
    """Every step from "Under 1" up to `top`, in order, for a chart's
    axis."""
    found: list[int] = []
    minutes = 0
    while minutes <= top:
        found.append(minutes)
        if minutes < 4:
            minutes += 1
        elif minutes < 5:
            minutes = 5
        elif minutes < 60:
            minutes += 5
        elif minutes < 180:
            minutes += 15
        elif minutes < 24 * 60:
            minutes += 60
        elif minutes < GAP_OVER_DAY_MINUTES:
            minutes = GAP_OVER_DAY_MINUTES
        else:
            break
    return found


def _days_of(stored: Any) -> dict[date, set[int]]:
    """One integration's stored days, as dates and the steps each saw.
    Anything that cannot be read is left out."""
    found: dict[date, set[int]] = {}
    if not isinstance(stored, dict):
        return found
    for key, steps in stored.items():
        try:
            day = date.fromisoformat(key) if isinstance(key, str) else None
        except ValueError:
            day = None
        if day is None or not isinstance(steps, list):
            continue
        found[day] = {
            int(step) for step in steps
            if isinstance(step, int) and not isinstance(step, bool) and 0 <= step <= GAP_OVER_DAY_MINUTES
        }
    return found


def window_reading(stored: Any, today: date, days: int, need: int) -> dict[str, Any]:
    """The last `days` days ending today: how many hold a record, how many
    days each step was seen, and the longest step seen on `need` days or
    more, None while there is none."""
    earliest = today - timedelta(days=days - 1)
    held = {day: steps for day, steps in _days_of(stored).items() if earliest <= day <= today}
    counts: dict[int, int] = {}
    for steps in held.values():
        for step in steps:
            counts[step] = counts.get(step, 0) + 1
    regular = [step for step, seen in counts.items() if seen >= need]
    return {
        "days": days,
        "need": need,
        "recorded": len(held),
        "counts": sorted(counts.items()),
        "regular": max(regular) if regular else None,
    }


class PollerGapMixin:
    """Counts each poller's gaps by day and reads the gap a stop is
    judged against (rule UP-20)."""

    data: dict[str, Any]
    _watched: dict[str, str]
    _dirty: bool

    def _gap_store(self) -> dict[str, Any]:
        """The stored days by integration. A store that is not a mapping
        is replaced with an empty one, never read (rule STOR-07)."""
        stored = self.data.get(DATA_POLLER_GAP_DAYS)
        if not isinstance(stored, dict):
            stored = self.data[DATA_POLLER_GAP_DAYS] = {}
        return stored

    def _counts_gaps(self, domain: str | None) -> bool:
        """Whether an integration's gaps are counted: one read as a
        poller, or one whose speed is known, as Tado's is, counted from
        the first day so its chart is ready when it is read as one."""
        if not domain:
            return False
        return self.is_known_poller(domain) or poll_gap_floor(domain) is not None  # type: ignore[attr-defined]

    def _note_poller_gap(self, device_id: str, stamp: float) -> None:
        """Count the gap a real report ends, for its integration.

        Only the devices a poller is judged on count, so a camera on a
        timer of its own does not split Alarm.com's gaps (rule UP-17). A
        gap that began before this run, before the integration or its
        broker came back, or across a clock step is not the integration's
        speed, and nor is one while its stop or outage is told; each is
        left out (rule UP-20).
        """
        domain = self._watched.get(device_id)
        if domain is None or not self._counts_gaps(domain):
            return
        in_step = self.poller_devices(domain)  # type: ignore[attr-defined]
        if in_step and device_id not in in_step:
            return
        heard = getattr(self, "_domain_heard", None)
        if heard is None:
            heard = self._domain_heard = {}
        before = heard.get(domain)
        heard[domain] = stamp
        if before is None or stamp < before:
            return
        # Devices of one update arrive within seconds of each other: the
        # gap is between updates, not between the devices of one.
        if stamp - before < GAP_SAME_UPDATE_SECONDS:
            return
        entry_id = self._entry_of_device.get(device_id)  # type: ignore[attr-defined]
        if entry_id in getattr(self, "_integration_told", set()):
            return
        entry = self.hass.config_entries.async_get_entry(entry_id) if entry_id else None  # type: ignore[attr-defined]
        if before < self._poller_floor(entry):  # type: ignore[attr-defined]
            return
        step = gap_step(stamp - before)
        if step is None:
            return
        day = dt_util.as_local(dt_util.utc_from_timestamp(stamp)).date().isoformat()
        days = self._gap_store().setdefault(domain, {})
        if not isinstance(days, dict):
            days = self._gap_store()[domain] = {}
        steps = days.get(day)
        if not isinstance(steps, list):
            steps = days[day] = []
        if step not in steps:
            steps.append(step)
            steps.sort()
            self._dirty = True

    def _trim_poller_gaps(self, day: str) -> None:
        """Keep the last 180 days of each integration, and drop one with
        none left (rule STOR-14)."""
        try:
            ended = date.fromisoformat(day)
        except ValueError:
            return
        earliest = ended - timedelta(days=GAP_LONG_DAYS - 1)
        store = self._gap_store()
        for domain in list(store):
            days = store[domain]
            if not isinstance(days, dict):
                store.pop(domain, None)
                self._dirty = True
                continue
            for key in list(days):
                try:
                    when = date.fromisoformat(key) if isinstance(key, str) else None
                except ValueError:
                    when = None
                if when is None or when < earliest or not isinstance(days[key], list):
                    days.pop(key, None)
                    self._dirty = True
            if not days:
                store.pop(domain, None)
                self._dirty = True

    def poller_gap_reading(self, domain: str, today: date | None = None) -> dict[str, Any]:
        """What the gap a stop is judged against is, and why (rule UP-20).

        "gap" in seconds, or None while there is nothing to judge by;
        "source": "measured", "floor" (the known speed is longer than
        what was measured), "known" (nothing measured yet, the known
        speed used), "earlier" (nothing measured yet, the gap found
        the old way used) or None.
        """
        if today is None:
            today = dt_util.as_local(dt_util.utcnow()).date()
        stored = self._gap_store().get(domain)
        long = window_reading(stored, today, GAP_LONG_DAYS, GAP_LONG_REGULAR)
        short = window_reading(stored, today, GAP_SHORT_DAYS, GAP_SHORT_REGULAR)
        measured = [step for step in (long["regular"], short["regular"]) if step is not None]
        floor = poll_gap_floor(domain)
        gap: float | None
        if measured:
            gap = max(measured) * 60.0
            source = "measured"
            if floor is not None and floor > gap:
                gap, source = floor, "floor"
        elif floor is not None:
            gap, source = floor, "known"
        else:
            earlier = self.poller_gap(domain)  # type: ignore[attr-defined]
            gap = earlier if earlier is not None else None
            source = "earlier" if gap is not None else None
        return {
            "long": long,
            "short": short,
            "floor": floor,
            "gap": gap,
            "source": source,
            "stop_after": None if gap is None else max(WATCH_STOP_FLOOR, WATCH_STOP_FACTOR * gap),
        }

    def stop_gap(self, domain: str) -> float | None:
        """The gap, in seconds, a poller's stop is judged against (rule UP-20)."""
        return self.poller_gap_reading(domain)["gap"]
