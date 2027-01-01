# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: way_home.py, Version: 0.33.15 (2027-01-01)

"""Its Way Home as a picture: what is said of each device on a route
(rule DEV-21).

A route names the devices between one device and its coordinator. A name
says nothing to somebody who does not know the house, and a strong link
says nothing of a router that keeps failing, so each device on the way
comes with its type and with what went wrong with it in the last seven
days: how often it became unavailable, how often it stopped reporting,
and how often it rejoined its network. Everything is read from what is
kept already; nothing is recorded here and no device is asked anything.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from . import attribution
from .const import (
    DATA_SHORT_DROPS,
    DATA_SYSTEM_EVENTS,
    DROP_DEVICE_ID,
    DROP_WENT,
    INC_DEVICE_ID,
    INC_EVENT,
    INC_KIND,
    INC_SUPERSEDED,
    INC_WHEN,
    INCIDENT_OPENED,
    INCIDENT_RESOLVED,
    LOGGER,
    TODO_KIND_FROZEN,
)

# How many days the picture's counts cover.
WAY_DAYS = 7
_REJOINED = "rejoined"


def _moment(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


class WayHomeMixin:
    """The coordinator's side of the picture."""

    def way_facts(self, key: str, device_ids: list[str]) -> dict[str, dict[str, Any]]:
        """Each device's type and its last seven days, by device."""
        now = dt_util.utcnow().timestamp()
        since = now - WAY_DAYS * 86400.0
        facts: dict[str, dict[str, Any]] = {}
        counts = {}
        for name, count in (
            ("drops", self._way_drops), ("stopped", self._way_stopped), (_REJOINED, lambda ids, at: self._way_rejoined(key, ids)),
        ):
            try:
                counts[name] = count(device_ids, since)
            except Exception as err:  # noqa: BLE001 - the picture is drawn without one of its counts
                LOGGER.debug("The %s of the devices on a route were not counted: %s", name, err)
                counts[name] = {}
        try:
            problems = self._problem_groups_by_device()  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - the picture is drawn without what is wrong now
            LOGGER.debug("The problems of the devices on a route were not read: %s", err)
            problems = {}
        for device_id in device_ids:
            try:
                words = self.type_words(device_id)  # type: ignore[attr-defined]
            except Exception as err:  # noqa: BLE001 - a type that cannot be read is not set
                LOGGER.debug("The type of a device on a route was not read: %s", err)
                words = None
            facts[device_id] = {"type": words, "now": (problems.get(device_id) or {}).get("groups", []), **{name: found.get(device_id, 0) for name, found in counts.items()}}
        return facts

    def _way_drops(self, device_ids: list[str], since: float) -> dict[str, int]:
        """How often each became unavailable and came back on its own."""
        wanted = set(device_ids)
        found: dict[str, int] = {}
        for row in self.data.get(DATA_SHORT_DROPS) or []:  # type: ignore[attr-defined]
            if not isinstance(row, dict) or row.get(DROP_DEVICE_ID) not in wanted:
                continue
            went = _moment(row.get(DROP_WENT))
            if went is not None and went >= since:
                found[row[DROP_DEVICE_ID]] = found.get(row[DROP_DEVICE_ID], 0) + 1
        return found

    def _way_stopped(self, device_ids: list[str], since: float) -> dict[str, int]:
        """How often each stopped reporting with nothing to explain it, as
        the Daily Brief's Repeat Offenders tells one from the other (rule
        BRIEF-09)."""
        wanted = set(device_ids)
        rows = [
            row for row in self.incident_rows()  # type: ignore[attr-defined]
            if row.get(INC_DEVICE_ID) in wanted and row.get(INC_KIND) == TODO_KIND_FROZEN and _moment(row.get(INC_WHEN)) is not None
        ]
        if not rows:
            return {}
        wins = attribution.windows(self.data.get(DATA_SYSTEM_EVENTS) or [])  # type: ignore[attr-defined]
        found: dict[str, int] = {}
        for row in rows:
            device_id, when = row[INC_DEVICE_ID], float(row[INC_WHEN])
            if row.get(INC_EVENT) != INCIDENT_OPENED or when < since or row.get(INC_SUPERSEDED):
                continue
            closed = min(
                (float(other[INC_WHEN]) for other in rows
                 if other[INC_DEVICE_ID] == device_id and other.get(INC_EVENT) == INCIDENT_RESOLVED and other[INC_WHEN] >= when),
                default=None,
            )
            if attribution.attribute(
                wins, self._watched.get(device_id), self._device_stack(device_id),  # type: ignore[attr-defined]
                self._quiet_from(row), closed, device_id,  # type: ignore[attr-defined]
            ) is None:
                found[device_id] = found.get(device_id, 0) + 1
        return found

    def _way_rejoined(self, key: str, device_ids: list[str]) -> dict[str, int]:
        """How often each rejoined, on a Zigbee2MQTT or a ZHA that
        says so."""
        from .study_network import _NUMBER

        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        if part is None:
            return {}
        first = (dt_util.now().date() - timedelta(days=WAY_DAYS - 1)).isoformat()
        nodes = {node: row[0] for node, row in self._netstudy_devices(key).items() if row[0] in set(device_ids)}  # type: ignore[attr-defined]
        found: dict[str, int] = {}
        for day, rows in part["days"].items():
            if day < first:
                continue
            for node, device_id in nodes.items():
                times = rows.get(node, {}).get(_NUMBER[_REJOINED], 0)
                if times:
                    found[device_id] = found.get(device_id, 0) + times
        return found
