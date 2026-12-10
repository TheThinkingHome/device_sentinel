# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/battery_low_at.py, Version: 0.31.3 (2026-12-10)

"""A low battery line for one device, set on its page (rule BAT-03).

The Low Battery settings hold one line for each battery type. A device
whose cell reads low long before it stops, or keeps working well under
its type's line, takes a line of its own: the Low at row under Battery
level on its device page, set with the pencil. It decides that device
alone; every other device keeps its type's line, and clearing it puts
the device back on its type's line.

It is an answer, so it lives in the answers file beside the power and
type answers (rule STOR-20), stays through a Data Trim (rule CFG-10),
and goes when its device has left Home Assistant.

The answers file's part: {"low_at": {device_id: {"percent": 15, "set": time}}}.
"""

from __future__ import annotations

from typing import Any

from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .const import DATA_DEVICES, LOW_THRESHOLD_MAX, LOW_THRESHOLD_MIN


def _percent_ok(value: Any) -> int | None:
    """A whole percentage the settings' sliders could give, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value or int(value) != value:  # NaN, or not whole
        return None
    percent = int(value)
    return percent if LOW_THRESHOLD_MIN <= percent <= LOW_THRESHOLD_MAX else None


class BatteryLowAtMixin:
    """The coordinator's side of the Low at row."""

    def _low_at(self) -> dict[str, dict[str, Any]]:
        """This coordinator's lines, never a dictionary shared between two."""
        if "_battery_low_at" not in self.__dict__:
            self._battery_low_at = {}
        return self._battery_low_at

    def _low_at_read(self, payload: Any) -> int:
        """Take the lines from the answers file; a malformed one, or one a
        hand edit put outside 1 to 99%, is dropped and counted (rule
        STOR-09)."""
        kept: dict[str, dict[str, Any]] = {}
        dropped = 0
        if isinstance(payload, dict):
            for device_id, raw in payload.items():
                percent = _percent_ok(raw.get("percent")) if isinstance(raw, dict) else None
                when = raw.get("set") if isinstance(raw, dict) else None
                if isinstance(device_id, str) and percent is not None and isinstance(when, str):
                    kept[device_id] = {"percent": percent, "set": when[:64]}
                else:
                    dropped += 1
        elif payload is not None:
            dropped += 1
        self._battery_low_at = kept
        return dropped

    def _low_at_payload(self) -> dict[str, dict[str, Any]]:
        return {device_id: dict(entry) for device_id, entry in self._low_at().items()}

    def device_low_at(self, device_id: str | None) -> int | None:
        """The device's own low line, or None where it keeps its type's."""
        if not device_id:
            return None
        entry = self._low_at().get(device_id)
        return entry["percent"] if entry else None

    def low_at_view(self, device_id: str) -> dict[str, Any] | None:
        """What the Low at row shows: the line, whether it is the
        device's own, and its type's line beside it. None for a device
        judged by no battery percentage, which has no Low at row."""
        election = self._battery_entity.get(device_id)  # type: ignore[attr-defined]
        if election is None or election[1]:
            return None
        group = self.battery_group_of(device_id)  # type: ignore[attr-defined]
        type_line = self.low_thresholds[group]  # type: ignore[attr-defined]
        own = self.device_low_at(device_id)
        return {
            "percent": own if own is not None else type_line,
            "own": own is not None,
            "type_line": type_line,
            "group": group,
        }

    def page_set_low_at(self, device_id: str, percent: Any) -> None:
        """Set, change or clear the device's own low line (rule BAT-03).

        None clears it, and the device goes back to its type's line. Only
        a device judged by a battery percentage takes one, as the page
        offers it only there. The battery is judged again at once against
        the new line: a line raised over the level makes it low now, and
        a line lowered under a low cell clears it without waiting for the
        rise a new cell gives, as a line lowered in settings does.
        """
        self._device(device_id)  # type: ignore[attr-defined]
        lines = self._low_at()
        had = lines.get(device_id)
        if percent is None:
            if had is None:
                return
            del lines[device_id]
            what = "low battery line cleared, its type's line used"
        else:
            wanted = _percent_ok(percent)
            if wanted is None:
                raise ValueError(f"Low at takes a whole number from {LOW_THRESHOLD_MIN} to {LOW_THRESHOLD_MAX}%.")
            election = self._battery_entity.get(device_id)  # type: ignore[attr-defined]
            if election is None or election[1]:
                raise ValueError("Low at is for a device that reports its battery as a percentage.")
            if had is not None and had["percent"] == wanted:
                return
            lines[device_id] = {"percent": wanted, "set": dt_util.utcnow().isoformat()}
            what = f"low battery line set to {wanted}%"
        self._answers_save()  # type: ignore[attr-defined]
        self._evaluate_battery(device_id, rejudge=True)  # type: ignore[attr-defined]
        self._page_done(device_id, what)  # type: ignore[attr-defined]

    def _settle_low_at(self) -> None:
        """A line goes when its device has left Home Assistant and its held
        record is gone, as a note does (rules DEV-19, STOR-20)."""
        devices = self.data.get(DATA_DEVICES) or {}  # type: ignore[attr-defined]
        registry = dr.async_get(self.hass)  # type: ignore[attr-defined]
        lines = self._low_at()
        gone = [
            device_id for device_id in lines
            if device_id not in devices and registry.async_get(device_id) is None
        ]
        for device_id in gone:
            del lines[device_id]
        if gone:
            self._answers_save()  # type: ignore[attr-defined]
