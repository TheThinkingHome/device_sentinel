# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_days.py, Version: 0.33.8 (2026-12-30)

"""What the Network Health study counted, kept a day at a time, and a
device's commands that Zigbee2MQTT could not deliver.

The study keeps fourteen days of hours (rule STACK-26), too few to
compare the two weeks before a change with the two weeks after it. At
midnight each finished day is added up and kept for as long as How Much
History to Keep (rule STACK-28).

Why a command failed is in the study's own events (rule DEV-22). Nothing
here judges a network or a device.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import DATA_NETWORK_DAYS, NETWORK_STUDY_DAYS, NETWORK_STUDY_KEY
from .normalise import COUNT_HIGHEST
from .stack_z2m import is_instance
from .study_network import FIELDS, _clean_fields, _day_ok

_FAILED = "commands_failed"
# A day this recent has all its hours in the study, so it is added up anew:
# the coordinator's last counters of a day come after its midnight.
_LATE_DAYS = 2
_HIGHEST = {str(number) for number, name in enumerate(FIELDS) if name.endswith("_max")}


def clean_network_days(raw: Any) -> dict[str, dict[str, dict[str, int]]]:
    """The stored days, each part read with care (rule STOR-07)."""
    if not isinstance(raw, dict):
        return {}
    return {
        key: {
            day: fields for day, row in days.items() if _day_ok(day) and (fields := _clean_fields(row))
        }
        for key, days in raw.items() if isinstance(key, str) and isinstance(days, dict)
    }


def add_up(hours: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    """The hours of the study as days of the house's own clock."""
    days: dict[str, dict[str, int]] = {}
    for hour, row in hours.items():
        day = dt_util.as_local(dt_util.utc_from_timestamp(int(hour))).date().isoformat()
        into = days.setdefault(day, {})
        for number, count in row.items():
            held = into.get(number, 0)
            into[number] = max(held, count) if number in _HIGHEST else min(held + count, COUNT_HIGHEST)
    return days


class NetworkDaysMixin:
    """The coordinator's side of the kept days."""

    def _network_days_record(self) -> dict[str, dict[str, dict[str, int]]]:
        raw = self.data.get(DATA_NETWORK_DAYS)  # type: ignore[attr-defined]
        if isinstance(raw, dict) and id(raw) == self.__dict__.get("_network_days_checked"):
            return raw
        record = clean_network_days(raw)
        self.data[DATA_NETWORK_DAYS] = record  # type: ignore[attr-defined]
        self._network_days_checked = id(record)
        return record

    def network_days_fold(self) -> None:
        """Keep each finished day before the study lets its hours go. A
        day kept is not added up again once it is two days old: by the end
        some of its hours are gone."""
        today = dt_util.now().date()
        oldest = (today - timedelta(days=int(self.retention_days))).isoformat()  # type: ignore[attr-defined]
        late = (today - timedelta(days=_LATE_DAYS)).isoformat()
        record = self._network_days_record()
        for key, part in self._netstudy_record().items():  # type: ignore[attr-defined]
            kept = record.setdefault(key, {})
            for day, row in add_up(part["hours"]).items():
                if day < today.isoformat() and (day not in kept or day >= late):
                    kept[day] = row
        for key, kept in list(record.items()):
            record[key] = {day: row for day, row in kept.items() if oldest <= day < today.isoformat()}
            if not record[key]:
                del record[key]

    def network_day_rows(self, key: str) -> dict[str, dict[str, int]]:
        """One network's counts by the day, today's so far included."""
        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        held = add_up(part["hours"] if part else {})
        late = (dt_util.now().date() - timedelta(days=_LATE_DAYS)).isoformat()
        return {**held, **self._network_days_record().get(key, {}), **{day: row for day, row in held.items() if day >= late}}

    def network_messages(self, key: str) -> dict[str, dict[str, int]]:
        """The messages a Zigbee2MQTT's coordinator sent by the day, and
        those that got no answer, as the commands are counted. None where
        its radio is not counted, and none once the choice is taken off."""
        from .network_health import figures

        if NETWORK_STUDY_KEY not in self.studied or not is_instance(key):  # type: ignore[attr-defined]
            return {}
        found = {}
        for day, row in self.network_day_rows(key).items():
            sums = figures([row])
            sent = sums["answered"] + sums["unanswered"]
            if sent:
                found[day] = {"commands": sent, "missed": sums["unanswered"], "slow": 0}
        return found

    def device_setup(self, device_id: str) -> dict[str, Any] | None:
        """When Zigbee2MQTT last failed to set a device up, or None where
        it has not in the days the study keeps, or has since managed to
        (rule DEV-23)."""
        if NETWORK_STUDY_KEY not in self.studied:  # type: ignore[attr-defined]
            return None
        for key in self.device_networks(device_id):  # type: ignore[attr-defined]
            part = self._netstudy_record().get(key) if is_instance(key) else None  # type: ignore[attr-defined]
            if part is None:
                continue
            node = next((node for node, row in self._netstudy_devices(key).items() if row[0] == device_id), None)  # type: ignore[attr-defined]
            last = next(
                (row for row in reversed(part["events"]) if row[2] == node and row[1] in ("setup_failed", "set_up")), None)
            if node is None or last is None or last[1] == "set_up":
                return None
            return {
                "network_name": self.network_name(key),  # type: ignore[attr-defined]
                "at": dt_util.utc_from_timestamp(last[0]).isoformat(),
            }
        return None

    def device_failures(self, device_id: str) -> dict[str, Any] | None:
        """A device's commands that Zigbee2MQTT could not deliver in the
        days the study keeps, and why, or None where there were none."""
        if NETWORK_STUDY_KEY not in self.studied:  # type: ignore[attr-defined]
            return None
        for key in self.device_networks(device_id):  # type: ignore[attr-defined]
            part = self._netstudy_record().get(key) if is_instance(key) else None  # type: ignore[attr-defined]
            if part is None:
                continue
            node = next((node for node, row in self._netstudy_devices(key).items() if row[0] == device_id), None)  # type: ignore[attr-defined]
            number = str(FIELDS.index(_FAILED))
            failed = sum(devices.get(node, {}).get(number, 0) for devices in part["days"].values())
            if node is None or not failed:
                return None
            reasons: dict[str, list[int]] = {}
            for at, what, who, why in part["events"]:
                if who == node and what == _FAILED:
                    reasons.setdefault(why, []).append(at)
            return {
                "network_name": self.network_name(key),  # type: ignore[attr-defined]
                "failed": failed,
                "days": NETWORK_STUDY_DAYS,
                "since": dt_util.utc_from_timestamp(part["since"]).isoformat() if part["since"] is not None else None,
                "reasons": [
                    {"why": why, "times": len(times), "last": dt_util.utc_from_timestamp(max(times)).isoformat()}
                    for why, times in sorted(reasons.items(), key=lambda one: (-len(one[1]), one[0]))
                ],
            }
        return None
