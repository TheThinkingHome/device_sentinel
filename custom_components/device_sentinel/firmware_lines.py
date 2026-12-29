# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/firmware_lines.py, Version: 0.33.5 (2026-12-29)

"""The updates drawn on a device's graphs (rule DEV-15).

A device that starts to answer late, lose signal or go quiet often does
so on the day something was updated: the device itself, or the
coordinator, hub or Zigbee2MQTT it reports through. Each update is a
line on its graphs and a row in its firmware history, so the two dates
can be seen together.

A device's own versions are in its record. So are those of a coordinator
or hub that Home Assistant shows as a device. Zigbee2MQTT's own version,
and the firmware it reads from its coordinator, are kept with the bridge.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from typing import Any

from homeassistant.util import dt as dt_util

from .const import (
    BRIDGE_SEEN_FIRMWARES,
    BRIDGE_SEEN_VERSION,
    BRIDGE_SEEN_VERSION_SINCE,
    BRIDGE_SEEN_VERSIONS,
    DATA_BRIDGE_SEEN,
    DATA_DEVICES,
    DEV_FIRMWARE_HISTORY,
    LOGGER,
)

SECONDS_PER_DAY = 86400.0
# The parts of a network's hardware that carry firmware of their own.
_HARDWARE_WITH_FIRMWARE = ("Device", "Controller", "Hub")
# The longest version shown.
_TEXT_MAX = 60


def _when(value: Any) -> float | None:
    """A stored moment that is a real one: a finite number, not before
    2001 and not in the future."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value) if 1e9 <= value <= dt_util.utcnow().timestamp() + SECONDS_PER_DAY else None


def _steps(history: Any) -> Iterator[tuple[str | None, str, float]]:
    """Each update in a history of [version, first seen]: what it ran
    before, what it runs since, and when. The first version is no update;
    a pair of Nones stands for one no longer known."""
    before: str | None = None
    first = True
    for pair in history if isinstance(history, list) else ():
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        if pair[0] is None:
            first = False
            continue
        if not isinstance(pair[0], str) or not pair[0].strip():
            continue
        text, when = pair[0].strip()[:_TEXT_MAX], _when(pair[1])
        if not first and when is not None and text != before:
            yield before, text, when
        before, first = text, False


def changed_parts(before: str | None, after: str) -> tuple[str | None, str]:
    """Only what moved, for a version that names several parts: from
    "core: v3.4.7 / zigbee: 20250220" to "core: v3.4.7 / zigbee: 20261208"
    is "zigbee 20250220" to "zigbee 20261208"."""
    def parts(text: str) -> dict[str, str]:
        named = [part.partition(": ") for part in text.split(" / ")]
        return {name: value for name, joint, value in named} if all(joint for _, joint, _ in named) else {}

    was, runs = parts(before or ""), parts(after)
    moved = [(name, was.get(name), value) for name, value in runs.items() if was.get(name) != value]
    if len(runs) < 2 or not was or not moved:
        return before, after
    return (
        ", ".join(f"{name} {value}" for name, value, _new in moved if value) or None,
        ", ".join(f"{name} {value}" for name, _old, value in moved),
    )


class FirmwareLinesMixin:
    """The coordinator's updates for a device's graphs."""

    # -------------------------------------------------------- recording

    def _note_bridge_text(self, stack: str, key: str, text: str, known: list[list[Any]]) -> None:
        """Add a version a bridge has not given last, dated now. `known`
        is what an older release recorded, for a history that begins here."""
        entry = self.data.setdefault(DATA_BRIDGE_SEEN, {}).setdefault(stack, {})  # type: ignore[attr-defined]
        history = entry.get(key)
        if not isinstance(history, list):
            history = list(known)
        last = history[-1][0] if history and isinstance(history[-1], (list, tuple)) and history[-1] else None
        if last == text and isinstance(entry.get(key), list):
            return
        if last != text:
            history.append([text, dt_util.utcnow().timestamp()])
        cutoff = dt_util.utcnow().timestamp() - self.retention_days * SECONDS_PER_DAY  # type: ignore[attr-defined]
        entry[key] = [
            pair for index, pair in enumerate(history)
            if index == len(history) - 1
            or not isinstance(history[index + 1], (list, tuple))
            or len(history[index + 1]) != 2
            or (_when(history[index + 1][1]) or 0.0) >= cutoff
        ]
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    def _record_bridge_firmware(self, stack: str, firmware: str) -> None:
        """The coordinator's firmware as Zigbee2MQTT reads it (rule DEV-15)."""
        self._note_bridge_text(stack, BRIDGE_SEEN_FIRMWARES, firmware, [])

    # ---------------------------------------------------------- reading

    def _coordinator_devices(self, key: str) -> list[str]:
        """The devices that are a network's coordinator, controller or hub."""
        return [
            row["device_id"] for row in self._network_hardware(key)  # type: ignore[attr-defined]
            if row.get("device_id") and row.get("label") in _HARDWARE_WITH_FIRMWARE
        ]

    def _network_updates(self, key: str, device_id: str | None) -> list[dict[str, Any]]:
        """The updates of one network's coordinator, controller or hub, and
        of its Zigbee2MQTT."""
        records = self.data.get(DATA_DEVICES) or {}  # type: ignore[attr-defined]
        found: list[dict[str, Any]] = []
        for hardware in self._coordinator_devices(key):
            record = records.get(hardware)
            if hardware == device_id or not isinstance(record, dict):
                continue
            name = self._device_name(hardware)  # type: ignore[attr-defined]
            found += [self._update(name, False, *step) for step in _steps(record.get(DEV_FIRMWARE_HISTORY))]
        entry = (self.data.get(DATA_BRIDGE_SEEN) or {}).get(key)  # type: ignore[attr-defined]
        if isinstance(entry, dict):
            # The same update, read a second time through Zigbee2MQTT.
            told = [row["when"] for row in found]
            found += [
                self._update("Coordinator", False, *step) for step in _steps(entry.get(BRIDGE_SEEN_FIRMWARES))
                if not any(abs(step[2] - when) < SECONDS_PER_DAY for when in told)
            ]
            versions = entry.get(BRIDGE_SEEN_VERSIONS)
            found += [self._update("Zigbee2MQTT", False, *step) for step in _steps(versions)]
        # What else changed around it, such as its channel (rule SIG-32).
        return found + self.network_changes(key)  # type: ignore[attr-defined]

    @staticmethod
    def _update(name: str | None, own: bool, before: str | None, after: str, when: float) -> dict[str, Any]:
        was, now = changed_parts(before, after)
        moment = dt_util.utc_from_timestamp(when)
        return {
            "name": name, "own": own, "from": was, "to": now, "when": when,
            "at": moment.isoformat(), "day": dt_util.as_local(moment).date().isoformat(),
        }

    def device_updates_seen(self, device_id: str, record: dict[str, Any]) -> list[dict[str, Any]]:
        """Each recorded update of a device and of what it reports through,
        oldest first (rule DEV-15). A fault reading one leaves the page
        without the lines, never without the page."""
        try:
            found = [self._update(None, True, *step) for step in _steps(record.get(DEV_FIRMWARE_HISTORY))]
            for key in self.device_networks(device_id):  # type: ignore[attr-defined]
                found += self._network_updates(key, device_id)
        except Exception as err:  # noqa: BLE001 - shown only, never judged
            LOGGER.debug("Updates for %s not read: %s", device_id, err)
            return []
        found.sort(key=lambda row: (row["when"], not row["own"]))
        for row in found:
            row.pop("when")
        return found


def bridge_versions_known(entry: Any) -> list[list[Any]]:
    """What a release before this one kept of a bridge's Zigbee2MQTT: its
    version, and when it changed to it from one that was not kept."""
    version = entry.get(BRIDGE_SEEN_VERSION) if isinstance(entry, dict) else None
    if not isinstance(version, str) or not version:
        return []
    since = _when(entry.get(BRIDGE_SEEN_VERSION_SINCE))
    return [[version, None]] if since is None else [[None, None], [version, since]]
