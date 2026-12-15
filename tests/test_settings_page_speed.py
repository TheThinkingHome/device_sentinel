# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_settings_page_speed.py, Version: 0.31.10 (2026-12-15)

"""The Settings page opens and saves without a live Wi-Fi scan
(rule DASH-22).

A live scan waits about five seconds for the Supervisor. The page
offers the networks Device Sentinel's own last scan heard; Configure's
own Wi-Fi screen still scans live, as it did.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from tests.supervisor_helpers import use_supervisor

from .helpers import setup_entry

HEARD = "Harbor-IoT"
ADAPTER = {"interface": "wlan0", "type": "wireless", "enabled": True,
           "connected": True, "wifi": {"ssid": HEARD, "signal": 80}}


class FakeSupervisor:
    def __init__(self) -> None:
        self.scanned = 0

    async def send_command(self, path: str, method: str = "get") -> dict:
        if path == "/network/info":
            return {"data": {"interfaces": [ADAPTER]}}
        if path == "/os/info":
            return {"data": {"board": "generic-x86-64"}}
        if path.endswith("/accesspoints"):
            self.scanned += 1
            return {"data": {"accesspoints": [
                {"mac": "02:A1:B2:11:C3:D4", "ssid": "Live-Only", "signal": 60, "frequency": 2437},
            ]}}
        raise AssertionError(f"unexpected path {path}")


async def _call(client, **message):
    await client.send_json_auto_id(message)
    return await client.receive_json()


def _networks(page: dict[str, Any]) -> dict[str, Any]:
    (wifi,) = [h for h in page["headings"] if h["id"] == "wifi"]
    return wifi["groups"][0]["fields"][0]


async def _house(hass: HomeAssistant, options: dict | None = None):
    fake = FakeSupervisor()
    use_supervisor(hass, fake)
    entry = await setup_entry(hass, options)
    entry.runtime_data._air = [
        {"ssid": HEARD, "mhz": 2422, "channel": 3, "band": "2.4", "signal": 77, "bssid": None},
        {"ssid": "", "mhz": 2462, "channel": 11, "band": "2.4", "signal": 20, "bssid": None},
    ]
    fake.scanned = 0
    return entry, fake


async def test_the_page_opens_without_a_live_scan(hass: HomeAssistant, hass_ws_client):
    _entry, fake = await _house(hass, {"wifi_networks": ["Down-Now"]})
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/settings")
    assert reply["success"], reply
    assert fake.scanned == 0
    field = _networks(reply["result"])
    # The last scan's names and the networks chosen, never a nameless one.
    assert [o["value"] for o in field["selector"]["options"]] == ["Down-Now", HEARD]
    assert field["value"] == ["Down-Now"]


async def test_a_save_makes_no_live_scan(hass: HomeAssistant, hass_ws_client):
    entry, fake = await _house(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/settings_save", values={"wifi.wifi_networks": [HEARD]})
    assert reply["success"], reply
    assert reply["result"] == {"saved": ["wifi"], "refused": {}}
    assert entry.options["wifi_networks"] == [HEARD]
    assert fake.scanned == 0


async def test_before_any_scan_the_page_offers_the_chosen_networks(hass: HomeAssistant, hass_ws_client):
    entry, fake = await _house(hass, {"wifi_networks": ["Home"]})
    entry.runtime_data._air = []
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/settings")
    assert [o["value"] for o in _networks(reply["result"])["selector"]["options"]] == ["Home"]
    assert fake.scanned == 0


async def test_configures_own_wifi_screen_still_scans_live(hass: HomeAssistant):
    entry, fake = await _house(hass)
    flows = hass.config_entries.options
    result = await flows.async_init(entry.entry_id)
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "wifi"})
    assert fake.scanned == 1
    offered = result["data_schema"].schema
    (picker,) = [v for k, v in offered.items() if str(k) == "wifi_networks"]
    assert picker.config["options"] == ["Live-Only"]
    flows.async_abort(result["flow_id"])
