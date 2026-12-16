# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_proven_networks.py, Version: 0.31.12 (2026-12-16)

"""Tasmota and Motion Blinds are timed like Zigbee2MQTT (rule SIG-27).

Proven on the reference house: their commands are counted and each one
sends its event, with Measure Response Times on and no study ticked. A
network not yet proven stays followed for the study only.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import CONF_MEASURE_RESPONSE

from .response_house import _device, answer, command, response_house, zha_not_proven  # noqa: F401

ANNOUNCED = {"ip": "192.168.1.50", "dn": "Pump", "hn": "pump-1234", "mac": "AABBCCDDEE01", "t": "pump",
             "ft": "%prefix%/%topic%/", "tp": ["cmnd", "stat", "tele"], "rl": [1, 1]}


def _announce(house) -> None:
    house.coord._resp_on_tasmota_config(SimpleNamespace(
        topic="tasmota/discovery/AABBCCDDEE01/config", payload=json.dumps(ANNOUNCED),
    ))


async def test_a_tasmota_command_is_counted_without_the_study(hass: HomeAssistant, freezer):
    house = await response_house(hass)
    _announce(house)
    await command(hass, "switch", "turn_on", {"entity_id": house.pump_one})
    freezer.tick(0.01)
    house.coord._resp_on_tasmota_command("cmnd/pump/", SimpleNamespace(topic="cmnd/pump/POWER1", payload="ON"))
    freezer.tick(0.12)
    answer(hass, house, house.pump_one, "on")
    await hass.async_block_till_done()
    (event,) = house.events
    assert (event["integration"], event["outcome"]) == ("tasmota", "confirmed")
    assert event["set_message"] is not None


async def test_a_motion_blinds_command_is_counted_by_its_first_movement(hass: HomeAssistant, freezer):
    house = await response_house(hass)
    await command(hass, "cover", "open_cover", {"entity_id": house.shade_cover})
    freezer.tick(2.2)
    answer(hass, house, house.shade_cover, "opening", current_position=0)
    await hass.async_block_till_done()
    (event,) = house.events
    assert (event["integration"], event["service"], event["outcome"]) == ("motion_blinds", "cover.open_cover", "confirmed")


async def test_tasmota_topics_are_heard_while_response_times_are_measured(hass: HomeAssistant):
    subscribed: list[str] = []
    dropped: list[str] = []

    async def _subscribe(_hass, topic, _handler, *args, **kwargs):
        subscribed.append(topic)
        return lambda: dropped.append(topic)

    with patch("homeassistant.components.mqtt.async_subscribe", _subscribe):
        house = await response_house(hass)
        _announce(house)
        for _ in range(2):
            house.coord.response_tick()
            await hass.async_block_till_done()
        assert "tasmota/discovery/+/config" in subscribed and "cmnd/pump/+" in subscribed
        hass.config_entries.async_update_entry(house.entry, options={CONF_MEASURE_RESPONSE: False})
        await hass.async_block_till_done()
        await house.coord.async_options_updated()
        await hass.async_block_till_done()
        assert "tasmota/discovery/+/config" in dropped and "cmnd/pump/+" in dropped


async def test_with_measuring_off_nothing_is_counted(hass: HomeAssistant, freezer):
    house = await response_house(hass, {CONF_MEASURE_RESPONSE: False})
    await command(hass, "cover", "open_cover", {"entity_id": house.shade_cover})
    freezer.tick(2.2)
    answer(hass, house, house.shade_cover, "opening", current_position=0)
    await hass.async_block_till_done()
    assert house.events == []


@pytest.mark.parametrize(
    ("network", "domain", "service", "entity", "state"),
    [
        ("zha", "light", "turn_on", "porch_light", "on"),
        ("zwave_js", "lock", "unlock", "door_lock", "unlocking"),
        ("matter", "switch", "turn_on", "office_plug", "on"),
    ],
)
async def test_zha_z_wave_and_matter_commands_are_counted(hass: HomeAssistant, freezer, network, domain, service, entity, state):
    """Each is proven, timed and counted (rule SIG-27)."""
    house = await response_house(hass)
    entity_id = getattr(house, entity)
    await command(hass, domain, service, {"entity_id": entity_id})
    freezer.tick(0.3)
    answer(hass, house, entity_id, state)
    await hass.async_block_till_done()
    (event,) = house.events
    assert (event["integration"], event["outcome"]) == (network, "confirmed")


@pytest.mark.usefixtures("zha_not_proven")
async def test_a_network_not_proven_still_sends_nothing(hass: HomeAssistant, freezer):
    house = await response_house(hass)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    freezer.tick(0.3)
    answer(hass, house, house.porch_light, "on")
    await hass.async_block_till_done()
    assert house.events == []


async def test_a_lutron_caseta_command_is_counted(hass: HomeAssistant, freezer):
    """Lutron Caséta writes each state from its hub's report (rule SIG-27)."""
    house = await response_house(hass)
    lutron = MockConfigEntry(domain="lutron_caseta", data={})
    lutron.add_to_hass(hass)
    device, (dimmer,) = _device(
        hass, lutron, ("lutron_caseta", "12345678"), "Kitchen Dimmer",
        [("light", "lutron_caseta", "12345678", "kitchen_dimmer", {})],
    )
    house.coord._watched[device.id] = "lutron_caseta"
    house.coord._rebuild_registry_view()
    hass.states.async_set(dimmer, "off")
    await hass.async_block_till_done()
    await command(hass, "light", "turn_on", {"entity_id": dimmer, "brightness": 128})
    freezer.tick(0.12)
    answer(hass, house, dimmer, "on", brightness=128)
    await hass.async_block_till_done()
    (event,) = house.events
    assert (event["integration"], event["outcome"]) == ("lutron_caseta", "confirmed")


async def test_a_shelly_command_is_counted(hass: HomeAssistant, freezer):
    """Shelly writes each state from the device's own status (rule SIG-27),
    as Chris Jenkins's switches answered 20 commands of 20."""
    house = await response_house(hass)
    shelly = MockConfigEntry(domain="shelly", data={})
    shelly.add_to_hass(hass)
    device, (relay,) = _device(
        hass, shelly, ("shelly", "ecda3b000005"), "Middle Room Switch",
        [("switch", "shelly", "ecda3b000005-switch:0", "middle_room_switch", {})],
    )
    house.coord._watched[device.id] = "shelly"
    house.coord._rebuild_registry_view()
    hass.services.async_register("switch", "turn_on", lambda call: house.calls.append(call))
    hass.states.async_set(relay, "off")
    await hass.async_block_till_done()
    await command(hass, "switch", "turn_on", {"entity_id": relay})
    freezer.tick(0.07)
    answer(hass, house, relay, "on")
    await hass.async_block_till_done()
    (event,) = house.events
    assert (event["integration"], event["outcome"]) == ("shelly", "confirmed")
