# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: connectivity_record.py, Version: 0.30.15 (2026-11-30)

"""Connectivity sensors recorded for information only (rule STACK-21).

Many integrations give a device a binary sensor of class connectivity,
but it does not always mean the device can be reached. On testers'
houses: TP-Link's "Cloud connection" reads off when TP-Link's cloud is
down and the light still works; an SMLIGHT coordinator's "Ethernet"
reads off when it runs on Wi-Fi; a Tesla's "Charge cable" reads off
when the car is unplugged; a Starlink's reads off when the internet
link is. Trusted as the device's own word, each would list working
devices or hide a frozen one.

So only Lightwave's and Tado's sensors, proven on testers' houses, are
used to judge a device (rules STACK-16, STACK-20). Every other one is
shown on its device's page in Advanced and kept in the download, so a
tester's file can show what it means before its integration is added
to the trusted list. None of them changes how any device is judged.
"""

from __future__ import annotations

from typing import Any

from homeassistant.helpers import entity_registry as er

from .stacks import is_connection_sensor, is_hub_link, is_node_status

CONNECTIVITY = "connectivity"
STATE_WORDS = {"on": "Connected", "off": "Disconnected"}


class ConnectivityRecordMixin:
    """Every connectivity sensor not trusted to judge a device (rule STACK-21)."""

    hass: Any
    _watched: dict[str, str]

    def _untrusted_connectivity(self, device_id: str) -> list[Any]:
        """The device's switched-on connectivity sensors, from any
        integration, that are not used to judge it."""
        domain = self._watched.get(device_id)
        found = []
        for ent in er.async_entries_for_device(er.async_get(self.hass), device_id):
            if ent.domain != "binary_sensor" or ent.disabled_by is not None:
                continue
            if (ent.device_class or ent.original_device_class) != CONNECTIVITY:
                continue
            if is_connection_sensor(ent.platform, ent) or is_hub_link(domain, ent) or is_node_status(domain, ent):
                continue
            found.append(ent)
        return sorted(found, key=lambda ent: ent.entity_id)

    def other_connectivity(self, device_id: str) -> list[dict[str, Any]]:
        """What the device's page shows of each: its name and what it reads."""
        rows = []
        for ent in self._untrusted_connectivity(device_id):
            state = self.hass.states.get(ent.entity_id)
            reading = state.state if state is not None else None
            rows.append({
                "name": ent.name or ent.original_name or ent.entity_id,
                "integration": ent.platform,
                "reads": STATE_WORDS.get(reading or "", "Not known"),
            })
        return rows

    def connectivity_record(self, share_names: bool = True) -> list[dict[str, Any]]:
        """Each watched device's untrusted connectivity sensors, for the
        download. The sensor's name is its integration's own key for it,
        never one a person gave it; the integration's own name is added
        only where names are shared, since an older integration can put
        the device's name in it (rule STOR-21)."""
        rows = []
        for device_id in sorted(self._watched):
            for ent in self._untrusted_connectivity(device_id):
                state = self.hass.states.get(ent.entity_id)
                rows.append({
                    "device_id": device_id,
                    "integration": ent.platform,
                    "device_integration": self._watched.get(device_id),
                    "sensor": ent.translation_key or (ent.original_name if share_names else None),
                    "state": state.state if state is not None else None,
                })
        return rows
