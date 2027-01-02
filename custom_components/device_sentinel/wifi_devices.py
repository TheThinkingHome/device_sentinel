# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/wifi_devices.py, Version: 0.33.18 (2027-01-01)

"""The devices whose word shows that Wi-Fi is up (rule UP-21).

A scan can hear a neighbour's network and miss the house's own, though
it is up. A Wi-Fi device that reports after the network went missing
settles it: the wait before an outage starts again from that report, as
a motion light's timer does from each movement.

Only a device whose report must have crossed the house's Wi-Fi is
trusted. One wired, one read through a maker's cloud, or a Bluetooth
sensor would go on reporting while Wi-Fi is down, and hide the outage.
"""

from __future__ import annotations

from typing import Any

from .const import (
    DATA_DEVICES,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    DEV_LAST_ACTIVITY,
    DEV_SIGNAL_SCALE,
    LOGGER,
    WIFI_BURST_HOLD_SECONDS,
    WIFI_BURST_WINDOW_SECONDS,
    WIFI_LOOKBACK_SECONDS,
    WIFI_SIGNAL_DOMAINS,
)


def _moment(value: Any) -> float | None:
    """A stored time, or None where it is damaged (rule STOR-07)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    return float(value)


class WifiDevicesMixin:
    """Which devices are trusted to say Wi-Fi is up, and when they spoke."""

    def _wifi_trusted(self, device_id: str, domain: str) -> bool:
        """Whether this device's report proves Wi-Fi is up (rule UP-21).

        Its integration talks to it on the local network, it is not on a
        radio stack, and it is known to be on Wi-Fi: it reports its own
        Wi-Fi signal, or its router says it is wireless. A router that
        says it is wired is believed over the signal.
        """
        if device_id in self._radio_owned:  # type: ignore[attr-defined]
            return False
        if not str(self.iot_class_of(domain) or "").startswith("local_"):  # type: ignore[attr-defined]
            return False
        # One update that carries every device's reading is the hub or the
        # service speaking, not the device (rule UP-17).
        if self.is_known_poller(domain):  # type: ignore[attr-defined]
            return False
        tracker = self._wifi_ties.get(device_id)  # type: ignore[attr-defined]
        medium = self.wifi_medium_of(tracker) if tracker is not None else "unknown"  # type: ignore[attr-defined]
        if medium in ("wireless", "wired"):
            return medium == "wireless"
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id) or {}  # type: ignore[attr-defined]
        return domain in WIFI_SIGNAL_DOMAINS and record.get(DEV_SIGNAL_SCALE) == "rssi"

    def on_wifi(self, device_id: str) -> bool:
        """Whether a device is counted under Wi-Fi (rule DASH-17): its
        router sees it and does not put it on a cable, or it reports its
        own Wi-Fi signal."""
        if device_id in self._wifi_wired_devices or device_id in self._wifi_cabled:  # type: ignore[attr-defined]
            return False
        return device_id in self._wifi_ties or self._own_wifi_signal(device_id)  # type: ignore[attr-defined]

    def _own_wifi_signal(self, device_id: str) -> bool:
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
        return (
            self._watched.get(device_id) in WIFI_SIGNAL_DOMAINS  # type: ignore[attr-defined]
            and isinstance(record, dict) and record.get(DEV_SIGNAL_SCALE) == "rssi"
        )

    def trusted_wifi_devices(self) -> dict[str, str | None]:
        """Each trusted device, with the network it says it is on where
        it or its router says so."""
        found: dict[str, str | None] = {}
        for device_id, domain in self._watched.items():  # type: ignore[attr-defined]
            try:
                if self._wifi_trusted(device_id, domain):
                    found[device_id] = self._tracker_band(device_id)[0] or self._device_ssid(device_id)  # type: ignore[attr-defined]
            except Exception as err:  # noqa: BLE001 - one odd device never stops the sweep
                LOGGER.debug("device_sentinel: %s not read as a Wi-Fi device: %s", device_id, err)
        return found

    def wifi_last_word(self, network: str, since: float, now: float) -> float | None:
        """When a trusted device on this network last reported after
        `since`, or None. A device known to be on another network says
        nothing about this one."""
        records = self.data.get(DATA_DEVICES) or {}  # type: ignore[attr-defined]
        latest = None
        for device_id, ssid in self.trusted_wifi_devices().items():
            if ssid is not None and ssid != network:
                continue
            heard = _moment((records.get(device_id) or {}).get(DEV_LAST_ACTIVITY))
            if heard is not None and since < heard <= now and (latest is None or heard > latest):
                latest = heard
        return latest

    def _wifi_failures(self, floor: float) -> list[tuple[float, str]]:
        """The trusted devices listed as failed since `floor`, in order."""
        records = self.data.get(DATA_DEVICES) or {}  # type: ignore[attr-defined]
        found = []
        for device_id in self.trusted_wifi_devices():
            record = records.get(device_id) or {}
            began = _moment(record.get(DEV_FROZEN_SINCE))
            if record.get(DEV_FROZEN_CATEGORY) is not None and began is not None and began >= floor:
                found.append((began, device_id))
        return sorted(found)

    def wifi_waiting_held(self, now: float) -> set[str]:
        """Trusted devices whose rows wait while a network is missing and
        not yet judged (rule UP-15): the outage claims them if one is
        declared. None waits past WIFI_BURST_HOLD_SECONDS from its own
        failure."""
        since = self.wifi_missing_since  # type: ignore[attr-defined]
        if since is None:
            return set()
        return {
            device_id for began, device_id in self._wifi_failures(since - WIFI_LOOKBACK_SECONDS)
            if 0.0 <= now - began <= WIFI_BURST_HOLD_SECONDS
        }

    def wifi_first_to_notice(self, network: str, since: float) -> float:
        """The start of an outage the scan declared: the first of two or
        more trusted devices that failed together in the five minutes
        before it, else `since` (rule UP-15). A scan can go on listing a
        network for a minute or two after it has gone. One device alone
        may have been unplugged, and keeps its own row. Nor does one that
        failed before another last reported: Wi-Fi was up then."""
        floor = since - WIFI_LOOKBACK_SECONDS
        floor = max(floor, self.wifi_last_word(network, floor, since) or floor)
        before = [began for began, _ in self._wifi_failures(floor) if began < since]
        for first, second in zip(before, before[1:]):
            if second - first <= WIFI_BURST_WINDOW_SECONDS:
                return first
        return since
