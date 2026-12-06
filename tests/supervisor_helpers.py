# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/supervisor_helpers.py, Version: 0.30.23 (2026-12-06)

"""A Supervisor for tests, reached the way Home Assistant offers it.

A test's fake answers by path, as the Supervisor's own API does:
"/network/info", "/network/interface/<name>/accesspoints" and
"/os/info". `use_supervisor` puts it behind Home Assistant's own
Supervisor client, so Device Sentinel asks it exactly as it asks a
real one: the Supervisor integration is loaded, and the client hands
back the library's own records (rule CODE-20).

Rows the library cannot read are handed on as they came, so a test
can still show Device Sentinel skipping a row it cannot use.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

CLIENT_KEY = "supervisor_client"
OLD_SLOT = "hassio"

_INTERFACE = {
    "interface": "", "type": "ethernet", "enabled": True, "connected": False,
    "primary": False, "mac": "00:00:00:00:00:00", "ipv4": None, "ipv6": None,
    "wifi": None, "vlan": None, "mdns": None, "llmnr": None,
}
_WIFI = {"mode": "infrastructure", "auth": "wpa-psk", "ssid": "", "signal": None}
_DOCKER = {"interface": "hassio", "address": "172.30.32.0/23",
           "gateway": "172.30.32.1", "dns": "172.30.32.3"}
_OS = {"version": "18.4", "version_latest": "18.4", "version_pending": None,
       "update_available": False, "board": None, "boot": "A",
       "data_disk": "/dev/sda", "boot_slots": {}}


def _data(answer: Any) -> dict[str, Any]:
    payload = answer.get("data") if isinstance(answer, dict) else None
    return payload or answer or {}


def _interface(row: Any) -> Any:
    from aiohasupervisor.models.network import NetworkInterface

    if not isinstance(row, dict):
        return row
    full = {**_INTERFACE, **row}
    if isinstance(row.get("wifi"), dict):
        full["wifi"] = {**_WIFI, **row["wifi"]}
    try:
        return NetworkInterface.from_dict(full)
    except Exception:  # noqa: BLE001 - an unreadable row is handed on
        return row


def _point(row: Any) -> Any:
    from aiohasupervisor.models import AccessPoint

    try:
        return AccessPoint.from_dict({"mode": "infrastructure", **row})
    except Exception:  # noqa: BLE001 - an unreadable row is handed on
        return row


class _Network:
    def __init__(self, fake: Any) -> None:
        self._fake = fake

    async def info(self) -> Any:
        from aiohasupervisor.models import NetworkInfo

        answer = await self._fake.send_command("/network/info", method="get")
        info = NetworkInfo.from_dict({"interfaces": [], "docker": _DOCKER,
                                      "host_internet": True, "supervisor_internet": True})
        rows = [_interface(row) for row in _data(answer).get("interfaces") or []]
        object.__setattr__(info, "interfaces", rows)
        return info

    async def access_points(self, interface: str) -> list[Any]:
        answer = await self._fake.send_command(f"/network/interface/{interface}/accesspoints", method="get")
        return [_point(row) for row in _data(answer).get("accesspoints") or []]


class _Os:
    def __init__(self, fake: Any) -> None:
        self._fake = fake

    async def info(self) -> Any:
        from aiohasupervisor.models import OSInfo

        board = _data(await self._fake.send_command("/os/info", method="get")).get("board")
        return OSInfo.from_dict({**_OS, "board": board})


class SupervisorClient:
    """Home Assistant's Supervisor client in front of a test's fake."""

    def __init__(self, fake: Any) -> None:
        self.fake = fake
        self.network = _Network(fake)
        self.os = _Os(fake)


def use_supervisor(hass: HomeAssistant, fake: Any, *, old_slot: bool = False) -> SupervisorClient:
    """A house with the Supervisor, as Home Assistant has it straight
    after a restart: its integration loaded and its client ready. With
    old_slot, the internal slot older Home Assistant filled at start is
    filled too."""
    client = SupervisorClient(fake)
    hass.config.components.add(OLD_SLOT)
    hass.data[CLIENT_KEY] = client
    if old_slot:
        hass.data[OLD_SLOT] = fake
    else:
        hass.data.pop(OLD_SLOT, None)
    return client


def no_supervisor(hass: HomeAssistant) -> None:
    """A house without the Supervisor, as a Container or Core install is."""
    if OLD_SLOT in hass.config.components:
        hass.config.components.remove(OLD_SLOT)
    hass.data.pop(CLIENT_KEY, None)
    hass.data.pop(OLD_SLOT, None)
