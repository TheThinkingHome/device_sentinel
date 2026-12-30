# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_hours.py, Version: 0.33.10 (2026-12-30)

"""What tells a network's bad hours, and what happened in them, kept by
the hour for as long as How Much History to Keep (rule STACK-29).

The study keeps every count by the hour for fourteen days (rule
STACK-26). At midnight a few of them are kept for longer: the messages
the coordinator sent and those that got no answer, the commands that
failed, and the messages sent again. Beside them, as they happen, the
devices that rejoined and the routers that went offline, each under its
hour. A bad spell is worked out from these, so it is as old as they are.

Nothing here judges a network or a device.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.util import dt as dt_util

from .const import DATA_NETWORK_HOURS, NETWORK_STUDY_DEVICES
from .normalise import COUNT_HIGHEST
from .study_network import FIELDS, HOUR, _count, _digits, _moment_ok

HOURS, SEEN, MORE = "hours", "seen", "more"
# What an hour keeps, in this order, and what a device's row under an
# hour keeps. Both are lists, which keeps a year small.
KEPT = ("radio_delivered", "radio_not_acknowledged", "commands_failed", "radio_retries")
HAPPENED = ("rejoined", "went_offline")
# What an hour keeps beside those, in a part of its own: a release that
# does not know it leaves it out and keeps the rest.
ALSO = ("device_messages", "log_lines", "coordinator_lost", "coordinator_errors")
_KEPT_NUMBERS = tuple(str(FIELDS.index(name)) for name in KEPT)
_ALSO_NUMBERS = tuple(str(FIELDS.index(name)) for name in ALSO)


def _counts(row: Any, length: int) -> list[int] | None:
    """A stored list of counts of this length, or None."""
    if not isinstance(row, list) or len(row) != length:
        return None
    return row if all(isinstance(each, int) and _count(each) is not None for each in row) and any(row) else None


def _hour_ok(hour: Any) -> bool:
    return _digits(hour) and _moment_ok(int(hour)) and int(hour) % HOUR == 0


def clean_network_hours(raw: Any) -> dict[str, dict[str, dict[str, Any]]]:
    """The stored hours, each part read with care (rule STOR-07)."""
    found: dict[str, dict[str, dict[str, Any]]] = {}
    for key, part in raw.items() if isinstance(raw, dict) else ():
        if not isinstance(key, str) or not isinstance(part, dict):
            continue
        hours = part.get(HOURS) if isinstance(part.get(HOURS), dict) else {}
        seen = part.get(SEEN) if isinstance(part.get(SEEN), dict) else {}
        more = part.get(MORE) if isinstance(part.get(MORE), dict) else {}
        found[key] = {
            HOURS: {hour: row for hour, row in hours.items() if _hour_ok(hour) and _counts(row, len(KEPT))},
            MORE: {hour: row for hour, row in more.items() if _hour_ok(hour) and _counts(row, len(ALSO))},
            SEEN: {
                hour: kept for hour, devices in seen.items() if _hour_ok(hour) and isinstance(devices, dict) and (kept := {
                    device: row for device, row in list(devices.items())[:NETWORK_STUDY_DEVICES]
                    if isinstance(device, str) and _counts(row, len(HAPPENED))
                })
            },
        }
    return found


def shortened(hours: dict[str, dict[str, int]], numbers: tuple[str, ...] = _KEPT_NUMBERS) -> dict[str, list[int]]:
    """The study's hours as this record keeps them, those with nothing to
    tell left out."""
    found = {}
    for hour, row in hours.items():
        counts = [row.get(number, 0) for number in numbers]
        if any(counts):
            found[hour] = counts
    return found


class NetworkHoursMixin:
    """The coordinator's side of the kept hours."""

    def _network_hours_record(self) -> dict[str, dict[str, dict[str, Any]]]:
        raw = self.data.get(DATA_NETWORK_HOURS)  # type: ignore[attr-defined]
        if isinstance(raw, dict) and id(raw) == self.__dict__.get("_network_hours_checked"):
            return raw
        record = clean_network_hours(raw)
        self.data[DATA_NETWORK_HOURS] = record  # type: ignore[attr-defined]
        self._network_hours_checked = id(record)
        return record

    def network_hours_seen(self, key: str, now: float, address: str, field: str) -> None:
        """Count what happened to a device in this hour."""
        part = self._network_hours_record().setdefault(key, {HOURS: {}, SEEN: {}, MORE: {}})
        devices = part[SEEN].setdefault(str(int(now // HOUR) * HOUR), {})
        if address not in devices and len(devices) >= NETWORK_STUDY_DEVICES:
            return
        row = devices.setdefault(address, [0] * len(HAPPENED))
        place = HAPPENED.index(field)
        row[place] = min(row[place] + 1, COUNT_HIGHEST)

    def network_hours_fold(self) -> None:
        """Take each hour the study holds, and let go what is older than
        the history. An hour is taken again for as long as the study has
        it, since its counters come after it has ended."""
        record = self._network_hours_record()
        for key, part in self._netstudy_record().items():  # type: ignore[attr-defined]
            for name, numbers in ((HOURS, _KEPT_NUMBERS), (MORE, _ALSO_NUMBERS)):
                if rows := shortened(part["hours"], numbers):
                    record.setdefault(key, {HOURS: {}, SEEN: {}, MORE: {}})[name].update(rows)
        oldest = dt_util.utcnow().timestamp() - self.retention_days * 86400.0  # type: ignore[attr-defined]
        for key, part in list(record.items()):
            for name in (HOURS, SEEN, MORE):
                part[name] = {hour: row for hour, row in part[name].items() if int(hour) >= oldest}
            if not any(part.values()):
                del record[key]

    def network_hour_rows(self, key: str) -> tuple[dict[int, list[int]], dict[int, dict[str, list[int]]]]:
        """One network's hours, and what happened in each, this hour's so
        far included, by the moment each began."""
        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        kept = self._network_hours_record().get(key, {HOURS: {}, SEEN: {}})
        hours = {**kept[HOURS], **shortened(part["hours"] if part else {})}
        return {int(hour): hours[hour] for hour in sorted(hours, key=int)}, {int(hour): row for hour, row in kept[SEEN].items()}

    def network_more_rows(self, key: str) -> dict[int, list[int]]:
        """What else each hour of a network keeps, this hour's so far
        included. An hour that has a row was counted, whatever is in it."""
        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        kept = self._network_hours_record().get(key, {MORE: {}})
        return {int(hour): row for hour, row in {**kept[MORE], **shortened(part["hours"] if part else {}, _ALSO_NUMBERS)}.items()}

    def network_hours_download(self, key: str, shown: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
        """One network's hours for the diagnostics download, each device by
        its name and never by its address."""
        hours, seen = self.network_hour_rows(key)
        return {
            "columns": list(KEPT),
            HOURS: {_when(hour): row for hour, row in hours.items()},
            "also": list(ALSO),
            MORE: {_when(hour): row for hour, row in sorted(self.network_more_rows(key).items())},
            SEEN: {
                _when(hour): [{**shown(node), **dict(zip(HAPPENED, row))} for node, row in devices.items()]
                for hour, devices in sorted(seen.items())
            },
        }


def _when(hour: int) -> str:
    return dt_util.utc_from_timestamp(hour).isoformat()
