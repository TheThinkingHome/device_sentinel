# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_spells.py, Version: 0.33.9 (2026-12-30)

"""When a Zigbee2MQTT network was in trouble, what else happened then, and
how this week compares with the last (rule STACK-30).

An hour is bad against this house's own middle hour, never against a
number from another house. Bad hours with one better hour between them are
one spell. What happened in a spell is told beside it and never called its
cause.

It is worked out from the kept hours (network_hours.py) each time the page
asks. Nothing here alerts.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta, tzinfo
from functools import lru_cache
from statistics import median
from typing import Any

from homeassistant.util import dt as dt_util

from .network_hours import HAPPENED
from .study_network import HOUR

# An hour with fewer messages than this says too little.
HOUR_LEAST = 100
# The hours needed before one can be called bad, and the days the middle
# hour is taken from.
JUDGED_LEAST = 24
MIDDLE_DAYS = 28
# An hour is bad from three times the middle one, and never under 5%.
BAD_TIMES = 3.0
BAD_LEAST = 0.05
# The days shown hour by hour, the spells listed, and the devices named in
# one: those that rejoined this often.
HOURLY_DAYS = 15
SPELLS_MOST = 200
REJOINS_LEAST = 5
NAMED_MOST = 4
# What keeps turning up: hours with it, and how unlikely chance is.
TURNING_HOURS = 4
TURNING_CHANCE = 0.01
TURNING_SPELLS = 3
# A week is compared with the one before where each has this many days.
WEEK_DAYS = 7
WEEK_LEAST = 3
# The hours of the day that are bad the most: at least this many bad hours
# in all, and this many times as often as the average hour.
BUSIEST_LEAST = 10
BUSIEST_TIMES = 1.25
# A device rejoins more or less than before from this many times over, and
# this many a day.
REJOIN_TIMES = 3.0
REJOIN_ROWS = 10

Hours = dict[int, list[int]]
Seen = dict[int, dict[str, list[int]]]


@lru_cache(maxsize=10_000)
def _local_in(hour: int, _zone: tzinfo) -> tuple[date, int]:
    local = dt_util.as_local(dt_util.utc_from_timestamp(hour))
    return local.date(), local.hour


def _local(hour: int) -> tuple[date, int]:
    """The day and the hour on the house's clock, kept: a year has 8,640
    hours, and a page asks for each several times."""
    return _local_in(hour, dt_util.get_default_time_zone())


def _local_day(hour: int) -> date:
    return _local(hour)[0]


def judged_hours(hours: Hours) -> dict[int, float]:
    """The share of messages with no answer in each hour that has enough."""
    return {hour: row[1] / (row[0] + row[1]) for hour, row in hours.items() if row[0] + row[1] >= HOUR_LEAST}


def bad_from(shares: dict[int, float], now: float) -> tuple[float, float] | None:
    """The middle hour of the last weeks and the share an hour is bad
    from, or None while there are too few hours to say."""
    recent = [share for hour, share in shares.items() if hour >= now - MIDDLE_DAYS * 24 * HOUR]
    if len(recent) < JUDGED_LEAST:
        return None
    middle = median(recent)
    return middle, max(BAD_LEAST, BAD_TIMES * middle)


def bad_spells(shares: dict[int, float], limit: float) -> list[tuple[int, int]]:
    """Each spell's first moment and its end, oldest first."""
    spells: list[tuple[int, int]] = []
    for hour in sorted(shares):
        if shares[hour] < limit:
            continue
        if spells and hour - spells[-1][1] <= HOUR:
            spells[-1] = (spells[-1][0], hour + HOUR)
        else:
            spells.append((hour, hour + HOUR))
    return spells


def by_luck(hours: int, inside: int, share: float) -> float:
    """How likely it is that something seen in so many hours falls inside
    the spells this often, or more, by chance alone."""
    if not 0 < share < 1:
        return 1.0
    ways = math.lgamma(hours + 1)
    return min(1.0, math.fsum(
        math.exp(ways - math.lgamma(k + 1) - math.lgamma(hours - k + 1) + k * math.log(share) + (hours - k) * math.log(1 - share))
        for k in range(inside, hours + 1)
    ))


class NetworkSpellsMixin:
    """The coordinator's side of the bad spells."""

    def network_spells(self, key: str) -> dict[str, Any] | None:
        """One network's bad spells for its page, or None where its radio
        was never counted."""
        hours, seen = self.network_hour_rows(key)  # type: ignore[attr-defined]
        shares = judged_hours(hours)
        if not shares:
            return None
        now = dt_util.utcnow().timestamp()
        nodes = self._netstudy_devices(key)  # type: ignore[attr-defined]

        def who(address: str) -> dict[str, Any]:
            device_id, name = nodes.get(address, (None, None))
            if device_id is None:
                return {"device_id": None, "name": "a device no longer here"}
            return {"device_id": device_id, "name": self._device_name(device_id) or name}  # type: ignore[attr-defined]

        level = bad_from(shares, now)
        limit = level[1] if level else math.inf
        spells = bad_spells(shares, limit)
        inside = {hour for start, end in spells for hour in range(start, end, HOUR)}
        # What turns up, and when, is told of the last weeks only.
        lately = {hour: share for hour, share in shares.items() if hour >= now - MIDDLE_DAYS * 24 * HOUR}
        enough = sum(start >= now - MIDDLE_DAYS * 24 * HOUR for start, _end in spells) >= TURNING_SPELLS
        return {
            "judged": len(shares),
            "needed": JUDGED_LEAST,
            "middle": level[0] if level else None,
            "limit": level[1] if level else None,
            "from": _iso(min(shares)),
            "latest": _iso(max(shares) + HOUR),
            # Bad now: the newest hour counted is in a spell. Its counters
            # come up to an hour after it.
            "open": bool(spells) and spells[-1][1] == max(shares) + HOUR and now - spells[-1][1] < 2 * HOUR,
            "hours": _hourly(hours, shares, now),
            "days": _daily(hours, shares, limit, seen),
            "spells": [_told(start, end, hours, seen, who) for start, end in reversed(spells[-SPELLS_MOST:])],
            "share_inside": len(inside & lately.keys()) / len(lately) if lately else 0.0,
            "turning": _turning(lately, seen, inside, who) if enough else [],
            "busiest": _busiest(lately, limit) if enough else [],
            "weeks": _weeks(hours, shares, limit, seen),
            "rejoins": _rejoins(hours, seen, who),
        }

    def network_bad_hours(self, key: str) -> dict[str, dict[str, int]]:
        """Each day's judged hours and how many were bad, as the commands
        are counted, to stand beside a change (rule SIG-31)."""
        shares = judged_hours(self.network_hour_rows(key)[0])  # type: ignore[attr-defined]
        level = bad_from(shares, dt_util.utcnow().timestamp())
        found: dict[str, dict[str, int]] = {}
        for hour, share in shares.items() if level else ():
            row = found.setdefault(_local_day(hour).isoformat(), {"commands": 0, "missed": 0, "slow": 0})
            row["commands"] += 1
            row["missed"] += share >= level[1]  # type: ignore[index]
        return found


def _iso(moment: float) -> str:
    return dt_util.utc_from_timestamp(moment).isoformat()


def _hourly(hours: Hours, shares: dict[int, float], now: float) -> list[dict[str, Any]]:
    """The last days, each with the 24 hours of the house's clock: the
    share, None where too little was sent to tell. The hour that comes
    twice when the clocks go back is both of them."""
    today = _local_day(int(now))
    first = max(_local_day(min(shares)), today - timedelta(days=HOURLY_DAYS - 1))
    sums: dict[tuple[date, int], list[int]] = defaultdict(lambda: [0, 0])
    for hour, row in hours.items():
        if _local_day(hour) >= first:
            both = sums[_local(hour)]
            both[0] += row[0]
            both[1] += row[1]
    days = []
    for back in range((today - first).days + 1):
        day = first + timedelta(days=back)
        cells = [sums.get((day, hour), [0, 0]) for hour in range(24)]
        days.append({
            "day": day.isoformat(),
            "cells": [round(bad / (good + bad), 4) if good + bad >= HOUR_LEAST else None for good, bad in cells],
        })
    return days


def _daily(hours: Hours, shares: dict[int, float], limit: float, seen: Seen) -> list[dict[str, Any]]:
    """Every kept day: its share, its judged and its bad hours, and how
    often a device rejoined."""
    days: dict[date, list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])
    for hour, row in hours.items():
        into = days[_local_day(hour)]
        into[0] += row[0]
        into[1] += row[1]
        if hour in shares:
            into[2] += 1
            into[3] += shares[hour] >= limit
    for hour, devices in seen.items():
        days[_local_day(hour)][4] += sum(row[0] for row in devices.values())
    first, last = min(days), max(days)
    found = []
    for back in range((last - first).days + 1):
        day = first + timedelta(days=back)
        good, bad, judged, worst, rejoins = days.get(day, [0, 0, 0, 0, 0])
        found.append({
            "day": day.isoformat(), "judged": judged, "bad": worst, "rejoins": rejoins,
            "share": round(bad / (good + bad), 4) if good + bad >= HOUR_LEAST else None,
        })
    return found


def _told(start: int, end: int, hours: Hours, seen: Seen, who: Any) -> dict[str, Any]:
    """One spell: when, how bad, and what else happened in it."""
    rows = [hours[hour] for hour in range(start, end, HOUR) if hour in hours]
    sent = sum(row[0] + row[1] for row in rows)
    happened: dict[str, list[int]] = defaultdict(lambda: [0] * len(HAPPENED))
    for hour in range(start, end, HOUR):
        for address, row in seen.get(hour, {}).items():
            for place, count in enumerate(row):
                happened[address][place] += count
    rejoined = sorted(((row[0], address) for address, row in happened.items() if row[0] >= REJOINS_LEAST), key=lambda one: (-one[0], one[1]))
    offline = sorted(((row[1], address) for address, row in happened.items() if row[1]), key=lambda one: (-one[0], one[1]))
    return {
        "start": _iso(start), "end": _iso(end), "hours": round((end - start) / HOUR),
        "share": round(sum(row[1] for row in rows) / sent, 4) if sent else None,
        "failed": sum(row[2] for row in rows),
        "offline": [{**who(address), "times": times} for times, address in offline],
        "rejoined": [{**who(address), "times": times} for times, address in rejoined[:NAMED_MOST]],
        "rejoined_more": max(0, len(rejoined) - NAMED_MOST),
    }


def _turning(shares: dict[int, float], seen: Seen, inside: set[int], who: Any) -> list[dict[str, Any]]:
    """What happened in bad spells more often than chance would give, the
    least likely first."""
    share = len(inside & shares.keys()) / len(shares)
    when: dict[tuple[str, int], set[int]] = defaultdict(set)
    for hour in seen.keys() & shares.keys():
        for address, row in seen[hour].items():
            for place, count in enumerate(row):
                if count:
                    when[(address, place)].add(hour)
    found = []
    for (address, place), at in when.items():
        if len(at) < TURNING_HOURS:
            continue
        luck = by_luck(len(at), len(at & inside), share)
        if luck < TURNING_CHANCE:
            found.append((luck, {**who(address), "what": HAPPENED[place], "hours": len(at), "inside": len(at & inside),
                                 "chance": round(len(at) * share, 1)}))
    found.sort(key=lambda one: (one[0], str(one[1]["name"])))
    return [row for _luck, row in found]


def _busiest(shares: dict[int, float], limit: float) -> list[list[int]]:
    """The hours of the day that are bad more often than the rest, as
    [from, to] on the house's clock, or none where there are too few bad
    hours or they come at any time."""
    if len({_local_day(hour) for hour in shares}) < WEEK_DAYS:
        return []
    judged, bad = [0] * 24, [0] * 24
    for hour, share in shares.items():
        at = _local(hour)[1]
        judged[at] += 1
        bad[at] += share >= limit
    if sum(bad) < BUSIEST_LEAST:
        return []
    line = BUSIEST_TIMES * sum(bad) / sum(judged)
    runs: list[list[int]] = []
    for hour in range(24):
        if judged[hour] and bad[hour] / judged[hour] >= line:
            if runs and runs[-1][1] == hour:
                runs[-1][1] = hour + 1
            else:
                runs.append([hour, hour + 1])
    runs = [run for run in runs if run[1] - run[0] >= 2]
    told = sum(bad[hour] for run in runs for hour in range(*run))
    return runs if len(runs) <= 3 and 2 * told > sum(bad) else []


def _week_of(day: date, today: date) -> int | None:
    """0 for the last seven days, 1 for the seven before, else None."""
    back = (today - day).days
    return back // WEEK_DAYS if 0 <= back < 2 * WEEK_DAYS else None


def _weeks(hours: Hours, shares: dict[int, float], limit: float, seen: Seen) -> list[dict[str, Any]]:
    """The last seven days and the seven before them, added up. Each says
    how long it was counted, so a page gives a rate for a day and compares
    only what can be."""
    today = _local_day(int(dt_util.utcnow().timestamp()))
    weeks = [{"answered": 0, "unanswered": 0, "failed": 0, "judged": 0, "bad": 0, "rejoined": 0, "counted": 0} for _each in range(2)]
    counted: list[set[date]] = [set(), set()]
    for hour, row in hours.items():
        day = _local_day(hour)
        at = _week_of(day, today)
        if at is None:
            continue
        week = weeks[at]
        week["answered"] += row[0]
        week["unanswered"] += row[1]
        week["failed"] += row[2]
        week["counted"] += 1
        if hour in shares:
            counted[at].add(day)
            week["judged"] += 1
            week["bad"] += shares[hour] >= limit
    for hour, devices in seen.items():
        at = _week_of(_local_day(hour), today)
        if at is not None:
            weeks[at]["rejoined"] += sum(row[0] for row in devices.values())
    # Rejoins are counted since a release after the hours, so from the first
    # one seen: a week before it has none to give, and the week it is in is
    # as long as what is left of it.
    began = min(seen, default=math.inf)
    since = [sum(1 for hour in hours if hour >= began and _week_of(_local_day(hour), today) == at) for at in (0, 1)]
    return [
        {**week, "rejoined": week["rejoined"] if since[at] else None, "rejoin_hours": since[at], "days": len(days), "enough": len(days) >= WEEK_LEAST}
        for at, (week, days) in enumerate(zip(weeks, counted))
    ]


def _rejoins(hours: Hours, seen: Seen, who: Any) -> list[dict[str, Any]]:
    """The devices that rejoined the most in the last seven days or the
    seven before, a day, and whether that is more or fewer than before."""
    today = _local_day(int(dt_util.utcnow().timestamp()))
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    # Rejoins are counted since a release after the hours, so a week is
    # compared only from the first one ever seen.
    began = min(seen, default=0)
    counted = [0, 0]
    for hour in hours:
        at = _week_of(_local_day(hour), today)
        if at is not None and hour >= began:
            counted[at] += 1
    for hour, devices in seen.items():
        at = _week_of(_local_day(hour), today)
        if at is not None:
            for address, row in devices.items():
                counts[address][at] += row[0]
    lengths = [max(1.0, each / 24) for each in counted]
    compare = all(length >= WEEK_LEAST for length in lengths)
    found = []
    for address, (new, old) in counts.items():
        if not new + old:
            continue
        a_day, before = new / lengths[0], old / lengths[1]
        change = None
        if compare:
            if a_day >= REJOINS_LEAST and a_day >= REJOIN_TIMES * before:
                change = "more" if old else "new"
            elif before >= REJOINS_LEAST and before >= REJOIN_TIMES * a_day:
                change = "fewer"
        found.append((max(a_day, before), {
            **who(address), "times": new, "a_day": round(a_day, 1), "before": round(before, 1) if compare else None, "change": change}))
    found.sort(key=lambda one: (-one[0], str(one[1]["name"])))
    return [row for _most, row in found[:REJOIN_ROWS]]
