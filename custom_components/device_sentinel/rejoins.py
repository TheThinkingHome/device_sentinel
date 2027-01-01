# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: rejoins.py, Version: 0.33.15 (2027-01-01)

"""The devices that keep rejoining their network, for the Daily Brief
(rule BRIEF-20).

A device that loses power for a moment, or loses its router, leaves its
Zigbee network and joins it again within seconds. It is never away for
long enough to be unavailable, so the Problem List has no word of it,
and a wall switch whose wiring is loose can do it a hundred times a day.
Zigbee2MQTT says each time a device joins again; this lists those that
did it often in a day.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import LOGGER, REJOINED_OFTEN, STACK_ZHA
from .stack_z2m import is_instance


class RejoinsMixin:
    """The coordinator's side of the list."""

    def rejoin_rows(self, day: date | None = None) -> list[dict[str, Any]]:
        """Each device that rejoined often on this day or the one before,
        with both counts, the most first. Today with no day given."""
        try:
            return self._rejoin_rows(day or dt_util.now().date())
        except Exception as err:  # noqa: BLE001 - a count never costs the brief its other parts
            LOGGER.debug("The devices that keep rejoining were not read: %s", err)
            return []

    def _rejoin_rows(self, day: date) -> list[dict[str, Any]]:
        from .study_network import _NUMBER

        if not self.network_health_on():  # type: ignore[attr-defined]
            return []
        this, before = day.isoformat(), (day - timedelta(days=1)).isoformat()
        number = _NUMBER["rejoined"]
        rows = []
        for key, part in self._netstudy_record().items():  # type: ignore[attr-defined]
            if not is_instance(key) and key != STACK_ZHA:
                continue
            devices = self._netstudy_devices(key)  # type: ignore[attr-defined]
            counted = {at: part["days"].get(at, {}) for at in (this, before)}
            for node in {*counted[this], *counted[before]}:
                times, earlier = (counted[at].get(node, {}).get(number, 0) for at in (this, before))
                if max(times, earlier) < REJOINED_OFTEN or node not in devices:
                    continue
                device_id = devices[node][0]
                if (
                    device_id not in self._watched  # type: ignore[attr-defined]
                    or device_id in self._muted_devices  # type: ignore[attr-defined]
                    or self._signal_muted(device_id)  # type: ignore[attr-defined]
                ):
                    continue
                rows.append({
                    "device_id": device_id, "name": self._device_name(device_id),  # type: ignore[attr-defined]
                    "network": self.network_name(key), "times": times, "before": earlier,  # type: ignore[attr-defined]
                })
        return sorted(rows, key=lambda row: (-max(row["times"], row["before"]), str(row["name"]).casefold()))
