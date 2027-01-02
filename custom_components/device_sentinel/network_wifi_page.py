# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_wifi_page.py, Version: 0.33.18 (2027-01-01)

"""Network Health for Wi-Fi (rule STACK-36).

Wi-Fi writes no account of itself that Home Assistant can read, so this
is told from what Device Sentinel keeps about each device on it: when it
dropped off and for how long (rule SIG-16), its signal by the day, and,
where the router says so, its access point (rule UP-19).

Nothing here records anything new, sends anything or judges a device.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any

from homeassistant.util import dt as dt_util

from .const import (
    ADDR_AP,
    ADDR_DEVICE_ID,
    ADDR_WHEN,
    ADDRESS_ROWS_PER_DEVICE,
    DATA_ADDRESS_CHANGES,
    DATA_DEVICES,
    DATA_SHORT_DROP_DAYS,
    DATA_SHORT_DROPS,
    DATA_SYSTEM_EVENTS,
    DEV_FIRST_OBSERVED,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    DROP_DAY,
    DROP_DAY_DROPS,
    DROP_DAY_LONGEST,
    DROP_DAY_TOTAL,
    DROP_DEVICE_ID,
    DROP_LENGTH,
    DROP_SIGNAL_USUAL,
    DROP_SIGNAL_WENT,
    DROP_WENT,
    FREEZE_CATEGORY_UNAVAILABLE,
    SYS_DURATION,
    SYS_KIND,
    SYS_PAUSE,
    SYS_RESTART,
    SYS_WHEN,
    WIFI_KEY,
)
from .network_zha import _signal_by_day

WEEK = 7
DAY_SECONDS = 86400.0
# Devices that went, or left an access point, no further apart than this
# went together, and the fewest that make a group.
TOGETHER_SECONDS = 120.0
TOGETHER_LEAST = 3
# The week before is compared once this many of its days were watched.
WEEK_DAYS_LEAST = 3
# A device's signal of a week is the middle of at least this many days.
SIGNAL_DAYS_LEAST = 3
# No drop-out was counted before this day, however long a device has been
# watched.
COUNTED_FROM = date(2026, 11, 4)
ROWS = 15
NAMES = 8
# The fewest changes of access point in a week that list a device.
MOVES_LEAST = 3


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or abs(value) == float("inf"):
        return None
    return float(value)


def _past(value: Any, now: float) -> float | None:
    """A stored moment, or None where it is damaged or still to come."""
    at = _number(value)
    return at if at is not None and 0 < at <= now else None


def _iso(moment: float) -> str:
    return dt_util.utc_from_timestamp(moment).isoformat()


def _together(rows: list[tuple[float, str]]) -> list[list[tuple[float, str]]]:
    """The groups of three devices or more that each went within two
    minutes of the one before."""
    groups: list[list[tuple[float, str]]] = []
    for row in sorted(rows):
        if groups and row[0] - groups[-1][-1][0] <= TOGETHER_SECONDS:
            groups[-1].append(row)
        else:
            groups.append([row])
    return [group for group in groups if len({device_id for _at, device_id in group}) >= TOGETHER_LEAST]


class NetworkWifiPageMixin:
    """The coordinator's side of Network Health for Wi-Fi."""

    def network_wifi_health(self, key: str) -> dict[str, Any] | None:
        """What happened on the house's Wi-Fi, or None for any other
        network and where no device is known to be on it."""
        if key != WIFI_KEY:
            return None
        members = [
            device_id for device_id in self._network_members().get(key, [])  # type: ignore[attr-defined]
            if device_id not in self._muted_devices and not self._unavailable_muted(device_id)  # type: ignore[attr-defined]
        ]
        if not members:
            return None
        now = dt_util.now()
        today = now.date()
        starts = [
            dt_util.start_of_local_day(today - timedelta(days=days)).timestamp()
            for days in (WEEK - 1, 2 * WEEK - 1)
        ]
        began = self._wifi_watched_from(members, now)
        compared = began <= starts[1] + (WEEK - WEEK_DAYS_LEAST) * DAY_SECONDS
        drops = self._wifi_drops(set(members), now.timestamp())
        points = self._wifi_points(set(members), starts)
        weeks = [
            self._wifi_week(drops, points, [(today - timedelta(days=at)).isoformat() for at in range(first, first + WEEK)], which)
            for which, first in enumerate((0, WEEK))
        ]
        signals = self._wifi_signals(members, today)
        for which, week in enumerate(weeks):
            held = [row[which] for row in signals.values() if None not in row]
            week["signal"] = round(median(held), 1) if held else None
            week["enough"] = compared or not which
        return {
            "since": _iso(began),
            "devices": len(members),
            **self._wifi_squares(drops, began, now),
            "lost": self._wifi_lost(drops, points, starts[0]),
            "drops": self._wifi_drop_rows(drops, today, compared),
            "weeks": weeks,
            "signals": [
                {**self._wifi_who(device_id), "now": new, "before": old}
                for device_id, (new, old) in sorted(signals.items(), key=lambda pair: pair[1][0])[:ROWS]
            ],
            "points": self._wifi_point_view(points, members, compared) if points["known"] else None,
        }

    def _wifi_who(self, device_id: str) -> dict[str, Any]:
        return {"device_id": device_id, "name": self._device_name(device_id)}  # type: ignore[attr-defined]

    def _wifi_watched_from(self, members: list[str], now: datetime) -> float:
        """When the first of these devices was first seen, and never
        before the history that is kept."""
        records = self.data.get(DATA_DEVICES) or {}  # type: ignore[attr-defined]
        oldest = max(COUNTED_FROM, now.date() - timedelta(days=int(self.retention_days) - 1))  # type: ignore[attr-defined]
        kept = dt_util.start_of_local_day(oldest).timestamp()
        seen = []
        for device_id in members:
            value = (records.get(device_id) or {}).get(DEV_FIRST_OBSERVED)
            at = dt_util.parse_datetime(value) if isinstance(value, str) else None
            if at is not None:
                seen.append(dt_util.as_utc(at).timestamp())
        return max(kept, min(seen)) if seen else now.timestamp()

    # ------------------------------------------------------- drop-outs

    def _wifi_drops(self, wanted: set[str], now: float) -> dict[str, Any]:
        """Each drop kept one by one, each device's days, and which
        devices are away now."""
        one_by_one: list[dict[str, Any]] = []
        days: dict[str, dict[str, list[float]]] = {}

        def add(device_id: str, day: str, times: float, total: float, longest: float) -> None:
            held = days.setdefault(device_id, {}).setdefault(day, [0, 0.0, 0.0])
            held[0] += times
            held[1] += total
            held[2] = max(held[2], longest)

        for row in self.data.get(DATA_SHORT_DROPS) or []:  # type: ignore[attr-defined]
            if not isinstance(row, dict) or row.get(DROP_DEVICE_ID) not in wanted:
                continue
            went, length = _past(row.get(DROP_WENT), now), _number(row.get(DROP_LENGTH))
            if went is None or length is None or not 0 <= length <= now:
                continue
            one_by_one.append({"device_id": row[DROP_DEVICE_ID], "went": went, "length": length, "now": False,
                               "signal": _number(row.get(DROP_SIGNAL_WENT)), "usual": _number(row.get(DROP_SIGNAL_USUAL))})
        for device_id, record in (self.data.get(DATA_DEVICES) or {}).items():  # type: ignore[attr-defined]
            if device_id not in wanted or not isinstance(record, dict):
                continue
            went = _past(record.get(DEV_FROZEN_SINCE), now)
            if record.get(DEV_FROZEN_CATEGORY) == FREEZE_CATEGORY_UNAVAILABLE and went is not None:
                one_by_one.append({"device_id": device_id, "went": went, "length": now - went, "now": True, "signal": None, "usual": None})
        for row in one_by_one:
            add(row["device_id"], dt_util.as_local(dt_util.utc_from_timestamp(row["went"])).date().isoformat(), 1, row["length"], row["length"])
        for row in self.data.get(DATA_SHORT_DROP_DAYS) or []:  # type: ignore[attr-defined]
            if not isinstance(row, dict) or row.get(DROP_DEVICE_ID) not in wanted or not isinstance(row.get(DROP_DAY), str):
                continue
            times = _number(row.get(DROP_DAY_DROPS))
            if times is not None and times > 0:
                add(row[DROP_DEVICE_ID], row[DROP_DAY], int(times), _number(row.get(DROP_DAY_TOTAL)) or 0.0, _number(row.get(DROP_DAY_LONGEST)) or 0.0)
        return {"rows": sorted(one_by_one, key=lambda row: row["went"]), "days": days}

    def _wifi_squares(self, drops: dict[str, Any], began: float, now: datetime) -> dict[str, Any]:
        """How many devices dropped off in each hour of the last seven
        days and on each day kept, who they were, and when Wi-Fi itself
        was down."""
        today = now.date()
        first = dt_util.start_of_local_day(today - timedelta(days=WEEK - 1)).timestamp()
        begun = dt_util.as_local(dt_util.utc_from_timestamp(began))
        hours: dict[str, list[str]] = {}
        for row in drops["rows"]:
            if row["went"] < first:
                continue
            held = hours.setdefault(dt_util.as_local(dt_util.utc_from_timestamp(row["went"])).strftime("%Y-%m-%d %H"), [])
            if row["device_id"] not in held:
                held.append(row["device_id"])
        stopped = self._wifi_stopped_hours(first)
        present, start = now.strftime("%Y-%m-%d %H"), begun.strftime("%Y-%m-%d %H")
        squares = []
        for at in range(WEEK - 1, -1, -1):
            day = (today - timedelta(days=at)).isoformat()
            squares.append({"day": day, "cells": [
                len(hours.get(key, [])) if start <= key <= present and (key not in stopped or key in hours) else None
                for key in (f"{day} {hour:02d}" for hour in range(24))
            ]})
        down: set[str] = set()
        for outage in self._wifi_outages():
            went = dt_util.parse_datetime(str(outage.get("went_down")))
            if went is None:
                continue
            at_second = dt_util.as_utc(went).timestamp()
            length = _number(outage.get("duration"))
            end = now.timestamp() if outage.get("open") or length is None else min(at_second + length, now.timestamp())
            at_second = max(at_second, now.timestamp() - int(self.retention_days) * DAY_SECONDS)  # type: ignore[attr-defined]
            while at_second <= end:
                down.add(dt_util.as_local(dt_util.utc_from_timestamp(at_second)).strftime("%Y-%m-%d %H"))
                at_second += 3600.0
            down.add(dt_util.as_local(dt_util.utc_from_timestamp(end)).strftime("%Y-%m-%d %H"))
        counts: Counter[str] = Counter(day for days in drops["days"].values() for day in days)
        span = (today - begun.date()).days
        return {
            "squares": squares,
            "names": {
                hour: {"names": [self._wifi_who(device_id)["name"] for device_id in held[:NAMES]], "more": max(0, len(held) - NAMES)}
                for hour, held in hours.items()
            },
            "down": sorted(down),
            "days": [
                {"day": day, "devices": counts.get(day, 0)}
                for day in ((begun.date() + timedelta(days=at)).isoformat() for at in range(span + 1))
            ],
            "recent": [self._wifi_who(device_id) for device_id in dict.fromkeys(
                row["device_id"] for row in drops["rows"] if row["went"] >= now.timestamp() - 3600.0)],
            "away": sum(row["now"] for row in drops["rows"]),
        }

    def _wifi_outages(self) -> list[dict[str, Any]]:
        """The outages of Wi-Fi the person does not expect: a router that
        restarts each night is no trouble (rule DASH-18)."""
        return [
            outage for outage in self.network_outages(WIFI_KEY)  # type: ignore[attr-defined]
            if not self.outage_is_expected(WIFI_KEY, outage)  # type: ignore[attr-defined]
        ]

    def _wifi_stopped_hours(self, since: float) -> set[str]:
        """The whole hours Home Assistant was not running."""
        found = set()
        for row in self.data.get(DATA_SYSTEM_EVENTS) or []:  # type: ignore[attr-defined]
            if not isinstance(row, dict) or row.get(SYS_KIND) not in (SYS_RESTART, SYS_PAUSE):
                continue
            back, length = _past(row.get(SYS_WHEN), dt_util.utcnow().timestamp()), _number(row.get(SYS_DURATION))
            if back is None or length is None or back < since:
                continue
            at = max(since, back - length)
            at += -at % 3600.0
            while at + 3600.0 <= back:
                found.add(dt_util.as_local(dt_util.utc_from_timestamp(at)).strftime("%Y-%m-%d %H"))
                at += 3600.0
        return found

    def _wifi_lost(self, drops: dict[str, Any], points: dict[str, Any], since: float) -> list[dict[str, Any]]:
        """The times several devices dropped off together, newest first,
        with the access point most of them were on."""
        by_key = {(row["went"], row["device_id"]): row for row in drops["rows"]}
        found = []
        for group in _together([(row["went"], row["device_id"]) for row in drops["rows"] if row["went"] >= since]):
            rows = [by_key[one] for one in group]
            devices = list(dict.fromkeys(row["device_id"] for row in rows))
            on = Counter(point for point in (self._wifi_point_at(points, device_id, rows[0]["went"]) for device_id in devices) if point)
            point, on_it = on.most_common(1)[0] if on else (None, 0)
            named = point is not None and on_it * 2 > len(devices)
            found.append({
                "at": _iso(rows[0]["went"]),
                "devices": [self._wifi_who(device_id) for device_id in devices[:NAMES]],
                "more": max(0, len(devices) - NAMES),
                "count": len(devices),
                "point": self._wifi_point_name(points, point) if named else None,
                "on_point": on_it if named else 0,
                "shortest": min(row["length"] for row in rows),
                "longest": max(row["length"] for row in rows),
                "now": sum(row["now"] for row in rows),
            })
        return found[::-1][:ROWS]

    def _wifi_drop_rows(self, drops: dict[str, Any], today: date, compared: bool) -> dict[str, Any]:
        """The devices that dropped off this week, the most often first."""
        week = {(today - timedelta(days=at)).isoformat() for at in range(WEEK)}
        before = {(today - timedelta(days=at)).isoformat() for at in range(WEEK, 2 * WEEK)}
        rows = []
        for device_id, days in drops["days"].items():
            held = [value for day, value in days.items() if day in week]
            if not held:
                continue
            last = [row for row in drops["rows"] if row["device_id"] == device_id]
            weak = [(row["signal"], row["usual"]) for row in last if row["signal"] is not None and row["usual"] is not None and row["usual"] < 0]
            rows.append({
                **self._wifi_who(device_id),
                "times": int(sum(value[0] for value in held)),
                "before": int(sum(value[0] for day, value in days.items() if day in before)) if compared else None,
                "away": round(sum(value[1] for value in held)),
                "longest": round(max(value[2] for value in held)),
                "last": _iso(last[-1]["went"]) if last else None,
                "now": any(row["now"] for row in last),
                # The signal it had as it went, and what it usually has.
                "signal": [round(median(one[0] for one in weak)), round(median(one[1] for one in weak))] if weak else None,
            })
        rows.sort(key=lambda row: (-row["times"], -row["away"], str(row["name"]).casefold()))
        return {"rows": rows[:ROWS], "more": max(0, len(rows) - ROWS)}

    def _wifi_week(self, drops: dict[str, Any], points: dict[str, Any], days: list[str], which: int) -> dict[str, Any]:
        wanted = set(days)
        held = [(device_id, value) for device_id, of in drops["days"].items() for day, value in of.items() if day in wanted]
        outages = 0
        for outage in self._wifi_outages():
            went = dt_util.parse_datetime(str(outage.get("went_down")))
            if went is not None and dt_util.as_local(went).date().isoformat() in wanted:
                outages += 1
        moved = [row["weeks"][which] for row in points["movers"].values()]
        return {
            "drops": int(sum(value[0] for _device, value in held)),
            "dropped": len({device_id for device_id, _value in held}),
            "away": round(sum(value[1] for _device, value in held)),
            "outages": outages,
            # None where the router names no access point, or where no
            # device's moves of that week are kept.
            "moves": sum(value for value in moved if value is not None) if points["known"] and not (which and None in moved) else None,
            "moves_least": any(row["least"][which] for row in points["movers"].values()),
        }

    # ---------------------------------------------------------- signal

    def _wifi_signals(self, members: list[str], today: date) -> dict[str, tuple[float, float | None]]:
        """Each device's middle signal of the last seven days, and of the
        seven before."""
        found: dict[str, tuple[float, float | None]] = {}
        records = self.data.get(DATA_DEVICES) or {}  # type: ignore[attr-defined]
        for device_id in members:
            try:
                days = _signal_by_day(records.get(device_id), today - timedelta(days=1))
            except (TypeError, ValueError):
                continue
            weeks = [
                [days[day] for day in (today - timedelta(days=at) for at in range(first, first + WEEK)) if day in days]
                for first in (1, 1 + WEEK)
            ]
            if len(weeks[0]) >= SIGNAL_DAYS_LEAST:
                found[device_id] = (round(median(weeks[0]), 1), round(median(weeks[1]), 1) if len(weeks[1]) >= SIGNAL_DAYS_LEAST else None)
        return found

    # --------------------------------------------------- access points

    def _wifi_points(self, wanted: set[str], starts: list[float]) -> dict[str, Any]:
        """Each device's access point through time, as its router said
        it: its moves in each week, and the times several left one
        access point together."""
        by_device: dict[str, list[tuple[float, str]]] = {}
        kept: Counter[str] = Counter()
        oldest: dict[str, float] = {}
        now = dt_util.utcnow().timestamp()
        for row in self.data.get(DATA_ADDRESS_CHANGES) or []:  # type: ignore[attr-defined]
            if not isinstance(row, dict) or row.get(ADDR_DEVICE_ID) not in wanted:
                continue
            when, point = _past(row.get(ADDR_WHEN), now), row.get(ADDR_AP)
            if when is None:
                continue
            device_id = row[ADDR_DEVICE_ID]
            kept[device_id] += 1
            oldest[device_id] = min(when, oldest.get(device_id, when))
            if isinstance(point, str) and point:
                by_device.setdefault(device_id, []).append((when, point))
        movers: dict[str, dict[str, Any]] = {}
        every: list[tuple[float, str, str, str]] = []
        for device_id, rows in by_device.items():
            rows.sort()
            moves = [(at, old, new) for (_was, old), (at, new) in zip(rows, rows[1:]) if new != old]
            every.extend((at, device_id, old, new) for at, old, new in moves)
            counts: list[int | None] = [
                sum(at >= starts[0] for at, *_ in moves),
                sum(starts[1] <= at < starts[0] for at, *_ in moves),
            ]
            # Only a device's newest rows are kept (rule UP-19), so one
            # that moves all day has moved at least as often as is shown.
            full = kept[device_id] >= ADDRESS_ROWS_PER_DEVICE
            least = [full and oldest[device_id] > start for start in starts]
            if least[0]:
                counts[1] = None
            movers[device_id] = {
                "weeks": counts, "least": least, "last": moves[-1][0] if moves else None,
                "pairs": Counter(frozenset((old, new)) for at, old, new in moves if at >= starts[0]),
            }
        return {"known": bool(by_device), "rows": by_device, "movers": movers, "moves": sorted(every), "since": starts[0], "names": {}}

    def _wifi_point_name(self, points: dict[str, Any], point: str) -> str:
        names: dict[str, str] = points["names"]
        if point not in names:
            names[point] = self.ap_name(point) or point  # type: ignore[attr-defined]
        return names[point]

    @staticmethod
    def _wifi_point_at(points: dict[str, Any], device_id: str, at: float) -> str | None:
        """The access point a device was on at a moment."""
        rows = points["rows"].get(device_id, [])
        held = bisect_right(rows, at, key=lambda row: row[0])
        return rows[held - 1][1] if held else None

    def _wifi_point_view(self, points: dict[str, Any], members: list[str], compared: bool) -> dict[str, Any]:
        on: dict[str, list[str]] = {}
        for device_id, rows in points["rows"].items():
            on.setdefault(rows[-1][1], []).append(device_id)
        left: Counter[str] = Counter()
        emptied = []
        leaving: dict[str, list[tuple[float, str]]] = {}
        for at, device_id, old, _new in points["moves"]:
            if at >= points["since"]:
                left[old] += 1
                leaving.setdefault(old, []).append((at, device_id))
        for point, rows in leaving.items():
            for group in _together(rows):
                devices = list(dict.fromkeys(device_id for _at, device_id in group))
                held = sum(self._wifi_point_at(points, device_id, group[0][0] - 1) == point for device_id in points["rows"])
                # Where most stayed, it is devices moving and not the
                # access point.
                if len(devices) * 2 > held:
                    emptied.append({"at": _iso(group[0][0]), "point": self._wifi_point_name(points, point), "devices": len(devices), "of": max(held, len(devices))})
        rows = []
        for device_id, row in points["movers"].items():
            if not row["weeks"][0]:
                continue
            (pair, times), *_rest = row["pairs"].most_common(1)
            rows.append({
                **self._wifi_who(device_id),
                "times": row["weeks"][0], "least": row["least"][0],
                "before": row["weeks"][1] if compared else None, "before_least": row["least"][1],
                "between": sorted(self._wifi_point_name(points, point) for point in pair) if times * 2 > row["weeks"][0] else None,
                "last": _iso(row["last"]),
            })
        rows.sort(key=lambda row: (-row["times"], str(row["name"]).casefold()))
        return {
            "points": sorted(
                ({"name": self._wifi_point_name(points, point), "devices": len(on.get(point, [])), "left": left.get(point, 0)} for point in {*on, *left}),
                key=lambda row: (-row["devices"], row["name"].casefold())),
            "emptied": sorted(emptied, key=lambda row: row["at"], reverse=True)[:ROWS],
            # One that changed once or twice most likely did so because
            # an access point restarted.
            "movers": (shown := [row for row in rows if row["times"] >= MOVES_LEAST][:ROWS]),
            "more": len(rows) - len(shown),
            "unnamed": len(members) - len(points["rows"]),
        }
