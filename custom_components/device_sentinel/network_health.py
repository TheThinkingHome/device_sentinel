# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_health.py, Version: 0.33.17 (2027-01-01)

"""Network Health on a Zigbee2MQTT network's page: how much of what the
coordinator sent got no answer, how many messages were lost on the way,
and the devices that lost the most (rule STACK-28).

It shows what the Network Health study counted (rule STACK-26), a day at
a time, for as long as the days are kept (network_days.py). Nothing here
judges a network or a device.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import HARDEST_DAYS, HARDEST_ROWS, LOGGER
from .stack_z2m import is_instance
from .study_network import FIELDS
from .study_stacks import _read

# What each figure of a day is the sum of. A many-to-one failure is a
# message from the device to the coordinator, a source route failure one
# from the coordinator to the device; any other says no direction and is
# only in the download (rule STACK-28).
_LOST_FROM = ("route_failed_many_to_one",)
_LOST_TO = ("route_failed_source",)
_FIGURES = {
    "answered": ("radio_delivered",),
    "unanswered": ("radio_not_acknowledged",),
    "lost_from": _LOST_FROM,
    "lost_to": _LOST_TO,
    "not_collected": ("route_held_message_expired",),
    "commands_failed": ("commands_failed",),
    "no_ping": ("not_answering",),
    "sent_again": ("radio_retries",),
    "air_busy": ("air_busy",),
}
_NUMBERS = {
    figure: tuple(str(FIELDS.index(field)) for field in fields) for figure, fields in _FIGURES.items()
}


def log_level_hides(reader: Any) -> tuple[str, str] | None:
    """Zigbee2MQTT's log level where it leaves out something Network
    Health counts, with what that is, or None (rule STACK-28).

    Only a Silicon Labs coordinator writes its counters and lost messages
    at "info", so with another one nothing much is missed at "warning".
    Nothing is said before Zigbee2MQTT has said what coordinator it has.
    """
    level = _read(reader, "log_level")
    kind = (_read(reader, "hardware") or {}).get("type")
    if level not in ("warning", "error") or not isinstance(kind, str) or not kind:
        return None
    if kind.lower().startswith(("ember", "ezsp")):
        return level, "It leaves out the messages that got no answer and those that were lost on the way, so Network Health can't count them."
    if level == "error":
        return level, "It leaves out Zigbee2MQTT's warnings, so Network Health can't count all that goes wrong."
    return None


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
        if not self.network_health_on() or not is_instance(key):  # type: ignore[attr-defined]
            return None
        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        reader = self._netstudy_state()["unsubs"].get(key, (None, None))[0]  # type: ignore[attr-defined]
        level = log_level_hides(reader)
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
            # The log level where it hides something this page counts.
            "log_level": level[0] if level else None,
            "log_words": level[1] if level else None,
            # Only a Silicon Labs coordinator's log has the radio's counters.
            "radio": any(day["answered"] or day["unanswered"] for day in days),
            "routes": any(day["lost_from"] or day["lost_to"] or day["not_collected"] for day in days),
            "days": days,
            "hardest": self._hardest_to_reach(key, part, today) if part else [],
            "hardest_days": HARDEST_DAYS,
            # What the coordinator gave up on, and whose it may be.
            "failed": self.network_failed(key),  # type: ignore[attr-defined]
            "updates": updates,
            "spells": self._spells_safe(key),
            # What Zigbee2MQTT saw happen, whatever coordinator it has.
            "events": self.network_happened(key),  # type: ignore[attr-defined]
        }

    def _spells_safe(self, key: str) -> dict[str, Any] | None:
        try:
            return self.network_spells(key)  # type: ignore[attr-defined, no-any-return]
        except Exception as err:  # noqa: BLE001 - the numbers by day are shown without them
            LOGGER.debug("The bad spells of %s were not worked out: %s", key, err)
            return None

    def _hardest_to_reach(self, key: str, part: dict[str, Any], today: date) -> list[dict[str, Any]]:
        """The devices with the most messages lost, in either direction, and
        not collected in the last days, the most first."""
        first = (today - timedelta(days=HARDEST_DAYS - 1)).isoformat()
        rows: dict[str, list[dict[str, int]]] = {}
        for day, devices in part["days"].items():
            if first <= day <= today.isoformat():
                for node, row in devices.items():
                    rows.setdefault(node, []).append(row)
        nodes = self._netstudy_devices(key)  # type: ignore[attr-defined]
        found = []
        most: dict[str, int] = {}
        for node, counted in rows.items():
            who = nodes.get(node)
            sums = figures(counted)
            trouble = sum(sums[name] for name in ("lost_from", "lost_to", "not_collected", "no_ping"))
            if who is None or not trouble:
                continue
            found.append({
                "device_id": who[0], "name": self._device_name(who[0]) or who[1],  # type: ignore[attr-defined]
                **{name: sums[name] for name in ("lost_from", "lost_to", "not_collected", "commands_failed", "no_ping")},
            })
            most[who[0]] = trouble
        found.sort(key=lambda row: (-most[row["device_id"]], str(row["name"]).casefold()))
        return found[:HARDEST_ROWS]
