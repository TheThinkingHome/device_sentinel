# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_health_page.py, Version: 0.33.14 (2026-12-31)

"""Network Health and Most Messages Lost on a network's page (rule STACK-28)."""

from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.const import STACK_Z2M, STACK_ZHA

from .test_network_health_study import FAILED, NCP, PING, ROUTE, _house, _log

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
HELD = ROUTE.replace("MANY_TO_ONE_ROUTE_FAILURE", "INDIRECT_TRANSACTION_EXPIRY")


async def test_each_day_has_its_figures_and_a_day_not_heard_says_so(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    freezer.move_to("2026-12-20T20:00:00+00:00")
    _log(hass, NCP, "info")
    _log(hass, ROUTE, "info")
    _log(hass, HELD, "info")
    freezer.move_to("2026-12-22T20:00:00+00:00")
    for _again in range(3):
        _log(hass, ROUTE, "info")
        freezer.tick(timedelta(seconds=10))
    _log(hass, ROUTE.replace("MANY_TO_ONE", "SOURCE"), "info")
    _log(hass, FAILED)
    _log(hass, PING.replace("attempt N", "attempt 2"), "warning")
    await hass.async_block_till_done()
    health = house.coord.network_health(STACK_Z2M)
    assert [(day["heard"], day["answered"], day["unanswered"], day["lost_from"], day["lost_to"], day["not_collected"]) for day in health["days"]] == [
        (True, 683, 10, 1, 0, 1), (False, 0, 0, 0, 0, 0), (True, 0, 0, 3, 1, 0)]
    assert (health["radio"], health["routes"], health["log_level"]) == (True, True, None)
    [row] = health["hardest"]
    assert row == {"device_id": house.hall.id, "name": "Hall Light", "lost_from": 4, "lost_to": 1, "not_collected": 1, "commands_failed": 1, "no_ping": 1}
    json.dumps(health, allow_nan=False)


async def test_most_messages_lost_is_the_last_seven_days_and_names_only_devices(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    freezer.move_to("2026-12-20T20:00:00+00:00")
    _log(hass, ROUTE, "info")
    freezer.tick(timedelta(days=7))
    _log(hass, ROUTE.replace("52853", "7"), "info")
    await hass.async_block_till_done()
    assert house.coord.network_health(STACK_Z2M)["hardest"] == []


async def test_before_anything_is_counted_the_card_is_there_with_no_days(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    health = house.coord.network_health(STACK_Z2M)
    assert (health["since"], health["days"], health["hardest"], health["radio"]) == (None, [], [], False)


async def test_a_quiet_log_level_is_said(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    reader = house.coord._bridge_readers[STACK_Z2M]

    def said(level, kind):
        reader._on_info(SimpleNamespace(payload=json.dumps({"log_level": level, "coordinator": {"type": kind}}), retain=True))
        health = house.coord.network_health(STACK_Z2M)
        return health["log_level"], health["log_words"]

    level, words = said("warning", "EmberZNet")
    assert level == "warning" and words.startswith("It leaves out the messages that got no answer")
    # Another coordinator writes nothing much below a warning.
    assert said("warning", "ZStack3x0") == (None, None)
    assert said("error", "ZStack3x0")[0] == "error"
    assert said("info", "EmberZNet") == (None, None)


async def test_only_zigbee2mqtt_and_only_with_the_box_ticked(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    assert house.coord.network_health(STACK_ZHA) is None
    page = house.coord.dashboard_network(STACK_Z2M)
    assert page["health"] is not None and page["routes"]["ask"] is True


async def test_switched_off_the_page_has_neither(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer, {"measure_network_health": False})
    page = house.coord.dashboard_network(STACK_Z2M)
    assert page["health"] is None and page["routes"] is None


async def test_a_part_that_cannot_be_read_never_breaks_a_page(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    with (
        patch.object(house.coord, "device_route", side_effect=ValueError("odd")),
        patch.object(house.coord, "network_health", side_effect=ValueError("odd")),
        patch.object(house.coord, "network_routes", side_effect=ValueError("odd")),
    ):
        assert house.coord._device_route_safe(house.hall.id) is None
        assert house.coord._network_part_safe("network_health", STACK_Z2M) is None
        assert house.coord._network_part_safe("network_routes", STACK_Z2M) is None
