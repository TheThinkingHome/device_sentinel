# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_zwave_page.py, Version: 0.33.16 (2027-01-01)

"""What a Z-Wave network's page shows of its counts (rule STACK-34)."""

from __future__ import annotations

import json
import time
from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import DATA_DEVICES, DEV_RESPONSE
from custom_components.device_sentinel.response_days import new_block
from custom_components.device_sentinel.study_network import _NUMBER, NOISE_FLOOR

from .test_network_zwave_events import _node, _tick, _zwave

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
KEY = "zwave_js"


def _day(back: int = 0) -> str:
    return (dt_util.now().date() - timedelta(days=back)).isoformat()


def _add(house, back: int, device: str | None = None, **counts) -> None:
    """Counts of a day, as the minute looks would have left them."""
    at = dt_util.now().replace(hour=12).timestamp() - back * 86400
    house.coord._netstudy_add(KEY, at, counts, device)


async def _page(hass, freezer, began: int = 20):
    house = await _zwave(hass, freezer, _node(12), _node(20), _node(30))
    _tick(house, freezer)
    part = house.coord._netstudy_record()[KEY]
    part["since"] = part["heard"] = round(time.time() - began * 86400)
    house.part = part
    return house


async def test_a_devices_week_has_the_most_trouble_first(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _page(hass, freezer)
    _add(house, 0, "12", commands_sent=5, commands_received=900, round_trip_ms_max=40)
    _add(house, 6, "20", went_dead=1, commands_sent=3)
    _add(house, 7, "20", went_dead=9)
    _add(house, 2, "30", response_timeouts=2, commands_dropped_receiving=4, commands_dropped_sending=1, round_trip_ms_max=2400)
    _add(house, 1, "99", commands_sent=8)  # no longer in Home Assistant
    house.part["dead"]["12"] = 0
    rows = house.coord.network_zwave(KEY)["devices"]
    assert [(row["name"], row["dead"], row["no_reply"], row["dropped"], row["unread"], row["slowest_ms"], row["now"]) for row in rows] == [
        ("Garage Door", 1, 0, 0, 0, None, False), ("Front Door", 0, 2, 1, 4, 2400, False), ("Den Dimmer", 0, 0, 0, 0, 40, True)]
    assert (rows[2]["sent"], rows[2]["received"]) == (5, 900)


async def test_the_missed_commands_come_from_home_assistant(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    """Z-Wave JS counts nothing when the device is not there: a tester
    pulled a plug, two commands were missed and its counts stayed at 0."""
    house = await _page(hass, freezer)
    _add(house, 0, "12", went_dead=1, commands_sent=89, commands_received=89)
    block = new_block(_day())
    block["days"] = [[_day(1), 400.0, 900.0, 25, 23, 0, 2]]
    house.coord.data[DATA_DEVICES][house.den.id][DEV_RESPONSE] = block
    (row,) = house.coord.network_zwave(KEY)["devices"]
    assert (row["dead"], row["missed"], row["no_reply"] + row["dropped"] + row["unread"]) == (1, 2, 0)
    monkeypatch.setattr(house.coord, "response_enabled", lambda: False)
    assert house.coord.network_zwave(KEY)["devices"][0]["missed"] is None


async def test_this_week_and_the_week_before(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _page(hass, freezer)
    for back in range(14):
        _add(house, back, None, commands_received=100 if back < 7 else 50, went_dead=1 if back < 7 else 2, controller_jammed=1, controller_unresponsive=1)
    weeks = house.coord.network_zwave(KEY)["weeks"]
    assert weeks["received"] == [100, 50] and weeks["dead"] == [7, 14] and weeks["controller"] == [14, 14] and weeks["unread"] == [0, 0]


@pytest.mark.parametrize(("began", "before"), [(3, None), (13, None), (14, 0)])
async def test_a_week_is_compared_only_when_it_was_whole(hass: HomeAssistant, mqtt_mock, freezer, began, before):
    house = await _page(hass, freezer, began)
    _add(house, 0, None, commands_received=80)
    weeks = house.coord.network_zwave(KEY)["weeks"]
    assert weeks["unread"] == [0, before] and weeks["dead"] == [0, before]
    assert weeks["received"][0] == round(80 / min(7, began + 1))


async def test_what_began_later_is_compared_later(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _page(hass, freezer)
    house.part["heard"] = round(time.time() - 2 * 86400)
    weeks = house.coord.network_zwave(KEY)["weeks"]
    assert weeks["unread"] == [0, 0] and weeks["dead"] == [0, None]


async def test_the_noise_by_day(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _page(hass, freezer)
    loud = lambda dbm: dbm - NOISE_FLOOR  # noqa: E731
    for back, level in ((3, -84), (1, -90)):
        _add(house, back, None, noise_readings=2, noise_channel_0=2 * loud(level), noise_channel_0_max=loud(level + 4),
             # A channel not in use, as an older file can hold it.
             noise_channel_3=2 * loud(0), noise_channel_3_max=loud(0))
    noise = house.coord.network_zwave(KEY)["noise"]
    assert noise == {"first": _day(3), "channels": [{"channel": 1, "days": [[-84.0, -80], None, [-90.0, -86]]}]}


async def test_a_controller_that_gives_no_noise_has_no_chart(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _page(hass, freezer)
    _add(house, 0, None, commands_sent=5)
    assert house.coord.network_zwave(KEY)["noise"] is None


async def test_a_part_that_fails_costs_only_itself(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    house = await _page(hass, freezer)
    _add(house, 0, "12", went_dead=1)
    monkeypatch.setattr(house.coord, "_zwave_noise_days", lambda _key: 1 / 0)
    monkeypatch.setattr(house.coord, "_zwave_weeks", lambda _key, _part: 1 / 0)
    page = house.coord.network_zwave(KEY)
    assert page["noise"] is None and page["weeks"] is None and len(page["devices"]) == 1
    json.dumps(house.coord.dashboard_network(KEY), allow_nan=False)


def test_the_counts_named_are_counted():
    from custom_components.device_sentinel import network_zwave_page as page

    names = [*page.DEVICE_COUNTS.values(), *(each for group in (page._COUNTED, page._HEARD) for one in group.values() for each in one)]
    assert all(name in _NUMBER for name in names)
