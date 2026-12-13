# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/switch_on_to_watch.py, Version: 0.31.6 (2026-12-12)

"""A device set aside with something switched off it could be watched by
(rules WATCH-04, REC-05).

A device whose only entities switched on are buttons or firmware
notices has nothing that can report, so it is set aside. Its integration
may have switched off a sensor that does report, as Matter switches off
a SwitchBot Hub 3's Wi-Fi RSSI: switched on, it makes the device
watched. The Switch On to Watch card names that one sensor per device,
with a button that switches it on.

The best sensor is the one that reports most often. A switched-off
sensor has no readings, so that is judged by its kind: Last Seen first,
then a signal sensor, RSSI before LQI, as the signal rules judge RSSI
where a device has both, then a sensor that measures something and
changes on its own, power first. Uptime and other times, counters such
as Reboot Count, firmware notices and buttons change only at a reboot or
an update, so they are never named.

A Matter Wi-Fi signal sensor is named only for a node on Wi-Fi with a
reading. Home Assistant makes one for any node that carries Matter's
Wi-Fi diagnostics, and a hub on its cable can carry them with a dummy
reading of 0: switched on, that sensor would never report.
"""

from __future__ import annotations

from typing import Any

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import NOTICE_DOMAINS, SET_ASIDE_NOTICES_ONLY, STACK_MATTER
from .matter_mesh import matter_client, node_of
from .study_stacks import _matter_attributes, _matter_network

# Matter's Wi-Fi diagnostics cluster's RSSI, as the client keeps it.
_MATTER_WIFI_RSSI = "0/54/4"

# Measurements that change on their own, most often first: a plug's power
# moves with its load, a climate reading every few minutes.
WATCH_MEASURES = ("power", "current", "temperature", "humidity", "illuminance", "pressure")
_RANK_LAST_SEEN = 0
_RANK_RSSI = 1
_RANK_OTHER_SIGNAL = 2
_RANK_MEASURE = 3


def _device_class(ent: Any) -> str:
    return str(getattr(ent, "device_class", None) or getattr(ent, "original_device_class", None) or "")


def _unit(ent: Any) -> str:
    return str(getattr(ent, "unit_of_measurement", None) or "")


class SwitchOnToWatchMixin:
    """The coordinator's side of the Switch On to Watch card."""

    def _watch_rank(self, ent: Any) -> int | None:
        """How often a switched-off entity would report, by its kind, or
        None for one that would not make the device watched usefully."""
        if ent.domain in NOTICE_DOMAINS or ent.domain != "sensor":
            return None
        if self._is_last_seen(ent):  # type: ignore[attr-defined]
            return _RANK_LAST_SEEN
        if self._is_signal(ent):  # type: ignore[attr-defined]
            rssi = _device_class(ent) == "signal_strength" or _unit(ent).lower() in ("dbm", "db")
            return _RANK_RSSI if rssi else _RANK_OTHER_SIGNAL
        kind = _device_class(ent)
        if kind in WATCH_MEASURES:
            return _RANK_MEASURE + WATCH_MEASURES.index(kind)
        return None

    def watch_candidate(self, device_id: str) -> Any | None:
        """The one switched-off entity of the device's own integration that
        would make a device set aside for having nothing that reports a
        watched one, the best by its kind; None where there is none
        (rules WATCH-04, REC-05)."""
        held = self._set_aside.get(device_id)  # type: ignore[attr-defined]
        if not held or held[2] != SET_ASIDE_NOTICES_ONLY:
            return None
        domain = held[1]
        best: tuple[tuple[int, str], Any] | None = None
        for ent in er.async_entries_for_device(
            er.async_get(self.hass), device_id, include_disabled_entities=True  # type: ignore[attr-defined]
        ):
            if ent.platform != domain or ent.disabled_by is None:
                continue
            rank = self._watch_rank(ent)
            if rank is None:
                continue
            if rank == _RANK_RSSI and domain == STACK_MATTER and not self._matter_wifi_reading(device_id):
                continue
            key = (rank, ent.entity_id)
            if best is None or key < best[0]:
                best = (key, ent)
        return best[1] if best else None

    def _matter_wifi_reading(self, device_id: str) -> bool:
        """Whether a Matter node could give its Wi-Fi signal: on Wi-Fi, with
        a reading other than nothing or 0 (rule REC-05). A node the client
        cannot be asked about keeps its sensor on offer."""
        device = dr.async_get(self.hass).async_get(device_id)  # type: ignore[attr-defined]
        number = node_of(getattr(device, "identifiers", None))
        client = matter_client(self.hass)  # type: ignore[attr-defined]
        getter = getattr(client, "get_node", None)
        if number is None or not callable(getter):
            return True
        try:
            node = getter(number)
            table = _matter_attributes(node)
            network = _matter_network(node)
        except Exception:  # noqa: BLE001 - another integration's client never raises up
            return True
        if network and "wifi" not in network.split("+"):
            return False
        if _MATTER_WIFI_RSSI in table:
            reading = table[_MATTER_WIFI_RSSI]
            return isinstance(reading, (int, float)) and not isinstance(reading, bool) and reading != 0
        return True

    def watch_candidates(self) -> dict[str, Any]:
        """Every device the Switch On to Watch card lists, with its entity."""
        found: dict[str, Any] = {}
        for device_id in list(self._set_aside):  # type: ignore[attr-defined]
            ent = self.watch_candidate(device_id)
            if ent is not None:
                found[device_id] = ent
        return found

    @staticmethod
    def watch_entity_words(ent: Any) -> str:
        """The entity as its card row names it: its name, else its id."""
        return str(getattr(ent, "name", None) or getattr(ent, "original_name", None) or ent.entity_id)
