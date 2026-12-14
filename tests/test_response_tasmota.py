# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_tasmota.py, Version: 0.31.9 (2026-12-14)

"""Tasmota's commands heard leaving Home Assistant (rule SIG-27): each
device announces where it takes its commands, and the message on that
topic is the network's start, as Zigbee2MQTT's set message is."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.response_networks import (
    mac_key,
    tasmota_command,
    tasmota_command_base,
    tasmota_entity_relay,
    tasmota_relay,
)

from .response_house import STUDY, answer, command, response_house, study_log

ANNOUNCED = {
    "mac": "AABBCCDDEE01", "t": "pump", "ft": "%prefix%/%topic%/", "hn": "pump-1234",
    "tp": ["cmnd", "stat", "tele"], "rl": [1, 1],
}


@pytest.mark.parametrize(
    ("full", "base"),
    [
        ("%prefix%/%topic%/", "cmnd/pump/"),
        ("%topic%/%prefix%/", "pump/cmnd/"),
        ("home/%hostname%/%prefix%", "home/pump-1234/cmnd/"),
        ("tas/%id%/%prefix%/", "tas/DDEE01/cmnd/"),
        ("%prefix%//%topic%", "cmnd/pump/"),
    ],
)
def test_the_command_topic_is_worked_out_as_tasmota_does(full, base):
    assert tasmota_command_base({**ANNOUNCED, "ft": full}) == base


@pytest.mark.parametrize(
    "config",
    [None, "junk", {}, {**ANNOUNCED, "t": ""}, {**ANNOUNCED, "tp": []}, {**ANNOUNCED, "ft": "%group%/%topic%/"},
     {**ANNOUNCED, "t": "#"}, {**ANNOUNCED, "t": "+"}, {**ANNOUNCED, "ft": 5}],
)
def test_an_announcement_that_cannot_be_read_gives_no_topic(config):
    assert tasmota_command_base(config) is None


def test_commands_and_relays_are_read():
    assert tasmota_command("cmnd/pump/POWER2", "cmnd/pump/") == "POWER2"
    assert tasmota_command("cmnd/pump/a/b", "cmnd/pump/") is None
    assert tasmota_command("cmnd/other/POWER", "cmnd/pump/") is None
    assert tasmota_command("cmnd/pump/", "cmnd/pump/") is None
    assert [tasmota_relay(c) for c in ("POWER", "Power1", "POWER2", "POWER0", "Dimmer", "POWER123")] == [0, 0, 1, None, None, None]
    assert tasmota_entity_relay("aabbccddee01_switch_relay_1") == 1
    assert tasmota_entity_relay("aabbccddee01_light_light_0") is None
    assert mac_key("aa:bb:cc:dd:ee:01") == mac_key("AABBCCDDEE01") == "aabbccddee01"
    assert mac_key("aa:bb") is None and mac_key(None) is None


def _announce(house, payload) -> None:
    house.coord._resp_on_tasmota_config(SimpleNamespace(
        topic="tasmota/discovery/AABBCCDDEE01/config", payload=json.dumps(payload) if payload is not None else "",
    ))


def _heard(house, topic: str) -> None:
    house.coord._resp_on_tasmota_command("cmnd/pump/", SimpleNamespace(topic=topic, payload="ON"))


async def test_the_command_message_is_the_networks_start(hass: HomeAssistant, freezer):
    house = await response_house(hass, STUDY)
    _announce(house, ANNOUNCED)
    await command(hass, "switch", "turn_on", {"entity_id": house.pump_one})
    await command(hass, "switch", "turn_on", {"entity_id": house.pump_two})
    freezer.tick(0.05)
    # The second relay's command first: it goes to its own entity.
    _heard(house, "cmnd/pump/POWER2")
    freezer.tick(0.05)
    _heard(house, "cmnd/pump/POWER1")
    freezer.tick(0.1)
    answer(hass, house, house.pump_one, "on", call_index=0)
    answer(hass, house, house.pump_two, "on", call_index=1)
    await hass.async_block_till_done()
    one, two = sorted(study_log(house), key=lambda e: e["entity_id"])
    assert one["entity_id"] == house.pump_one
    assert one["set_message"] > two["set_message"]
    assert one["sent"] < one["set_message"] < one["reported"]
    assert two["sent"] < two["set_message"] < two["reported"]


async def test_a_message_too_late_or_for_another_device_is_not_its(hass: HomeAssistant, freezer):
    house = await response_house(hass, STUDY)
    _announce(house, ANNOUNCED)
    await command(hass, "switch", "turn_on", {"entity_id": house.pump_one})
    freezer.tick(3.0)
    _heard(house, "cmnd/pump/POWER1")
    house.coord._resp_on_tasmota_command("cmnd/other/", SimpleNamespace(topic="cmnd/other/POWER1"))
    answer(hass, house, house.pump_one, "on")
    await hass.async_block_till_done()
    (entry,) = study_log(house)
    assert entry["set_message"] is None


async def test_an_empty_announcement_takes_the_device_away(hass: HomeAssistant):
    house = await response_house(hass, STUDY)
    _announce(house, ANNOUNCED)
    assert house.coord._resp_state()["tasmota_found"] == {"aabbccddee01": "cmnd/pump/"}
    _announce(house, None)
    assert house.coord._resp_state()["tasmota_found"] == {}
    # Junk never breaks the listener.
    house.coord._resp_on_tasmota_config(SimpleNamespace(topic="tasmota/discovery/AABBCCDDEE01/config", payload="{"))
    house.coord._resp_on_tasmota_config(SimpleNamespace(topic=None, payload=None))
    house.coord._resp_on_tasmota_command("cmnd/pump/", SimpleNamespace(topic=None))


@pytest.fixture
def tasmota_not_proven(monkeypatch):
    """Tasmota as it was before a house proved it: heard for the study only."""
    from custom_components.device_sentinel import response_times

    monkeypatch.setattr(response_times, "RESPONSE_PROVEN", frozenset({"mqtt"}))


@pytest.mark.usefixtures("tasmota_not_proven")
async def test_topics_are_heard_only_while_the_study_wants_them(hass: HomeAssistant):
    subscribed: list[str] = []
    dropped: list[str] = []

    async def _subscribe(_hass, topic, _handler, *args, **kwargs):
        subscribed.append(topic)
        return lambda: dropped.append(topic)

    with patch("homeassistant.components.mqtt.async_subscribe", _subscribe):
        house = await response_house(hass, STUDY)
        _announce(house, ANNOUNCED)
        house.coord.response_tick()
        await hass.async_block_till_done()
        house.coord.response_tick()
        await hass.async_block_till_done()
        assert "tasmota/discovery/+/config" in subscribed
        assert "cmnd/pump/+" in subscribed
        hass.config_entries.async_update_entry(house.entry, options={})
        await hass.async_block_till_done()
        await house.coord.async_options_updated()
        await hass.async_block_till_done()
        assert "tasmota/discovery/+/config" in dropped and "cmnd/pump/+" in dropped
        assert house.coord._resp_state()["tasmota_subs"] == {}


@pytest.mark.usefixtures("tasmota_not_proven")
async def test_a_house_without_the_study_subscribes_to_no_tasmota_topic(hass: HomeAssistant):
    subscribed: list[str] = []

    async def _subscribe(_hass, topic, _handler, *args, **kwargs):
        subscribed.append(topic)
        return lambda: None

    with patch("homeassistant.components.mqtt.async_subscribe", _subscribe):
        house = await response_house(hass)
        house.coord.response_tick()
        await hass.async_block_till_done()
    assert not [t for t in subscribed if "tasmota" in t or t.startswith("cmnd/")]
