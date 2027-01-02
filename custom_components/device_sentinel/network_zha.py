# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_zha.py, Version: 0.33.18 (2027-01-01)

"""What happens on a ZHA network, and its signal by day (rule STACK-33).

ZHA writes no account of itself, so this is what can be seen of it from
inside Home Assistant: a device that joined with pairing closed, one a
person paired or removed, and a router that ZHA stopped reaching.

ZHA says a device joined only where it is new or came back under another
network address, so a device that rejoins under the same one is not
counted. The page says so.

Nothing here sends anything, and nothing judges a device.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import median, quantiles
from typing import Any

from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from . import stack_zha
from .const import DATA_DEVICES, DEV_SIGNAL_DAILY_P50, DEV_SIGNAL_SCALE, LOGGER, SIGNAL_SCALE_RSSI, STACK_ZHA, WIFI_KEY
from .daily_dates import FAMILY_SIGNAL, dates_for
from .network_zwave import EVENTS_SHOWN, zwave_rows
from .study_stacks import _read, live_entries

# What is counted by the hour too, for as long as the history.
_BY_HOUR = ("rejoined", "went_offline")
WEEK = 7
# A device silent for longer than this is not one whose route is missing.
HEARD_SECONDS = 86400.0
# The fewest devices a day's middle is taken of, and the fewest days drawn.
SIGNAL_DEVICES_LEAST = 5
SIGNAL_DAYS_LEAST = 3
# A device counts in the chart where it was heard on this share of its
# days: one added last week would move the line by itself.
SIGNAL_SHARE_LEAST = 0.5


class NetworkZhaMixin:
    """The coordinator's side of what happens on a ZHA network."""

    def zha_happened(self, address: str, what: str, name: str | None = None) -> None:
        """A device rejoined, was paired or was removed, as ZHA said it."""
        if not self.network_health_on():  # type: ignore[attr-defined]
            return
        now = dt_util.utcnow().timestamp()
        part = self._netstudy_part(STACK_ZHA, now)  # type: ignore[attr-defined]
        if what == "device_removed":
            held = self._netstudy_state()["names"].get(STACK_ZHA, {}).get(address) or name  # type: ignore[attr-defined]
            if held:
                part["gone"][address] = held[:120]
        elif what == "device_added":
            part["gone"].pop(address, None)
        self._zha_note(what, address, now)

    def _zha_note(self, what: str, address: str, now: float) -> None:
        self._zwave_note(STACK_ZHA, what, address, "", now)  # type: ignore[attr-defined]
        if what in _BY_HOUR:
            self.network_hours_seen(STACK_ZHA, now, address, what)  # type: ignore[attr-defined]

    def _zha_follow(self, now: float) -> None:
        """Once a minute: a router ZHA reached a minute ago and does not
        now has gone offline."""
        part = self._netstudy_part(STACK_ZHA, now)  # type: ignore[attr-defined]
        if part["heard"] is None:
            part["heard"] = round(now)
            self._netstudy_state()["unsaved"] = True  # type: ignore[attr-defined]
        state = self._netstudy_state()  # type: ignore[attr-defined]
        gateway = _read(self.hass.data.get(STACK_ZHA), "gateway_proxy")  # type: ignore[attr-defined]
        proxies = _read(gateway, "device_proxies")
        # Held by the object itself: a reloaded ZHA begins again.
        same = state.get("zha_gateway") is gateway
        state["zha_gateway"] = gateway
        before = state.get("zha_up", {}) if same else {}
        up = {}
        for key, proxy in list(proxies.items()) if hasattr(proxies, "items") else ():
            device = _read(proxy, "device")
            available = _read(device, "available")
            if _read(device, "is_mains_powered") is not True or _read(device, "is_coordinator") is True or not isinstance(available, bool):
                continue
            up[str(key).lower()] = available
        state["zha_up"] = up
        lost = [address for address, there in up.items() if not there and before.get(address)]
        for address in lost:
            self._zha_note("went_offline", address, now)
        state["names"][STACK_ZHA] = {node: row[1] for node, row in self._netstudy_devices(STACK_ZHA).items()}  # type: ignore[attr-defined]

    # ----------------------------------------------------------- views

    def network_zha(self, key: str) -> dict[str, Any] | None:
        """What ZHA's page tells of what happened, or None where Network
        Health is off or the network is not ZHA."""
        if not self.network_health_on() or key != STACK_ZHA:  # type: ignore[attr-defined]
            return None
        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        if part is None or part["heard"] is None:
            return None
        nodes = self._netstudy_devices(key)  # type: ignore[attr-defined]

        def who(node: str) -> dict[str, Any]:
            device_id, name = nodes.get(node, (None, None))
            if device_id is None:
                return {"device_id": None, "name": part["gone"].get(node) or "a device no longer here"}
            return {"device_id": device_id, "name": self._device_name(device_id) or name}  # type: ignore[attr-defined]

        return {
            "since": _iso(part["heard"]),
            "rejoins": self._zha_weeks(part, "rejoined", who),
            "offline": self._zha_weeks(part, "went_offline", who),
            "latest": [
                {"what": row["what"], "times": row["times"], **who(row["node"]), "at": _iso(row["at"]), "since": _iso(row["since"])}
                for row in zwave_rows(part)[:EVENTS_SHOWN]
            ],
        }

    def _zha_weeks(self, part: dict[str, Any], what: str, who: Any) -> list[dict[str, Any]]:
        """How often this happened to each device in the last seven days,
        and in the seven before once two whole weeks were counted."""
        from .study_network import _NUMBER

        today = dt_util.now().date()
        weeks = ((today - timedelta(days=WEEK - 1)).isoformat(), (today - timedelta(days=2 * WEEK - 1)).isoformat())
        began = dt_util.as_local(dt_util.utc_from_timestamp(part["heard"])).date().isoformat()
        compared = began < weeks[1]
        counts: dict[str, list[int]] = {}
        for day, devices in part["days"].items():
            at = 0 if day >= weeks[0] else 1
            if day < weeks[1]:
                continue
            for node, row in devices.items():
                if times := row.get(_NUMBER[what], 0):
                    counts.setdefault(node, [0, 0])[at] += times
        last = {node: at for at, said, node, _why in part["events"] if said == what}
        rows = [
            {**who(node), "times": new, "before": old if compared else None, "last": _iso(last[node]) if node in last else None}
            for node, (new, old) in counts.items()
        ]
        return sorted(rows, key=lambda row: (-row["times"], -(row["before"] or 0), str(row["name"]).casefold()))

    def zha_unplaced(self, device_ids: list[str]) -> dict[str, Any] | None:
        """Of the devices with no route: how many were heard in the last
        day, how many of those run on a battery, and how many are silent.
        None where every device has one, or none can be read."""
        if not device_ids:
            return None
        registry = dr.async_get(self.hass)  # type: ignore[attr-defined]
        mains = stack_zha.mains_by_ieee(self.hass)  # type: ignore[attr-defined]
        now = dt_util.utcnow().timestamp()
        heard = battery = silent = 0
        for device_id in device_ids:
            device = registry.async_get(device_id)
            if device is None:
                continue
            seen = stack_zha.last_heard(self.hass, device)  # type: ignore[attr-defined]
            if seen is None or now - seen > HEARD_SECONDS:
                silent += 1
                continue
            heard += 1
            try:
                battery += mains.get(stack_zha._ieee_of(device)) is False
            except StopIteration:
                continue
        if not mains:
            return None
        radio = next((str(entry.data.get("radio_type") or "").lower() for entry in live_entries(self.hass, STACK_ZHA)), "")  # type: ignore[attr-defined]
        return {"heard": heard, "battery": battery, "silent": silent, "deconz": radio == "deconz"}

    def network_signal_days(self, key: str) -> dict[str, Any] | None:
        """The middle signal of a ZHA or Wi-Fi network's devices by the day, and the
        range half of them were in, or None where there is too little."""
        if key not in (STACK_ZHA, WIFI_KEY):
            return None
        yesterday = dt_util.now().date() - timedelta(days=1)
        first = yesterday - timedelta(days=int(self.retention_days) - 1)  # type: ignore[attr-defined]
        devices: list[dict[date, float]] = []
        for device_id in self._network_members().get(key, []):  # type: ignore[attr-defined]
            try:
                found = _signal_by_day(self.data[DATA_DEVICES].get(device_id), yesterday)  # type: ignore[attr-defined]
            except Exception as err:  # noqa: BLE001 - one device's history never costs the chart
                LOGGER.debug("The signal history of %s was not read: %s", device_id, err)
                continue
            found = {day: value for day, value in found.items() if first <= day <= yesterday}
            if found:
                devices.append(found)
        every = {day for found in devices for day in found}
        if not every:
            return None
        begun, ended = min(every), max(every)
        least = SIGNAL_SHARE_LEAST * len(every)
        devices = [found for found in devices if len(found) >= least]
        days = []
        for at in range((ended - begun).days + 1):
            day = begun + timedelta(days=at)
            values = [found[day] for found in devices if day in found]
            if len(values) < SIGNAL_DEVICES_LEAST:
                days.append(None)
                continue
            low, _middle, high = quantiles(values, n=4, method="inclusive")
            days.append([round(median(values), 1), round(low, 1), round(high, 1), len(values)])
        if sum(day is not None for day in days) < SIGNAL_DAYS_LEAST:
            return None
        while days[0] is None:
            days.pop(0)
            begun += timedelta(days=1)
        while days[-1] is None:
            days.pop()
        return {"first": begun.isoformat(), "days": days, "devices": len(devices)}


def _signal_by_day(record: Any, yesterday: date) -> dict[date, float]:
    """A device's middle signal of each day, in dBm."""
    if not isinstance(record, dict) or record.get(DEV_SIGNAL_SCALE) != SIGNAL_SCALE_RSSI:
        return {}
    held = record.get(DEV_SIGNAL_DAILY_P50) or []
    return {
        day: float(value) for day, value in zip(dates_for(record, FAMILY_SIGNAL, len(held), yesterday), held)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and -130 <= value < 0
    }


def _iso(moment: float) -> str:
    return dt_util.utc_from_timestamp(moment).isoformat()
