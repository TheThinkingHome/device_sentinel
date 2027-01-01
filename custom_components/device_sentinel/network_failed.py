# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_failed.py, Version: 0.33.17 (2027-01-01)

"""The messages a Zigbee coordinator gave up on, and the device they go
with (rule STACK-35).

A Silicon Labs coordinator counts the messages it could not deliver, hour
by hour, and does not say which device they were for. Each device's own
messages are kept by the hour too. Where one device's busy hours are the
hours with the failures, and no other device's are, it is named.

It is a comparison and never a proof: nothing judges or alerts.
"""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import LOGGER
from .stack_z2m import is_instance

# The hours compared, and how many of them must have been counted. On the
# first house, with less than three days another device was named now and
# then; with three it was the same one or none.
FAILED_DAYS = 7
FAILED_HOURS_LEAST = 60
# How closely a device's hours must go with the failures, where 1 is
# exactly, and by how much more than any other device's.
ALIKE_LEAST = 0.7
ALIKE_LEAD = 0.2
# Too few failures say nothing.
FAILED_LEAST = 100
# The newest hours, each told with its own number.
FAILED_HOURS_TOLD = 6
# A device busy in fewer hours than this was there by chance, and one
# silent in fewer leaves nothing to compare.
ACTIVE_HOURS_LEAST = 8


def alike(one: list[int], other: list[int]) -> float:
    """How closely two counts rise and fall together, from -1 to 1."""
    count = len(one)
    if count < 2:
        return 0.0
    mean_one, mean_other = sum(one) / count, sum(other) / count
    spread_one = sum((value - mean_one) ** 2 for value in one)
    spread_other = sum((value - mean_other) ** 2 for value in other)
    if spread_one <= 0 or spread_other <= 0:
        return 0.0
    return sum((a - mean_one) * (b - mean_other) for a, b in zip(one, other)) / math.sqrt(spread_one * spread_other)


def goes_with(failed: list[int], sent: dict[str, list[int]]) -> dict[str, Any] | None:
    """The device whose messages go with the failures, or None where no one
    device's clearly do. With how many failed in its busiest quarter of
    the hours and in its quietest."""
    if len(failed) < FAILED_HOURS_LEAST or sum(failed) < FAILED_LEAST or not sent:
        return None
    marks = sorted(((alike(failed, counts), node) for node, counts in sent.items()), reverse=True)
    best, node = marks[0]
    second = marks[1][0] if len(marks) > 1 else 0.0
    counts = sent[node]
    if best < ALIKE_LEAST or best - second < ALIKE_LEAD or sum(1 for each in counts if each) < ACTIVE_HOURS_LEAST:
        return None
    order = sorted(range(len(counts)), key=lambda at: counts[at])
    quarter = max(1, len(order) // 4)
    quiet, busy = order[:quarter], order[-quarter:]
    return {
        "node": node, "alike": round(best, 2),
        "busy": round(sum(failed[at] for at in busy) / quarter), "quiet": round(sum(failed[at] for at in quiet) / quarter),
    }


class NetworkFailedMixin:
    """The coordinator's side of the messages it gave up on."""

    def network_failed(self, key: str) -> dict[str, Any] | None:
        """What a Zigbee2MQTT's page tells of them, or None where its
        coordinator does not count them. It never raises."""
        try:
            return self._network_failed(key)
        except Exception as err:  # noqa: BLE001 - the page is shown without it
            LOGGER.debug("The messages %s gave up on were not worked out: %s", key, err)
            return None

    def _network_failed(self, key: str) -> dict[str, Any] | None:
        from .study_network import _NUMBER

        if not self.network_health_on() or not is_instance(key):  # type: ignore[attr-defined]
            return None
        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        if part is None:
            return None
        gave_up, tried = _NUMBER["messages_failed"], (_NUMBER["messages_delivered"], _NUMBER["radio_delivered"])
        now = dt_util.utcnow()
        oldest = now.timestamp() - FAILED_DAYS * 86400
        by_day = self.network_day_rows(key)  # type: ignore[attr-defined]
        today = dt_util.now().date()
        weeks: list[int | None] = []
        for back in (0, 1):
            days = [by_day[day] for day in ((today - timedelta(days=at + back * 7)).isoformat() for at in range(7)) if day in by_day]
            days = [row for row in days if any(row.get(number) for number in tried)]
            # The average of its days, those that were counted.
            weeks.append(round(sum(row.get(gave_up, 0) for row in days) / len(days)) if len(days) >= 3 or (days and not back) else None)
        if weeks[0] is None:
            return None
        nodes = self._netstudy_devices(key)  # type: ignore[attr-defined]
        devices = {node: days for node, days in part["by_hour"].items() if node in nodes}
        # The devices' messages by the hour began to be kept later than the
        # counts. From then on an hour without one was a silent hour.
        began = min((f"{day}T{at:02d}" for days in devices.values() for day, row in days.items() for at, count in enumerate(row) if count), default="9")
        newest: list[list[Any]] = []
        failed: list[int] = []
        sent: dict[str, list[int]] = {node: [] for node in devices}
        for hour, row in sorted(part["hours"].items(), key=lambda one: int(one[0])):
            # An hour is compared where both were counted in it.
            if int(hour) < oldest or not any(row.get(number) for number in tried):
                continue
            at = dt_util.utc_from_timestamp(int(hour))
            newest.append([at.isoformat(), row.get(gave_up, 0)])
            day = at.date().isoformat()
            if at.strftime("%Y-%m-%dT%H") < began:
                continue
            failed.append(row.get(gave_up, 0))
            for node, days in devices.items():
                sent[node].append(days[day][at.hour] if day in days else 0)
        found = goes_with(failed, sent)
        device = None
        if found is not None:
            device_id, name = nodes[found.pop("node")]
            device = {"device_id": device_id, "name": self._device_name(device_id) or name, **found}  # type: ignore[attr-defined]
        return {
            "a_day": weeks, "latest": newest[-FAILED_HOURS_TOLD:], "device": device, "hours": len(failed),
            "hours_needed": FAILED_HOURS_LEAST, "enough": sum(failed) >= FAILED_LEAST,
        }
