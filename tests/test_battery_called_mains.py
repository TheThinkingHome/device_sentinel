# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_called_mains.py, Version: 0.33.13 (2026-12-31)

"""A battery device that Zigbee2MQTT takes for mains-powered, and so calls
offline while it sleeps, has a recommendation (rule REC-17)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import DATA_SHORT_DROPS, STACK_Z2M
from custom_components.device_sentinel.device_recommendations import CALLED_MAINS_DROPS
from custom_components.device_sentinel.stack_z2m import Z2MBridgeReader

from .helpers import register_device, setup_coordinator

IEEE = "0x282c02bfff000001"


async def _tilt(hass: HomeAssistant, said="Mains (single phase)", kind="EndDevice", drops=CALLED_MAINS_DROPS, battery=True, days_ago=0.0, scope=STACK_Z2M):
    device, _ = register_device(hass, "tilt", name="Tilt Shed")
    coord = await setup_coordinator(hass)
    reader = Z2MBridgeReader(hass)
    reader._on_devices(SimpleNamespace(payload=json.dumps([
        {"friendly_name": "Tilt Shed", "ieee_address": IEEE, "type": kind, "power_source": said, "network_address": 5}])))
    coord._stack_keys = {**coord._stack_keys, device.id: (scope, IEEE)}
    coord._bridge_readers = {**coord._bridge_readers, scope: reader}
    coord._reader_for_device = lambda device_id, domain=None: reader if device_id == device.id else None
    coord._stack_mains_cache = None
    if battery:
        coord.power_of = lambda device_id: {"kind": "battery", "type": "AAA", "quantity": 2, "words": "2x AAA"} if device_id == device.id else None
    now = dt_util.utcnow().timestamp() - days_ago * 86400
    coord.data[DATA_SHORT_DROPS] = [
        {"device_id": device.id, "went": now - 3600 * n - 600, "length": 240.0, "window": 1800.0} for n in range(drops)]
    return coord, device


def _card(coord):
    return next((card for card in coord.device_recommendations() if card["kind"] == "called_mains"), None)


async def test_a_battery_device_that_keeps_dropping_out_is_listed(hass: HomeAssistant):
    coord, device = await _tilt(hass, drops=12)
    card = _card(coord)
    [row] = card["devices"]
    assert (row["device_id"], row["name"], row["acknowledged"]) == (device.id, "Tilt Shed", False)
    assert row["detail"] == '12 short drop-outs in 7 days. Zigbee2MQTT says its power is "Mains (single phase)".'
    assert "Reconfigure" in card["body"] and "1500 minutes" in card["body"]


@pytest.mark.parametrize("case", [
    {"said": "Battery"}, {"said": "Unknown"}, {"said": None}, {"said": ""}, {"said": 5},
    # A router is asked for an answer whatever powers it, and one that
    # never drops out does no harm.
    {"kind": "Router"}, {"drops": CALLED_MAINS_DROPS - 1}, {"drops": 0}, {"battery": False}, {"days_ago": 8},
])
async def test_what_is_not_listed(hass: HomeAssistant, case):
    coord, _device = await _tilt(hass, **case)
    assert _card(coord) is None


async def test_a_second_zigbee2mqtt_counts_too(hass: HomeAssistant):
    coord, _device = await _tilt(hass, scope=f"{STACK_Z2M}:upstairs")
    assert _card(coord) is not None


async def test_the_tick_and_the_brief(hass: HomeAssistant):
    coord, device = await _tilt(hass)
    assert _card(coord)["brief"] == (
        "Zigbee2MQTT treats a battery device as mains-powered and calls it offline while it sleeps. "
        "The Recommendations tab says how to fix it.")
    coord.set_recommendation_ack(True, kind="called_mains", device_id=device.id)
    card = _card(coord)
    assert card["devices"][0]["acknowledged"] and card["active"] == 0 and card["brief"] is None


async def test_a_reader_that_fails_leaves_the_other_cards(hass: HomeAssistant):
    coord, _device = await _tilt(hass)

    def broken(_device_id, domain=None):
        raise RuntimeError("moved")

    coord._reader_for_device = broken
    card = _card(coord)
    assert card["failed"] and card["devices"] == []
