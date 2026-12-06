# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_one_bad_device.py, Version: 0.30.22 (2026-12-06)

"""One device that cannot be read costs only its own part (rules CODE-20,
REC-14).

Each recommendation card is built on its own, so a kind that fails
arrives marked failed and the others arrive whole; each device's
section of the diagnostics is read on its own, so the download still
completes. A device Home Assistant holds in a shape nobody expected is
the case this guards: one such device once stopped the whole
Recommendations tab and the whole download.
"""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant

from custom_components.device_sentinel import diagnostics
from custom_components.device_sentinel.device_recommendations import (
    KIND_BATTERY_CONFIRM,
    KIND_FIRMWARE,
    KIND_OTHER_POWER,
    KIND_POWER,
    KIND_SHARED_ADDRESS,
    KIND_SLOW,
    KIND_TYPE,
)

from .helpers import register_device, setup_entry


async def _call(client, **message):
    await client.send_json_auto_id(message)
    return await client.receive_json()


def _broken(*_args, **_kwargs):
    raise RuntimeError("a shape nobody expected")


async def _house(hass: HomeAssistant):
    """Three devices with no power, area or type set, so the Power Not
    Set and Type Not Set cards both have rows."""
    for uid in ("one", "two", "three"):
        register_device(hass, uid, name=f"Sensor {uid}")
    return await setup_entry(hass)


@pytest.mark.parametrize(
    ("method", "kind"),
    [
        ("battery_confirm_rows", KIND_BATTERY_CONFIRM),
        ("power_other_unasked", KIND_OTHER_POWER),
        ("shared_addresses", KIND_SHARED_ADDRESS),
        ("_slow_reporter", KIND_SLOW),
        ("restart_recommendations", "restart"),
        ("firmware_rows", KIND_FIRMWARE),
        ("type_words", KIND_TYPE),
    ],
)
async def test_a_card_that_cannot_be_built_costs_only_itself(
    hass: HomeAssistant, hass_ws_client, monkeypatch, method, kind
):
    entry = await _house(hass)
    monkeypatch.setattr(entry.runtime_data, method, _broken)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/recommendations")
    assert reply["success"], reply
    cards = {card["kind"]: card for card in reply["result"]["devices"]}
    assert cards[kind]["failed"] is True
    assert cards[kind]["devices"] == []
    assert cards[kind]["active"] == 0
    # The Power Not Set card is built on its own and arrives whole.
    assert not cards[KIND_POWER].get("failed")
    assert len(cards[KIND_POWER]["devices"]) == 3


async def test_a_power_card_that_cannot_be_built_leaves_the_type_card(
    hass: HomeAssistant, hass_ws_client, monkeypatch
):
    entry = await _house(hass)
    monkeypatch.setattr(entry.runtime_data, "power_of", _broken)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/recommendations")
    assert reply["success"], reply
    cards = {card["kind"]: card for card in reply["result"]["devices"]}
    assert cards[KIND_POWER]["failed"] is True
    assert len(cards[KIND_TYPE]["devices"]) == 3


@pytest.mark.parametrize(
    "method", ["recommendation_lines", "network_recommendations", "device_recommendations", "async_check_unused_adapter"]
)
async def test_each_part_of_the_tab_is_read_on_its_own(
    hass: HomeAssistant, hass_ws_client, monkeypatch, method
):
    entry = await _house(hass)

    async def _broken_async(*_args, **_kwargs):
        raise RuntimeError("a shape nobody expected")

    monkeypatch.setattr(
        entry.runtime_data, method, _broken_async if method.startswith("async_") else _broken
    )
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/recommendations")
    assert reply["success"], reply


async def test_one_unreadable_device_leaves_the_download_whole(
    hass: HomeAssistant, monkeypatch, caplog
):
    entry = await _house(hass)
    coord = entry.runtime_data
    bad = sorted(coord.data["devices"])[0]
    real = coord.power_diagnostics

    def _one_broken(device_id):
        if device_id == bad:
            raise RuntimeError("a shape nobody expected")
        return real(device_id)

    monkeypatch.setattr(coord, "power_diagnostics", _one_broken)
    report = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
    devices = report["devices"]
    # The kind of error only: its words could name the device.
    assert devices[bad] == {"unreadable": "RuntimeError"}
    others = [device_id for device_id in devices if device_id != bad]
    assert others and all("window_basis" in devices[device_id] for device_id in others)
    assert "could not read" in caplog.text
