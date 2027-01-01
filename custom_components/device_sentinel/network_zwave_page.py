# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_zwave_page.py, Version: 0.33.16 (2027-01-01)

"""What a Z-Wave network's page shows of its counts: each device's week,
this week beside the last, and the radio noise by day (rule STACK-34).

Z-Wave JS does not count a command to a device that is not there: it calls
the device dead instead. So the times a device went dead, and the commands
Home Assistant saw missed, come first, and no count here is called the
number of commands lost.

Nothing here judges a network or a device.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import LOGGER

WEEK = 7
CHANNELS = 4
# A noise level is stored as how far above this it is, in dBm.
_FLOOR = -128
# What a device's week is made of, by the study's own names.
DEVICE_COUNTS = {
    "dead": "went_dead", "no_reply": "response_timeouts", "unread": "commands_dropped_receiving",
    "dropped": "commands_dropped_sending", "sent": "commands_sent", "received": "commands_received",
}
# What the network's week is made of. Those of the second group began to be
# counted when Z-Wave JS was first listened to (rule STACK-32).
_COUNTED = {
    "received": ("commands_received",), "sent": ("commands_sent",), "no_reply": ("response_timeouts",),
    "unread": ("commands_dropped_receiving",), "dropped": ("commands_dropped_sending",),
}
_HEARD = {
    "dead": ("went_dead",), "routes": ("route_failed",), "controller": ("controller_unresponsive", "controller_jammed"),
}
# Told as so many a day, since they come all day.
A_DAY = ("received", "sent")


def _number(name: str) -> str:
    from .study_network import _NUMBER

    return _NUMBER[name]


def _day_of(moment: float) -> date:
    return dt_util.as_local(dt_util.utc_from_timestamp(moment)).date()


class NetworkZwavePageMixin:
    """The coordinator's side of what the page shows of the counts."""

    def zwave_page(self, key: str, part: dict[str, Any], who: Any) -> dict[str, Any]:
        """The parts of a Z-Wave network's page, each read on its own: one
        that fails is left out and the rest are shown."""
        found: dict[str, Any] = {}
        for name, read in (
            ("devices", lambda: self._zwave_devices(part, who)),
            ("weeks", lambda: self._zwave_weeks(key, part)),
            ("noise", lambda: self._zwave_noise_days(key)),
        ):
            try:
                found[name] = read()
            except Exception as err:  # noqa: BLE001 - the page is shown without it
                LOGGER.debug("The %s of %s were not worked out: %s", name, key, err)
                found[name] = None
        return found

    def _zwave_devices(self, part: dict[str, Any], who: Any) -> list[dict[str, Any]]:
        """Each device's last seven days, those with the most trouble
        first."""
        first = (dt_util.now().date() - timedelta(days=WEEK - 1)).isoformat()
        counts: dict[str, dict[str, int]] = {}
        slowest: dict[str, int] = {}
        for day, devices in part["days"].items():
            if day < first:
                continue
            for node, row in devices.items():
                held = counts.setdefault(node, dict.fromkeys(DEVICE_COUNTS, 0))
                for name, field in DEVICE_COUNTS.items():
                    held[name] += row.get(_number(field), 0)
                slowest[node] = max(slowest.get(node, 0), row.get(_number("round_trip_ms_max"), 0))
        rows = []
        for node, held in counts.items():
            one = who(node)
            if one["device_id"] is None or not any(held.values()):
                continue
            rows.append({
                **one, **held, "slowest_ms": slowest[node] or None, "missed": self._zwave_missed(one["device_id"]),
                "now": node in part["dead"],
            })
        return sorted(rows, key=lambda row: (
            -row["dead"], -(row["missed"] or 0), -(row["no_reply"] + row["dropped"]), -row["unread"],
            -(row["sent"] + row["received"]), str(row["name"]).casefold(),
        ))

    def _zwave_missed(self, device_id: str) -> int | None:
        """The commands Home Assistant saw this device miss in the same
        days, or None where its commands are not measured."""
        from .response_views import windows

        if not self.response_enabled():  # type: ignore[attr-defined]
            return None
        days = self._response_days(device_id)  # type: ignore[attr-defined]
        return windows(days, dt_util.now().date())["window"]["missed"] if days else None

    def _zwave_weeks(self, key: str, part: dict[str, Any]) -> dict[str, list[int | None]] | None:
        """The network's last seven days and the seven before, each count
        None for a week that was not counted whole."""
        today = dt_util.now().date()
        by_day = self.network_day_rows(key)  # type: ignore[attr-defined]
        found: dict[str, list[int | None]] = {}
        for names, began in ((_COUNTED, part["since"]), (_HEARD, part["heard"])):
            if began is None:
                continue
            start = _day_of(began)
            for name, fields in names.items():
                row: list[int | None] = []
                for back in (0, 1):
                    first = today - timedelta(days=WEEK * (back + 1) - 1)
                    # The day it began was not a whole one.
                    days = [day for day in (first + timedelta(days=at) for at in range(WEEK)) if start <= day <= today]
                    if back and start >= first:
                        row.append(None)
                        continue
                    total = sum(by_day.get(day.isoformat(), {}).get(_number(field), 0) for day in days for field in fields)
                    row.append(round(total / max(1, len(days))) if name in A_DAY else total)
                found[name] = row
        return found or None

    def _zwave_noise_days(self, key: str) -> dict[str, Any] | None:
        """How loud the radio noise was on each channel, by the day: the
        middle of the day's readings is not kept, so this is their average,
        with the loudest. None where the controller gives none."""
        by_day = self.network_day_rows(key)  # type: ignore[attr-defined]
        found: dict[date, list[list[float] | None]] = {}
        for day, row in by_day.items():
            readings = row.get(_number("noise_readings"), 0)
            if not readings:
                continue
            levels: list[list[float] | None] = []
            for channel in range(CHANNELS):
                total = row.get(_number(f"noise_channel_{channel}"), 0)
                loudest = row.get(_number(f"noise_channel_{channel}_max"), 0) + _FLOOR
                average = total / readings + _FLOOR
                # An older file can hold a channel not in use as 0 dBm.
                levels.append([round(average, 1), loudest] if _FLOOR < average <= loudest < 0 else None)
            if any(levels):
                found[date.fromisoformat(day)] = levels
        if not found:
            return None
        first, last = min(found), max(found)
        used = [channel for channel in range(CHANNELS) if any(levels[channel] for levels in found.values())]
        return {
            "first": first.isoformat(),
            "channels": [
                {"channel": channel + 1, "days": [
                    found[day][channel] if day in found else None
                    for day in (first + timedelta(days=at) for at in range((last - first).days + 1))
                ]} for channel in used
            ],
        }
