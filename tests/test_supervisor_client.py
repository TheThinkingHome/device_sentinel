# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_supervisor_client.py, Version: 0.30.23 (2026-12-06)

"""Device Sentinel reaches the Supervisor through Home Assistant's own
client (rules UP-12 and CODE-20).

Home Assistant once filled an internal slot with its Supervisor
connection at every start. It now fills that slot only when a settings
page that talks to the Supervisor is opened, so after a restart a
house on Home Assistant OS looked like a house with no Supervisor: no
Wi-Fi adapter, no channel chart, and a Wi-Fi watch that stopped
without a word. Asked through the client Home Assistant offers to
integrations, the house reads the same from its first minute.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.const import CONF_WIFI_NETWORKS
from custom_components.device_sentinel.wifi import scan_networks, wireless_interfaces

from tests.helpers import setup_coordinator
from tests.supervisor_helpers import no_supervisor, use_supervisor

IOT = "Harbor-IoT"
WIRELESS = {"interface": "wlo1", "type": "wireless", "enabled": True,
            "connected": True, "wifi": {"ssid": IOT, "signal": 80}}
ETHERNET = {"interface": "enp2s0", "type": "ethernet", "enabled": True,
            "connected": True, "wifi": None}
POINTS = [
    {"ssid": IOT, "frequency": 2427, "signal": 84, "mac": "5E:11:22:4C:33:44"},
    {"ssid": "Neighbour", "frequency": 2412, "signal": 52, "mac": "A0:B1:C2:D3:E4:F5"},
]


class House:
    """The Supervisor of a house on Home Assistant OS with one Wi-Fi adapter."""

    def __init__(self) -> None:
        self.fail = False
        self.scans = 0

    async def send_command(self, path: str, method: str = "get") -> dict:
        if self.fail:
            raise ConnectionError("supervisor is not answering")
        if path == "/network/info":
            return {"data": {"interfaces": [ETHERNET, WIRELESS]}}
        if path == "/os/info":
            return {"data": {"board": "generic-x86-64"}}
        if path.endswith("/accesspoints"):
            self.scans += 1
            return {"data": {"accesspoints": list(POINTS)}}
        raise AssertionError(f"unexpected path {path}")


async def _air(coord) -> None:
    coord._air_next = 0.0
    await coord.async_sweep_air(now=1_000_000.0)


async def test_a_house_straight_after_a_restart_reads_its_wifi(hass: HomeAssistant):
    """No settings page opened yet: the adapter, the hardware and the
    channel chart are all there."""
    house = House()
    use_supervisor(hass, house)
    coord = await setup_coordinator(hass)
    found = await coord.async_adapter_diagnostics()
    assert found == {
        "why": "ok",
        "adapters": [{"interface": "wlo1", "enabled": True, "connected": True, "used": True}],
        "board": "generic-x86-64",
    }
    await _air(coord)
    view = coord.air_view()
    assert view["scan"] == "ok"
    assert {row["ssid"] for row in view["wifi"]} == {IOT, "Neighbour"}


async def test_a_watched_network_is_heard_straight_after_a_restart(hass: HomeAssistant):
    """The Wi-Fi watch scans the adapter and hears the chosen network."""
    house = House()
    use_supervisor(hass, house)
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await coord.async_sweep_wifi()
    assert house.scans == 1
    assert coord.wifi_scan_diagnostics["interface"] == "wlo1"
    assert coord.wifi_missing_networks == []


async def test_the_settings_picker_finds_the_adapter_and_its_networks(hass: HomeAssistant):
    """The Wi-Fi network picker in Settings lists what the adapter hears."""
    use_supervisor(hass, House())
    adapters = await wireless_interfaces(hass)
    assert [row["interface"] for row in adapters] == ["wlo1"]
    points = await scan_networks(hass, "wlo1")
    assert [point["ssid"] for point in points] == [IOT, "Neighbour"]
    assert all(isinstance(point, dict) for point in points)


async def test_an_older_home_assistant_reads_the_same(hass: HomeAssistant):
    """Where the internal slot is filled too, nothing changes."""
    use_supervisor(hass, House(), old_slot=True)
    coord = await setup_coordinator(hass)
    found = await coord.async_adapter_diagnostics()
    assert found["why"] == "ok" and found["board"] == "generic-x86-64"
    await _air(coord)
    assert coord.air_view()["scan"] == "ok"


async def test_a_house_without_the_supervisor_says_so(hass: HomeAssistant):
    """A Container or Core install: nothing is asked and nothing breaks."""
    no_supervisor(hass)
    coord = await setup_coordinator(hass)
    found = await coord.async_adapter_diagnostics()
    assert found == {"why": "no_supervisor", "adapters": [], "board": None}
    await _air(coord)
    assert coord.air_view()["scan"] == "no_supervisor"
    assert await wireless_interfaces(hass) == []
    assert await scan_networks(hass, "wlo1") is None


async def test_a_supervisor_that_does_not_answer_is_not_an_outage(hass: HomeAssistant, freezer):
    """A Supervisor that fails is named in the download and is never
    reported as a missing network."""
    from datetime import timedelta

    house = House()
    use_supervisor(hass, house)
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await coord.async_sweep_wifi()
    house.fail = True
    found = await coord.async_adapter_diagnostics()
    assert found["why"] == "supervisor_error: ConnectionError"
    assert found["board"] is None
    for _ in range(5):
        freezer.tick(timedelta(seconds=65))
        await coord.async_sweep_wifi()
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_scan_diagnostics["gone_at"] is None
