# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_changes.py, Version: 0.33.5 (2026-12-29)

"""What changed around a network, and what its devices did before and
after (rules SIG-31, SIG-32).

A mesh that starts to miss commands often does so on the day something
around it changed. The updates are read from the firmware histories
(rule DEV-15). What no history holds, such as a move to another Zigbee
channel, is written down here as it is seen.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import (
    DATA_NETWORK_CHANGES,
    NC_KIND,
    NC_NETWORK,
    NC_NOW,
    NC_WAS,
    NC_WHEN,
    NC_ZIGBEE_CHANNEL,
    NETWORK_CHANGES_KEEP,
    RESPONSE_COMPARE_DAYS,
    RESPONSE_COMPARE_MIN_COMMANDS,
    RESPONSE_COMPARE_MIN_DAYS,
    RESPONSE_COMPARE_RATIO,
    RESPONSE_COMPARE_SURE,
)

# What each kind is called on the graph; a kind a newer release wrote is
# kept and not shown.
CHANGE_NAMES = {NC_ZIGBEE_CHANNEL: "Zigbee channel"}

FEWER, MORE, SAME, TOO_FEW = "fewer", "more", "same", "too_few"


def _spread(rows: list[tuple[int, int]], share: float) -> float:
    """How much more the days differ from each other than chance alone
    makes them. Failures come in bad days, so a week is not the
    independent commands it holds."""
    if len(rows) < 2 or not 0 < share < 1:
        return 1.0
    apart = sum((bad - sent * share) ** 2 / (sent * share * (1 - share)) for sent, bad in rows)
    return apart / (len(rows) - 1)


def compared(before: list[tuple[int, int]], after: list[tuple[int, int]]) -> str:
    """Whether fewer or more commands failed after than before, from each
    side's days of (sent, failed). Different only when the share moved by
    half and by more than the days differ among themselves."""
    sides = []
    for rows in (before, after):
        sent, bad = sum(row[0] for row in rows), sum(row[1] for row in rows)
        if len(rows) < RESPONSE_COMPARE_MIN_DAYS or sent < RESPONSE_COMPARE_MIN_COMMANDS:
            return TOO_FEW
        sides.append((sent, bad))
    (sent_a, bad_a), (sent_b, bad_b) = sides
    share_a, share_b = bad_a / sent_a, bad_b / sent_b
    pooled = (bad_a + bad_b) / (sent_a + sent_b)
    if share_a == share_b or not 0 < pooled < 1:
        return SAME
    wide = max(1.0, _spread(before, share_a), _spread(after, share_b))
    apart = abs(share_a - share_b) / math.sqrt(wide * pooled * (1 - pooled) * (1 / sent_a + 1 / sent_b))
    low, high = sorted((share_a, share_b))
    if apart < RESPONSE_COMPARE_SURE or high < low * RESPONSE_COMPARE_RATIO:
        return SAME
    return FEWER if share_b < share_a else MORE


def around_changes(
    days: dict[str, dict[str, int]], changes: list[dict[str, Any]], today: date,
) -> list[dict[str, Any]]:
    """For each day with a change, newest first: how many commands were
    sent and how many failed on the days before it and after it. The day
    itself is on neither side. A side is at most RESPONSE_COMPARE_DAYS
    days and stops at the change beside it, so no side holds two."""
    if not days:
        return []
    recorded = date.fromisoformat(min(days))
    by_day: dict[date, list[dict[str, Any]]] = {}
    for change in changes:
        day = date.fromisoformat(change["day"])
        if recorded < day <= today:
            by_day.setdefault(day, []).append(change)
    # A change before the first day measured still ends the side after it.
    marks = sorted({date.fromisoformat(change["day"]) for change in changes})

    def side(first: date, last: date) -> list[tuple[int, int]]:
        rows = []
        while first <= last:
            row = days.get(first.isoformat())
            if row and row["commands"]:
                rows.append((row["commands"], row["slow"] + row["missed"]))
            first += timedelta(days=1)
        return rows

    def total(rows: list[tuple[int, int]]) -> dict[str, int]:
        return {"days": len(rows), "commands": sum(row[0] for row in rows), "failed": sum(row[1] for row in rows)}

    found = []
    for day, here in sorted(by_day.items(), reverse=True):
        at = marks.index(day)
        first = max([recorded, day - timedelta(days=RESPONSE_COMPARE_DAYS), *[marks[at - 1] + timedelta(days=1)][:at]])
        last = min([today, day + timedelta(days=RESPONSE_COMPARE_DAYS), *[one - timedelta(days=1) for one in marks[at + 1:at + 2]]])
        before, after = side(first, day - timedelta(days=1)), side(day + timedelta(days=1), last)
        found.append({
            "day": day.isoformat(), "changes": here,
            "before": total(before), "after": total(after), "result": compared(before, after),
        })
    return found


class NetworkChangesMixin:
    """The changes written down as they are seen (rule SIG-32)."""

    def note_network_change(self, network: str, kind: str, was: Any, now: Any) -> None:
        """Add one change, dated now."""
        rows = self.data.get(DATA_NETWORK_CHANGES)  # type: ignore[attr-defined]
        if not isinstance(rows, list):
            rows = self.data[DATA_NETWORK_CHANGES] = []  # type: ignore[attr-defined]
        rows.append({
            NC_WHEN: dt_util.utcnow().timestamp(), NC_NETWORK: network, NC_KIND: kind,
            NC_WAS: None if was is None else str(was), NC_NOW: None if now is None else str(now),
        })
        del rows[:-NETWORK_CHANGES_KEEP]
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    def network_changes_fold(self, now: float) -> None:
        """Hold the changes to How Much History to Keep, at midnight."""
        rows = self.data.get(DATA_NETWORK_CHANGES)  # type: ignore[attr-defined]
        if not isinstance(rows, list):
            return
        cutoff = now - self.retention_days * 86400.0  # type: ignore[attr-defined]
        rows[:] = [
            row for row in rows
            if isinstance(row, dict) and isinstance(row.get(NC_WHEN), (int, float)) and row[NC_WHEN] >= cutoff
        ]

    def network_changes(self, network: str) -> list[dict[str, Any]]:
        """One network's changes, as its updates are given (rule DEV-15)."""
        found = []
        rows = self.data.get(DATA_NETWORK_CHANGES)  # type: ignore[attr-defined]
        for row in rows if isinstance(rows, list) else ():
            if not isinstance(row, dict) or row.get(NC_NETWORK) != network:
                continue
            name, when = CHANGE_NAMES.get(str(row.get(NC_KIND))), row.get(NC_WHEN)
            if name is None or isinstance(when, bool) or not isinstance(when, (int, float)):
                continue
            moment = dt_util.utc_from_timestamp(when)
            found.append({
                "name": name, "own": False, "kind": row[NC_KIND], "from": row.get(NC_WAS), "to": row.get(NC_NOW),
                "when": when, "at": moment.isoformat(), "day": dt_util.as_local(moment).date().isoformat(),
            })
        return found
