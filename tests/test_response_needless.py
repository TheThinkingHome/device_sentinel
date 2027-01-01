# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_needless.py, Version: 0.33.15 (2027-01-01)

"""A command that got no answer and asked for what the device was already
doing (rule SIG-30), and a device's messages by the hour (rule STACK-26)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import RESPONSE_LIMIT_SECONDS, STACK_Z2M
from custom_components.device_sentinel.study_network import _clean_network

from .response_house import answer, command
from .test_network_health_study import FAILED, _health, _house, _log, _z2m

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
HALL = "0x00bb"


async def _off(hass, house) -> None:
    await command(hass, "light", "turn_off", {"entity_id": house.hall_light})


async def _fails(hass) -> None:
    _log(hass, FAILED)
    await hass.async_block_till_done()


async def _timed(hass, house, freezer) -> None:
    """One command it answers, so its chart has a day."""
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(0.4)
    answer(hass, house, house.hall_light, "on")
    await hass.async_block_till_done()
    hass.states.async_set(house.hall_light, "off")
    freezer.tick(60)


async def test_it_is_counted_apart_and_never_as_missed(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    await _timed(hass, house, freezer)
    assert house.coord.response_page(house.hall.id)["needless"] == []
    await _off(hass, house)
    freezer.tick(10)
    await _fails(hass)
    page = house.coord.response_page(house.hall.id)
    assert page["needless"] == [1] and page["missed"] == [0] and page["commands"] == [1]
    assert house.coord.network_response(STACK_Z2M, [house.hall.id])["needless"] == [1]


async def test_one_failure_is_for_one_command(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    await _timed(hass, house, freezer)
    await _off(hass, house)
    await _off(hass, house)
    for _ in range(3):
        await _fails(hass)
    assert house.coord.response_page(house.hall.id)["needless"] == [2]


async def test_a_command_that_is_timed_is_missed_and_not_both(hass: HomeAssistant, mqtt_mock, freezer):
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    house = await _house(hass, freezer)
    await _timed(hass, house, freezer)
    await _off(hass, house)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    await _fails(hass)
    freezer.tick(RESPONSE_LIMIT_SECONDS + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await _fails(hass)
    page = house.coord.response_page(house.hall.id)
    assert page["needless"] == [] and page["missed"] == [1]


async def test_a_failure_long_after_it_is_not_its_own(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    await _timed(hass, house, freezer)
    await _off(hass, house)
    freezer.tick(31)
    await _fails(hass)
    _log(hass, FAILED.replace("'set'", "'get'"))
    await hass.async_block_till_done()
    assert house.coord.response_page(house.hall.id)["needless"] == []


async def test_it_is_kept_as_long_as_the_chart(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    await _off(hass, house)
    await _fails(hass)
    freezer.tick(timedelta(days=house.coord.retention_days - 1))
    house.coord.netstudy_fold()
    assert sum(house.coord.needless_days([house.hall.id]).values()) == 1
    freezer.tick(timedelta(days=2))
    house.coord.netstudy_fold()
    assert house.coord.needless_days([house.hall.id]) == {}


async def test_each_devices_messages_are_kept_by_the_hour(hass: HomeAssistant, mqtt_mock, freezer):
    freezer.move_to("2026-12-20T20:10:00+00:00")
    house = await _house(hass, freezer)
    at = dt_util.utcnow().timestamp()
    for minutes, messages in ((0, 5), (10, 12), (60, 20), (70, 3)):
        # The last is after Zigbee2MQTT started again.
        uptime = 3600 + minutes * 60 if messages != 3 else 60
        freezer.move_to(dt_util.utc_from_timestamp(at + minutes * 60))
        _health(hass, at + minutes * 60, uptime, {HALL: (messages, 0, 0)})
        await hass.async_block_till_done()
    (row,) = _z2m(house.coord)["messages_by_hour"]
    hours = row["days"]["2026-12-20"]
    assert row["name"] == "Hall Light" and hours[20] == 7 and hours[21] == 11 and sum(hours) == 18
    freezer.tick(timedelta(days=15))
    house.coord.netstudy_fold()
    assert _z2m(house.coord)["messages_by_hour"] == []


@pytest.mark.parametrize("damage", ["x", [], {"a": "x"}, {"a": {"yesterday": [0] * 24}}, {"a": {"2026-12-20": [1] * 23}},
                                    {"a": {"2026-12-20": [1] * 23 + [-1]}}, {"a": {"2026-12-20": [1] * 23 + [None]}}, {7: {}}])
def test_damaged_hours_are_dropped(damage):
    assert _clean_network({"by_hour": damage})["by_hour"] == {}
    assert _clean_network({"needless": damage})["needless"] == {}
