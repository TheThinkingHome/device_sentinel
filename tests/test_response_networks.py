# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_networks.py, Version: 0.31.12 (2026-12-16)

"""Following commands on every listed network (rule SIG-27): each
network's limit, what each adds to the study, and a network switched on
once a house proves it."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.device_sentinel import response_times
from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DEV_RESPONSE,
    RESPONSE_NETWORKS,
    RESPONSE_PROVEN,
)

from .response_house import STUDY, answer, command, response_house, study_log, zha_not_proven  # noqa: F401


def test_the_list_holds_every_network_a_house_can_prove():
    assert set(RESPONSE_NETWORKS) == {
        "mqtt", "zha", "zwave_js", "matter", "esphome", "lutron_caseta", "motion_blinds", "tasmota", "shelly",
    }
    assert RESPONSE_PROVEN == {"mqtt", "tasmota", "motion_blinds", "zha", "zwave_js", "matter", "esphome", "lutron_caseta", "shelly"}
    assert RESPONSE_NETWORKS["zha"] == 120.0
    assert all(RESPONSE_NETWORKS[name] == 60.0 for name in RESPONSE_NETWORKS if name != "zha")


async def test_zha_waits_two_minutes(hass: HomeAssistant, freezer):
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    freezer.tick(61)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert study_log(house) == []
    freezer.tick(60)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    (entry,) = study_log(house)
    assert entry["outcome"] == "no_response"
    assert entry["gave_up"] is not None and entry["reported"] is None


async def test_a_device_on_batteries_waits_five_minutes(hass: HomeAssistant, monkeypatch):
    house = await response_house(hass, STUDY)
    monkeypatch.setattr(
        house.coord, "power_of", lambda device_id, covers=False: {"kind": "battery"} if device_id == house.office.id else None,
    )
    await command(hass, "switch", "turn_on", {"entity_id": house.office_plug})
    assert house.coord._resp_state()["pending"][house.office_plug]["limit"] == 300.0
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    assert house.coord._resp_state()["pending"][house.porch_light]["limit"] == 120.0


async def test_a_power_that_cannot_be_read_keeps_the_networks_limit(hass: HomeAssistant, monkeypatch):
    house = await response_house(hass, STUDY)

    def _broken(*_args, **_kwargs):
        raise RuntimeError("power not readable")

    monkeypatch.setattr(house.coord, "power_of", _broken)
    await command(hass, "switch", "turn_on", {"entity_id": house.office_plug})
    assert house.coord._resp_state()["pending"][house.office_plug]["limit"] == 60.0


async def test_matter_adds_its_network(hass: HomeAssistant, freezer, monkeypatch):
    house = await response_house(hass, STUDY)
    monkeypatch.setattr(
        house.coord, "_mesh_parts", lambda: ({"5": {"id": 5, "node_id": 5, "network_type": "thread"}}, []),
    )
    await command(hass, "switch", "turn_on", {"entity_id": house.office_plug})
    freezer.tick(0.25)
    answer(hass, house, house.office_plug, "on")
    await hass.async_block_till_done()
    (entry,) = study_log(house)
    assert entry["extra"] == {"network": "thread", "bridged": False}
    assert entry["ms"] == 250.0


async def test_a_matter_map_that_cannot_be_read_still_times(hass: HomeAssistant, monkeypatch):
    house = await response_house(hass, STUDY)

    def _broken():
        raise RuntimeError("no map")

    monkeypatch.setattr(house.coord, "_mesh_parts", _broken)
    await command(hass, "switch", "turn_on", {"entity_id": house.office_plug})
    answer(hass, house, house.office_plug, "on")
    await hass.async_block_till_done()
    (entry,) = study_log(house)
    assert entry["extra"] == {"network": None, "bridged": False}


async def test_a_network_proven_later_is_timed_and_counted(hass: HomeAssistant, freezer, monkeypatch):
    """Adding a network to the proven set is all it takes."""
    monkeypatch.setattr(response_times, "RESPONSE_PROVEN", frozenset({"mqtt", "zha"}))
    house = await response_house(hass)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    freezer.tick(0.3)
    answer(hass, house, house.porch_light, "on")
    await hass.async_block_till_done()
    (event,) = house.events
    assert (event["integration"], event["outcome"], event["set_message"]) == ("zha", "confirmed", None)
    today = house.coord.data[DATA_DEVICES][house.porch.id][DEV_RESPONSE]["today"]
    assert (today["n"], today["ok"]) == (1, 1)


@pytest.mark.usefixtures("zha_not_proven")
async def test_a_command_to_several_networks_follows_each(hass: HomeAssistant):
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": [house.porch_light, house.hall_light, house.lamp_light]})
    pending = house.coord._resp_state()["pending"]
    assert set(pending) == {house.porch_light, house.hall_light}
    assert (pending[house.hall_light]["counted"], pending[house.porch_light]["counted"]) == (True, False)


async def test_a_measurement_that_throws_never_breaks_the_command(hass: HomeAssistant, monkeypatch, caplog):
    house = await response_house(hass, STUDY)

    def _broken(_entity_id):
        raise RuntimeError("broken registry")

    monkeypatch.setattr(house.coord, "_resp_check", _broken)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    assert len(house.calls) == 1
    assert "could not be followed" in caplog.text
