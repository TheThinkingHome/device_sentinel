# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_events.py, Version: 0.33.13 (2026-12-31)

"""What Zigbee2MQTT saw happen on its network, whatever coordinator it
has (rule STACK-31).

Only a Silicon Labs coordinator says how many of its messages got no
answer, which is what the bad spells are told from (network_spells.py).
The rest is Zigbee2MQTT's own word: the commands that failed, the devices
that rejoined, left or could not be paired, the routers that went
offline, the coordinator's own faults, and what each device sends. For another coordinator
those are also the squares, as a count of what went wrong in each hour.

Nothing here judges a network or a device, and nothing alerts.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import LOGGER, NETWORK_STUDY_KEY
from .network_hours import ALSO, HAPPENED
from .network_spells import HOURLY_DAYS, WEEK_DAYS, WEEK_LEAST, _local, _local_day, _rejoins, _week_of
from .stack_z2m import is_instance
from .study_network import FIELDS, FULLER_FROM, HOUR, NOT_DEVICES
from .study_stacks import _read

EVENTS_SHOWN = 100
TALKERS_SHOWN = 10
OFFLINE_SHOWN = 10
# What goes wrong in an hour, in the order a square gives it.
WRONG = ("failed", "rejoined", "offline", "coordinator")
_TROUBLE = (ALSO.index("coordinator_lost"), ALSO.index("coordinator_errors"))
# The coordinator's and Zigbee2MQTT's own figures: each the sum of these
# counts, or the highest of one that ends in _max.
FIGURES: dict[str, tuple[str, ...]] = {
    "messages": ("device_messages",),
    "repeats": ("repeats_dropped",),
    "searches": ("route_searches",),
    "stale": ("neighbours_stale",),
    "neighbours": ("neighbours_added", "neighbours_removed"),
    "joined": ("joined_at_coordinator",),
    "link": ("link_resent", "link_errors", "link_timeouts"),
    "full": ("out_of_buffers", "queue_full", "broadcasts_full", "coordinator_busy"),
    "unreadable": ("messages_unreadable",),
    "conflicts": ("address_conflicts",),
    "errors": ("coordinator_errors",),
    "lost": ("coordinator_lost",),
    "starts": ("zigbee2mqtt_starts",),
    "memory": ("memory_mb_max",),
    "waiting": ("mqtt_waiting_max",),
    "left": ("left_the_network",),
    "moved": ("address_changed",),
    "unpaired": ("interviews_failed",),
    "not_set_up": ("setup_failed",),
    "not_updated": ("updates_failed",),
    "refused": ("commands_refused",),
}
# Those that come all day, told as so many a day.
A_DAY = ("messages", "repeats", "searches", "stale", "neighbours", "joined", "link")
# Those of Zigbee2MQTT's health report, which came later than its log.
FROM_REPORT = ("messages", "starts", "memory", "waiting", "moved")
_FIGURE_NUMBERS = {name: tuple(str(FIELDS.index(field)) for field in fields) for name, fields in FIGURES.items()}
# A device's own figures on its page.
DEVICE_FIGURES: dict[str, tuple[str, ...]] = {
    "messages": ("device_messages",),
    "rejoined": ("rejoined",),
    "offline": ("went_offline",),
    "lost_from": ("route_failed_many_to_one",),
    "lost_to": ("route_failed_source",),
    "not_collected": ("route_held_message_expired",),
    "failed": ("commands_failed",),
    "reads": ("reads_failed", "reads_after_reconnect_failed", "time_not_given"),
    "refused": ("commands_refused",),
    "left": ("left_the_network",),
    "moved": ("address_changed",),
    "conflicts": ("address_conflicts",),
}
_DEVICE_NUMBERS = {name: tuple(str(FIELDS.index(field)) for field in fields) for name, fields in DEVICE_FIGURES.items()}
_MESSAGES = str(FIELDS.index("device_messages"))
_SENT, _LINES = ALSO.index("device_messages"), ALSO.index("log_lines")


def _figure(rows: list[dict[str, int]], name: str) -> int:
    numbers = _FIGURE_NUMBERS[name]
    counts = [row.get(number, 0) for row in rows for number in numbers]
    return max(counts, default=0) if FIGURES[name][0].endswith("_max") else sum(counts)


def _two_weeks(days: Any, today: date) -> tuple[list[str], list[str]]:
    """The days of the last seven and of the seven before, of those given."""
    weeks: tuple[list[str], list[str]] = ([], [])
    for day in days:
        at = _week_of(date.fromisoformat(day), today)
        if at is not None:
            weeks[at].append(day)
    return weeks


class NetworkEventsMixin:
    """The coordinator's side of what Zigbee2MQTT saw happen."""

    def network_happened(self, key: str) -> dict[str, Any] | None:
        """What a Zigbee2MQTT's page tells of what happened, or None where
        nothing was counted. It never raises: the page is shown without."""
        try:
            return self._network_happened(key)
        except Exception as err:  # noqa: BLE001 - the page is shown without it
            LOGGER.debug("What happened on %s was not worked out: %s", key, err)
            return None

    def _network_happened(self, key: str) -> dict[str, Any] | None:
        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        if part is None:
            return None
        hours, seen = self.network_hour_rows(key)  # type: ignore[attr-defined]
        more = self.network_more_rows(key)  # type: ignore[attr-defined]
        reader = (getattr(self, "_bridge_readers", None) or {}).get(key)
        kind = str((_read(reader, "hardware") or {}).get("type") or "")
        counted = any(row[0] or row[1] for row in hours.values())
        nodes = self._netstudy_devices(key)  # type: ignore[attr-defined]
        today = dt_util.now().date()

        def who(address: str) -> dict[str, Any]:
            device_id, name = nodes.get(address, (None, None))
            if device_id is None:
                return {"device_id": None, "name": address if address in NOT_DEVICES else "a device no longer here"}
            return {"device_id": device_id, "name": self._device_name(device_id) or name}  # type: ignore[attr-defined]

        # Every hour Zigbee2MQTT was listened to, those without an event too.
        heard = {hour: [0] * len(WRONG) for hour in {*more, *hours, *seen}}
        for hour, cell in heard.items():
            devices = seen.get(hour, {}).values()
            also = more.get(hour, [0] * len(ALSO))
            cell[:] = [
                hours.get(hour, (0, 0, 0))[2],
                sum(row[HAPPENED.index("rejoined")] for row in devices),
                sum(row[HAPPENED.index("went_offline")] for row in devices),
                # A coordinator that fails and is lost is one fault.
                max(also[place] for place in _TROUBLE),
            ]
        squares = None if counted or not heard or kind.lower().startswith("ember") else self._wrong_by_hour(heard, today)
        return {
            # A coordinator that says how many of its messages got no
            # answer has the bad spells, and these squares are not drawn.
            "squares": squares,
            # Every kept day, for a history longer than the squares' days.
            "days": _wrong_by_day(heard) if squares else [],
            "coordinator": kind[:40] or None,
            # A router that goes offline is told only where Zigbee2MQTT's
            # Availability is on.
            "availability": _read(reader, "availability_enabled"),
            "weeks": _wrong_weeks(heard, today, _began(seen, part)),
            "rejoins": _rejoins({hour: [0] for hour in heard}, seen, who),
            "offline": _offline(seen, today, who, {row[2]: row[0] for row in part["events"] if row[1] == "went_offline"}),
            "talkers": self._talkers(key, part, today, who),
            "latest": [
                {"at": dt_util.utc_from_timestamp(row["at"]).isoformat(), "since": dt_util.utc_from_timestamp(row["since"]).isoformat(),
                 "times": row["times"], "what": what, **who(node), "why": why}
                for (what, node, why), row in _together(part["events"])[:EVENTS_SHOWN]
            ],
            "events": len(part["events"]),
            "reasons": _reasons(part["events"]),
            "figures": self._own_figures(key, today),
            "roles": self._by_role(key, part, today, reader),
        }

    @staticmethod
    def _wrong_by_hour(heard: dict[int, list[int]], today: date) -> list[dict[str, Any]]:
        """The last days, each with its 24 hours: what went wrong in each,
        or None where Zigbee2MQTT was not listened to. The hour that comes
        twice when the clocks go back is both of them."""
        first = max(min((_local_day(hour) for hour in heard), default=today), today - timedelta(days=HOURLY_DAYS - 1))
        cells: dict[tuple[date, int], list[int]] = {}
        for hour, cell in heard.items():
            if _local_day(hour) >= first:
                held = cells.setdefault(_local(hour), [0] * len(WRONG))
                for place, count in enumerate(cell):
                    held[place] += count
        return [
            {"day": day.isoformat(), "cells": [cells.get((day, hour)) for hour in range(24)]}
            for day in (first + timedelta(days=back) for back in range((today - first).days + 1))
        ]

    def _by_role(self, key: str, part: dict[str, Any], today: date, reader: Any) -> list[dict[str, Any]]:
        """The routers and the other devices side by side, over the last
        seven days: whether the trouble is in the network's own backbone or
        out at its ends."""
        routers = _read(reader, "routers")
        devices = _read(reader, "device_count")
        if not isinstance(routers, dict) or not isinstance(devices, int) or not routers or devices <= len(routers):
            return []
        days, _before = _two_weeks(part["days"], today)
        length = self._heard_days(key, today, _SENT)[0]
        found = []
        for role, many in (("routers", len(routers)), ("others", devices - len(routers))):
            rows = [
                row for day in days for node, row in part["days"][day].items()
                if node not in NOT_DEVICES and (node in routers) == (role == "routers")
            ]
            found.append({
                "role": role, "devices": many,
                **{name: sum(row.get(number, 0) for row in rows for number in _DEVICE_NUMBERS[name]) for name in ("failed", "rejoined")},
                "a_day": round(sum(row.get(_MESSAGES, 0) for row in rows) / length),
            })
        return found

    def _talkers(self, key: str, part: dict[str, Any], today: date, who: Any) -> list[dict[str, Any]]:
        """The devices that sent the most messages in the last seven days,
        a day, and the share of all."""
        days, _before = _two_weeks(part["days"], today)
        sent: dict[str, int] = defaultdict(int)
        for day in days:
            for node, row in part["days"][day].items():
                sent[node] += row.get(_MESSAGES, 0)
        total = sum(sent.values())
        length = self._heard_days(key, today, _SENT)[0]
        rows = [(count, who(node)) for node, count in sent.items() if count]
        rows.sort(key=lambda one: (-one[0], str(one[1]["name"])))
        return [
            {**named, "a_day": round(count / length), "share": round(count / total, 4)}
            for count, named in rows[:TALKERS_SHOWN] if named["device_id"] is not None
        ]

    def _heard_days(self, key: str, today: date, place: int, since: float = 0.0) -> tuple[float, float]:
        """How many days of the last seven, and of the seven before, were
        listened to, by the hours that have this count: never under one, so
        that an hour is not told as a day."""
        new, old = self._heard_hours(key, today, place, since)
        return max(1.0, new / 24), max(1.0, old / 24)

    def _heard_hours(self, key: str, today: date, place: int, since: float = 0.0) -> list[int]:
        hours = [0, 0]
        for hour, row in self.network_more_rows(key).items():  # type: ignore[attr-defined]
            at = _week_of(_local_day(hour), today)
            if at is not None and row[place] and hour > since - HOUR:
                hours[at] += 1
        return hours

    def _own_figures(self, key: str, today: date) -> dict[str, Any]:
        """The coordinator's and Zigbee2MQTT's own figures for the last
        seven days and the seven before."""
        by_day = self.network_day_rows(key)  # type: ignore[attr-defined]
        weeks = _two_weeks(by_day, today)
        fuller = self._netstudy_record()[key]["fuller"] or dt_util.utcnow().timestamp()  # type: ignore[attr-defined]
        first = _local_day(int(fuller))
        reported = self._heard_hours(key, today, _SENT)
        rows: dict[str, list[int | None]] = {}
        for name, fields in FIGURES.items():
            newer = FIELDS.index(fields[0]) >= FULLER_FROM
            found: list[int | None] = []
            for at, days in enumerate(weeks):
                if name in FROM_REPORT and not reported[at]:
                    days = []
                if newer:
                    days = [day for day in days if date.fromisoformat(day) >= first]
                count: float = _figure([by_day[day] for day in days], name)
                if name in A_DAY:
                    count /= self._heard_days(key, today, _SENT if name == "messages" else _LINES, fuller if newer else 0)[at]
                found.append(round(count) if days else None)
            rows[name] = found
        return {"enough": all(len(days) >= WEEK_LEAST for days in weeks), "rows": rows}

    def device_on_network(self, device_id: str) -> dict[str, Any] | None:
        """What Zigbee2MQTT counted of one device in the last seven days
        and the seven before, or None where it counted nothing (rule
        DEV-24)."""
        if NETWORK_STUDY_KEY not in self.studied:  # type: ignore[attr-defined]
            return None
        today = dt_util.now().date()
        for key in self.device_networks(device_id):  # type: ignore[attr-defined]
            part = self._netstudy_record().get(key) if is_instance(key) else None  # type: ignore[attr-defined]
            if part is None:
                continue
            node = next((node for node, row in self._netstudy_devices(key).items() if row[0] == device_id), None)  # type: ignore[attr-defined]
            weeks = _two_weeks(part["days"], today)
            rows: dict[str, list[int | None]] = {
                name: [sum(part["days"][day].get(node, {}).get(number, 0) for day in days for number in numbers) for days in weeks]
                for name, numbers in _DEVICE_NUMBERS.items()
            }
            if node is None or not any(any(both) for both in rows.values()):
                return None
            # Rejoins and routers offline came later than the rest, and
            # messages with the health report.
            counted = _in_week(_began(self.network_hour_rows(key)[1], part), today)  # type: ignore[attr-defined]
            for name in ("rejoined", "offline"):
                rows[name] = [count if known else None for count, known in zip(rows[name], counted)]
            reported = self._heard_hours(key, today, _SENT)
            sent = rows.pop("messages")
            return {
                "network_name": self.network_name(key),  # type: ignore[attr-defined]
                "days": [round(each, 2) for each in self._heard_days(key, today, _LINES)],
                "enough": all(len(days) >= WEEK_LEAST for days in weeks),
                "a_day": [round(24 * (count or 0) / max(24, hours)) if hours else None for count, hours in zip(sent, reported)],
                "rows": {name: both for name, both in rows.items() if any(both)},
            }
        return None


def _wrong_by_day(heard: dict[int, list[int]]) -> list[dict[str, Any]]:
    """Every kept day: what went wrong in it, or None for a day that
    nothing was heard on."""
    days: dict[date, list[int]] = defaultdict(lambda: [0] * len(WRONG))
    for hour, cell in heard.items():
        held = days[_local_day(hour)]
        for place, count in enumerate(cell):
            held[place] += count
    first, last = min(days), max(days)
    each = (first + timedelta(days=back) for back in range((last - first).days + 1))
    return [{"day": day.isoformat(), "wrong": days.get(day)} for day in each]


def _began(seen: dict[int, dict[str, list[int]]], part: dict[str, Any]) -> float:
    """Since when rejoins and routers offline are counted: from the first
    one seen, or from when every count was there."""
    return min(min(seen, default=math.inf), part["fuller"] or math.inf)


def _in_week(began: float, today: date) -> list[bool]:
    """Whether something counted since then was counted in the last seven
    days, and in the seven before."""
    if began == math.inf:
        return [False, False]
    back = (today - _local_day(int(began))).days
    return [back >= 0, back >= WEEK_DAYS]


def _wrong_weeks(heard: dict[int, list[int]], today: date, began: float) -> list[dict[str, Any]]:
    """What went wrong in the last seven days and in the seven before, and
    how many hours of each were heard, and heard since rejoins and routers
    offline are counted."""
    weeks: list[dict[str, Any]] = [dict.fromkeys(WRONG, 0) | {"counted": 0, "rejoin_hours": 0} for _each in range(2)]
    days: list[set[date]] = [set(), set()]
    for hour, cell in heard.items():
        day = _local_day(hour)
        at = _week_of(day, today)
        if at is None:
            continue
        days[at].add(day)
        weeks[at]["counted"] += 1
        weeks[at]["rejoin_hours"] += hour >= began - HOUR
        for name, count in zip(WRONG, cell):
            weeks[at][name] += count
    for week in weeks:
        if not week["rejoin_hours"]:
            week.update(rejoined=None, offline=None, coordinator=None)
    return [{**week, "enough": len(each) >= WEEK_LEAST} for week, each in zip(weeks, days)]


def _offline(seen: dict[int, dict[str, list[int]]], today: date, who: Any, told: dict[str, int]) -> list[dict[str, Any]]:
    """The routers that went offline the most in the last seven days or the
    seven before, and when last: the moment of its event, or the hour."""
    place = HAPPENED.index("went_offline")
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    last: dict[str, int] = {}
    for hour, devices in seen.items():
        at = _week_of(_local_day(hour), today)
        for address, row in devices.items():
            if at is not None and row[place]:
                counts[address][at] += row[place]
                last[address] = max(hour, last.get(address, 0))
    rows = [
        {**who(address), "times": new, "before": old, "last": dt_util.utc_from_timestamp(max(last[address], told.get(address, 0))).isoformat()}
        for address, (new, old) in counts.items()
    ]
    rows.sort(key=lambda row: (-row["times"], -row["before"], str(row["name"])))
    return rows[:OFFLINE_SHOWN]


def _together(events: list[list[Any]]) -> list[tuple[tuple[str, str, str], dict[str, int]]]:
    """The events with one row for each device and each reason, the newest
    first: when last, since when, and how many times. A device that does
    the same all day would otherwise fill the list."""
    rows: dict[tuple[str, str, str], dict[str, int]] = {}
    for place, (at, what, node, why) in enumerate(events):
        row = rows.setdefault((what, node, why), {"since": at, "times": 0})
        row["at"], row["place"], row["times"] = at, place, row["times"] + 1
    return sorted(rows.items(), key=lambda one: -one[1]["place"])


def _reasons(events: list[list[Any]]) -> list[dict[str, Any]]:
    """Why commands failed on this network, the most often first, and how
    many devices each was."""
    found: dict[str, list[list[Any]]] = defaultdict(list)
    for row in events:
        if row[1] == "commands_failed":
            found[row[3]].append(row)
    return [
        {"why": why, "times": len(rows), "devices": len({row[2] for row in rows}),
         "last": dt_util.utc_from_timestamp(max(row[0] for row in rows)).isoformat()}
        for why, rows in sorted(found.items(), key=lambda one: (-len(one[1]), one[0]))
    ]


__all__ = ["NetworkEventsMixin", "WEEK_DAYS", "WRONG"]
