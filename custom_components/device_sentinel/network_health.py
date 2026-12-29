# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_health.py, Version: 0.33.7 (2026-12-29)

"""Network Health on a Zigbee2MQTT network's page: how much of what the
coordinator sent got no answer, how often a device could not be reached,
and the devices hardest to reach (rule STACK-28).

It shows what the Network Health study counted (rule STACK-26), a day at
a time, for as long as the days are kept (network_days.py). Nothing here
judges a network or a device.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import HARDEST_DAYS, HARDEST_ROWS, LOGGER, NETWORK_STUDY_KEY
from .stack_z2m import is_instance
from .study_network import FIELDS
from .study_stacks import _read

# What each figure of a day is the sum of.
_PATH_LOST = ("route_failed_many_to_one", "route_failed_source", "route_failed_other")
_FIGURES = {
    "answered": ("radio_delivered",),
    "unanswered": ("radio_not_acknowledged",),
    "path_lost": _PATH_LOST,
    "not_collected": ("route_held_message_expired",),
    "commands_failed": ("commands_failed",),
    "no_ping": ("not_answering",),
    "sent_again": ("radio_retries",),
    "air_busy": ("air_busy",),
}
_NUMBERS = {
    figure: tuple(str(FIELDS.index(field)) for field in fields) for figure, fields in _FIGURES.items()
}


def figures(rows: list[dict[str, int]]) -> dict[str, int]:
    """The figures of some of the study's rows, added up."""
    return {
        figure: sum(row.get(number, 0) for row in rows for number in numbers)
        for figure, numbers in _NUMBERS.items()
    }


class NetworkHealthMixin:
    """The coordinator's side of Network Health on the page."""

    def network_health(self, key: str) -> dict[str, Any] | None:
        """One network's health, or None where Network Health is off or
        the network is not a Zigbee2MQTT."""
        if NETWORK_STUDY_KEY not in self.studied or not is_instance(key):  # type: ignore[attr-defined]
            return None
        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        reader = self._netstudy_state()["unsubs"].get(key, (None, None))[0]  # type: ignore[attr-defined]
        level = _read(reader, "log_level")
        since = part["since"] if part else None
        by_day = {date.fromisoformat(day): [row] for day, row in self.network_day_rows(key).items()}  # type: ignore[attr-defined]
        today = dt_util.now().date()
        days = []
        if by_day:
            first = min(min(by_day), today)
            days = [
                {"day": day.isoformat(), "heard": day in by_day, **figures(by_day.get(day, []))}
                for day in (first + timedelta(days=i) for i in range((today - first).days + 1))
            ]
        updates: list[dict[str, Any]] = []
        try:
            updates = [
                {name: value for name, value in row.items() if name != "when"}
                for row in sorted(self._network_updates(key, None), key=lambda row: row["when"])  # type: ignore[attr-defined]
            ]
        except Exception as err:  # noqa: BLE001 - shown without its lines
            LOGGER.debug("The updates of %s not read for Network Health: %s", key, err)
        return {
            "since": dt_util.utc_from_timestamp(since).isoformat() if since is not None else None,
            # Above "info", Zigbee2MQTT writes no routes and no counters.
            "log_level": level if level in ("warning", "error") else None,
            # Only a Silicon Labs coordinator's log has the radio's counters.
            "radio": any(day["answered"] or day["unanswered"] for day in days),
            "routes": any(day["path_lost"] or day["not_collected"] for day in days),
            "days": days,
            "hardest": self._hardest_to_reach(key, part, today) if part else [],
            "hardest_days": HARDEST_DAYS,
            "updates": updates,
        }

    def _hardest_to_reach(self, key: str, part: dict[str, Any], today: date) -> list[dict[str, Any]]:
        """The devices with the most lost paths and uncollected messages
        in the last days, the most first."""
        first = (today - timedelta(days=HARDEST_DAYS - 1)).isoformat()
        rows: dict[str, list[dict[str, int]]] = {}
        for day, devices in part["days"].items():
            if first <= day <= today.isoformat():
                for node, row in devices.items():
                    rows.setdefault(node, []).append(row)
        nodes = self._netstudy_devices(key)  # type: ignore[attr-defined]
        found = []
        for node, counted in rows.items():
            who = nodes.get(node)
            sums = figures(counted)
            if who is None or not (sums["path_lost"] or sums["not_collected"] or sums["no_ping"]):
                continue
            found.append({
                "device_id": who[0], "name": self._device_name(who[0]) or who[1],  # type: ignore[attr-defined]
                **{name: sums[name] for name in ("path_lost", "not_collected", "commands_failed", "no_ping")},
            })
        found.sort(key=lambda row: (-(row["path_lost"] + row["not_collected"] + row["no_ping"]), str(row["name"]).casefold()))
        return found[:HARDEST_ROWS]
