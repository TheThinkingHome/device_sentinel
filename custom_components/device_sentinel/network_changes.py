# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_changes.py, Version: 0.33.9 (2026-12-30)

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
    DATA_INCIDENTS,
    DATA_NETWORK_CHANGES,
    DATA_ZIGBEE_CHANNELS,
    INC_DEVICE_ID,
    INC_DURATION,
    INC_EVENT,
    INC_KIND,
    INC_QUIET_FROM,
    INC_SINCE,
    INC_WHEN,
    INCIDENT_OPENED,
    INCIDENT_RESOLVED,
    NC_KIND,
    NC_NAME,
    NC_NETWORK,
    NC_NOW,
    NC_POWER,
    NC_LOST_COORDINATOR,
    NC_RESTARTED,
    NC_ROUTER_ADDED,
    NC_ROUTER_REMOVED,
    NC_SSID,
    NC_WAS,
    NC_WHEN,
    NC_WIFI_NEIGHBOR,
    NC_WIFI_OWN,
    NC_ZIGBEE_CHANNEL,
    NETWORK_CHANGES_KEEP,
    RESPONSE_COMPARE_DAYS,
    RESPONSE_COMPARE_MIN_COMMANDS,
    RESPONSE_COMPARE_MIN_DAYS,
    RESPONSE_COMPARE_RATIO,
    RESPONSE_COMPARE_SURE,
    STACK_ZHA,
    WIFI_KEY,
)

# A router silent or unavailable for this long is told; a light switched
# off at the wall for the evening is not worth a line.
ROUTER_AWAY_SECONDS = 3 * 3600.0
# A restart this near an outage is that outage.
SAME_OUTAGE_SECONDS = 300.0
# The changes that touch every device of a network: an update, which has no
# kind, another channel, and another power.
_WHOLE_NETWORK = (None, NC_ZIGBEE_CHANNEL, NC_POWER)
# The most rows of what happened around a network that a page lists.
EVENTS_MOST = 60

FEWER, MORE, SAME, TOO_FEW = "fewer", "more", "same", "too_few"


def _numbers(text: Any) -> list[int]:
    """The channels a row holds: "5", or "1, 6"."""
    return [int(one) for one in text.split(", ") if one.isdigit() and 0 < int(one) <= 26] if isinstance(text, str) else []


def _channel_words(channels: list[int], bare: bool = False) -> str:
    said = " and ".join(str(one) for one in channels)
    return said if bare else f"{'channel' if len(channels) == 1 else 'channels'} {said}"


def _seconds(iso: Any) -> float | None:
    moment = dt_util.parse_datetime(iso) if isinstance(iso, str) else None
    return moment.timestamp() if moment is not None else None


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
    days and stops at the change beside it, so no side holds two: but a
    router or a Wi-Fi network that comes or goes does not cut short the
    days of an update, a new Zigbee channel or a new transmit power."""
    if not days:
        return []
    recorded = date.fromisoformat(min(days))
    by_day: dict[date, list[dict[str, Any]]] = {}
    for change in changes:
        day = date.fromisoformat(change["day"])
        if recorded < day <= today:
            by_day.setdefault(day, []).append(change)
    # A change before the first day measured still ends the side after it.
    every = sorted({date.fromisoformat(change["day"]) for change in changes})
    whole = sorted({date.fromisoformat(change["day"]) for change in changes if change.get("kind") in _WHOLE_NETWORK})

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
        marks = whole if day in whole else every
        at = marks.index(day)
        first = max([recorded, day - timedelta(days=RESPONSE_COMPARE_DAYS), *[marks[at - 1] + timedelta(days=1)][:at]])
        last = min([today, day + timedelta(days=RESPONSE_COMPARE_DAYS), *[one - timedelta(days=1) for one in marks[at + 1:at + 2]]])
        before, after = side(first, day - timedelta(days=1)), side(day + timedelta(days=1), last)
        found.append({
            "day": day.isoformat(), "changes": here,
            "before": total(before), "after": total(after), "result": compared(before, after),
        })
    return found


def beside_changes(
    around: list[dict[str, Any]], messages: dict[str, dict[str, int]], changes: list[dict[str, Any]], today: date,
    name: str = "messages",
) -> None:
    """Put the coordinator's messages that got no answer, or the network's
    bad hours, beside the commands of each change, where some were counted
    on both sides of it (rule SIG-31). The messages are every device's,
    sensors included."""
    counted = {row["day"]: row for row in around_changes(messages, changes, today)}
    for row in around:
        other = counted.get(row["day"])
        if other is not None and other["before"]["days"] and other["after"]["days"]:
            row[name] = {part: other[part] for part in ("before", "after", "result")}


class NetworkChangesMixin:
    """The changes written down as they are seen (rule SIG-32)."""

    def note_network_change(
        self, network: str, kind: str, was: Any, now: Any, when: float | None = None, **named: str,
    ) -> None:
        """Add one change, dated now or from when it was first seen."""
        rows = self.data.get(DATA_NETWORK_CHANGES)  # type: ignore[attr-defined]
        if not isinstance(rows, list):
            rows = self.data[DATA_NETWORK_CHANGES] = []  # type: ignore[attr-defined]
        rows.append({
            NC_WHEN: dt_util.utcnow().timestamp() if when is None else float(when), NC_NETWORK: network, NC_KIND: kind,
            NC_WAS: None if was is None else str(was), NC_NOW: None if now is None else str(now), **named,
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

    def _change_rows(self, *networks: str) -> list[dict[str, Any]]:
        """The usable rows of these networks, oldest first."""
        rows = self.data.get(DATA_NETWORK_CHANGES)  # type: ignore[attr-defined]
        found = [
            row for row in (rows if isinstance(rows, list) else ())
            if isinstance(row, dict) and row.get(NC_NETWORK) in networks
            and isinstance(row.get(NC_WHEN), (int, float)) and not isinstance(row.get(NC_WHEN), bool)
        ]
        return sorted(found, key=lambda row: row[NC_WHEN])

    @staticmethod
    def _told(row: dict[str, Any], said: str) -> dict[str, Any]:
        """One change as an update is given (rule DEV-15), with its words."""
        when = row[NC_WHEN]
        moment = dt_util.utc_from_timestamp(when)
        return {
            "own": False, "kind": row[NC_KIND], "from": row.get(NC_WAS), "to": row.get(NC_NOW), "said": said,
            "when": when, "at": moment.isoformat(), "day": dt_util.as_local(moment).date().isoformat(),
        }

    def _channel_then(self, network: str, when: float) -> int | None:
        """The Zigbee channel a network was on at a moment: before a move,
        the one it moved from."""
        for row in self._change_rows(network):
            if row[NC_KIND] == NC_ZIGBEE_CHANNEL and row[NC_WHEN] > when:
                return next(iter(_numbers(row.get(NC_WAS))), None)
        known = self.data.get(DATA_ZIGBEE_CHANNELS)  # type: ignore[attr-defined]
        channel = known.get(network) if isinstance(known, dict) else None
        return channel if isinstance(channel, int) and not isinstance(channel, bool) else None

    def _wifi_change(self, row: dict[str, Any], network: str) -> tuple[dict[str, Any], bool]:
        """A Wi-Fi change in words, and whether it is drawn for this
        network: where the Wi-Fi began or ceased to cover its Zigbee
        channel (rule SIG-20), or for Wi-Fi itself, the house's own."""
        from .radio_channels import covers, wifi_mhz

        was, now = _numbers(row.get(NC_WAS)), _numbers(row.get(NC_NOW))
        own = row[NC_KIND] == NC_WIFI_OWN
        name = row.get(NC_SSID)
        who = "your Wi-Fi" if own else f"a neighbor's Wi-Fi, {name}," if name else "a neighbor's Wi-Fi with no name"
        if was and now:
            said = f"{who} moved from {_channel_words(was)} to {_channel_words(now, bare=True)}"
        elif now:
            said = f"{who} appeared on {_channel_words(now)}"
        else:
            said = f"{who} is gone from {_channel_words(was)}"
        channel = self._channel_then(network, row[NC_WHEN]) if network != WIFI_KEY else None
        if channel is None:
            return self._told(row, said), network == WIFI_KEY and own
        over = [any(covers(wifi_mhz(one), channel) for one in side) for side in (was, now)]
        if over[0] == over[1]:
            return self._told(row, said), False
        return self._told(row, f"{said}, {'over' if over[1] else 'clear of'} Zigbee channel {channel}"), True

    def _network_rows(self, network: str) -> list[tuple[dict[str, Any], bool]]:
        """Each change of one network, oldest first, and whether it is
        drawn on the graphs or only listed. A kind a newer release wrote
        is kept and not shown."""
        zigbee = network == STACK_ZHA or network.startswith("z2m")
        found = []
        for row in self._change_rows(network, *([WIFI_KEY] if zigbee else [])):
            kind, was, now, name = row.get(NC_KIND), row.get(NC_WAS), row.get(NC_NOW), row.get(NC_NAME)
            if kind in (NC_WIFI_OWN, NC_WIFI_NEIGHBOR):
                found.append(self._wifi_change(row, network))
            elif kind == NC_ZIGBEE_CHANNEL:
                found.append((self._told(row, f"the Zigbee channel changed from {was} to {now}"), True))
            elif kind == NC_POWER:
                before, after = (f"{one} dBm" if one != "default" else "the default" for one in (was, now))
                found.append((self._told(row, f"the coordinator's transmit power changed from {before} to {after}"), True))
            elif kind == NC_ROUTER_ADDED:
                found.append((self._told(row, f"a router joined: {name}"), True))
            elif kind == NC_ROUTER_REMOVED:
                found.append((self._told(row, f"a router left: {name}"), True))
            elif kind == NC_RESTARTED:
                found.append((self._told(row, "Zigbee2MQTT lost its connection to the coordinator and restarted"
                                         if now == NC_LOST_COORDINATOR else "Zigbee2MQTT restarted"), False))
        return found

    def network_changes(self, network: str) -> list[dict[str, Any]]:
        """One network's changes that are drawn on its graphs."""
        return [row for row, drawn in self._network_rows(network) if drawn]

    def network_events(self, network: str, members: list[str]) -> list[dict[str, Any]]:
        """What else happened around a network, newest first: the changes
        that are not drawn, and each router that was away for hours."""
        outages = [
            (start, start + (row["duration"] or 0.0)) for row in self.network_outages(network, int(self.retention_days))  # type: ignore[attr-defined]
            if (start := _seconds(row["went_down"])) is not None
        ]
        found = [
            row for row, drawn in self._network_rows(network)
            if not drawn and not (row["kind"] == NC_RESTARTED and any(
                start - SAME_OUTAGE_SECONDS <= row["when"] <= end + SAME_OUTAGE_SECONDS for start, end in outages
            ))
        ]
        found += self._routers_away(network, members)
        found.sort(key=lambda row: -row["when"])
        return found

    def network_list(self, network: str, members: list[str]) -> list[dict[str, Any]]:
        """Everything that changed or happened around a network, newest
        first, its updates included: for a page with no chart."""
        rows = [*self._network_updates(network, None), *self.network_events(network, members)]  # type: ignore[attr-defined]
        rows.sort(key=lambda row: -row["when"])
        return [
            {"at": row["at"], "said": row.get("said") or f"{row['name']} changed {'from ' + row['from'] + ' ' if row['from'] else ''}to {row['to']}"}
            for row in rows[:EVENTS_MOST]
        ]

    def _routers_away(self, network: str, members: list[str]) -> list[dict[str, Any]]:
        """Each router of a Zigbee network that was silent or unavailable
        for hours, from the Problem List's own record."""
        from homeassistant.helpers import device_registry as dr

        from .durations import compact_span

        ours, registry = set(members), dr.async_get(self.hass)  # type: ignore[attr-defined]
        routers: dict[str, bool] = {}
        rows = self.data.get(DATA_INCIDENTS)  # type: ignore[attr-defined]
        found: list[dict[str, Any]] = []
        opened: dict[str, float] = {}
        for row in rows if isinstance(rows, list) else ():
            if not isinstance(row, dict) or row.get(INC_KIND) not in ("unavailable", "frozen"):
                continue
            device_id, when = row.get(INC_DEVICE_ID), row.get(INC_WHEN)
            if device_id not in ours or not isinstance(when, (int, float)):
                continue
            if device_id not in routers:
                device = registry.async_get(device_id)
                routers[device_id] = device is not None and self._mesh_role(network, device) == "Router"  # type: ignore[attr-defined]
            if not routers[device_id]:
                continue
            if row.get(INC_EVENT) == INCIDENT_OPENED:
                # A frozen device's last report, an unavailable one's start.
                began = row.get(INC_QUIET_FROM) or row.get(INC_SINCE)
                opened.setdefault(device_id, began if isinstance(began, (int, float)) and began < when else when)
            elif row.get(INC_EVENT) == INCIDENT_RESOLVED:
                began = opened.pop(device_id, None)
                length = row.get(INC_DURATION)
                if isinstance(length, (int, float)) and (began is None or when - length < began):
                    began = when - length
                if began is not None and when - began >= ROUTER_AWAY_SECONDS:
                    found.append(self._told({NC_WHEN: began, NC_KIND: "router_away"},
                                            f"the router {self._device_name(device_id)} was away for {compact_span(when - began)}"))  # type: ignore[attr-defined]
        now = dt_util.utcnow().timestamp()
        for device_id, began in opened.items():
            if now - began >= ROUTER_AWAY_SECONDS:
                found.append(self._told({NC_WHEN: began, NC_KIND: "router_away"},
                                        f"the router {self._device_name(device_id)} has been away for {compact_span(now - began)}"))  # type: ignore[attr-defined]
        return found
