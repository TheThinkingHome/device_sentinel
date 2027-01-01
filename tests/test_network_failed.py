# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_failed.py, Version: 0.33.17 (2027-01-01)

"""The messages a coordinator gave up on, and the device they go with
(rule STACK-35)."""

from __future__ import annotations

import json
import random
from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import STACK_Z2M, STACK_ZHA
from custom_components.device_sentinel.network_failed import FAILED_HOURS_LEAST, alike, goes_with
from custom_components.device_sentinel.study_network import HOUR

from .test_network_health_study import NCP, _health, _house, _log

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
HALL = "0x00bb"


def _hours(count: int = 72, seed: int = 1):
    """Three days: one sensor moves by day, and the failures go with it."""
    rng = random.Random(seed)
    sensor = [rng.choice([0, 0, 0, 20, 40, 60]) for _ in range(count)]
    lamp = [rng.randint(0, 30) for _ in range(count)]
    failed = [4 + each * 2 // 3 + rng.randint(0, 6) for each in sensor]
    return failed, {"sensor": sensor, "lamp": lamp, "silent": [0] * count}


def test_the_device_they_go_with_is_named():
    failed, sent = _hours()
    found = goes_with(failed, sent)
    assert found["node"] == "sensor" and found["alike"] > 0.9 and found["busy"] > 5 * found["quiet"]


def test_no_device_is_named_by_chance():
    """A thousand houses in which nothing goes with the failures."""
    rng = random.Random(7)
    named = 0
    for _ in range(1000):
        count = rng.randint(FAILED_HOURS_LEAST, 168)
        failed = [max(0, int(rng.gauss(20, 12))) for _ in range(count)]
        sent = {str(i): [max(0, int(rng.gauss(10, 8))) for _ in range(count)] for i in range(40)}
        named += goes_with(failed, sent) is not None
    assert named == 0


@pytest.mark.parametrize("change", ["short", "few", "twins", "once", "steady", "none"])
def test_when_nothing_is_said(change):
    failed, sent = _hours()
    if change == "short":
        failed, sent = _hours(FAILED_HOURS_LEAST - 1)
    elif change == "few":
        failed = [1 if each > 30 else 0 for each in failed]
    elif change == "twins":
        # Two sensors on one door: which of them it is cannot be told.
        sent["twin"] = [each + 1 for each in sent["sensor"]]
    elif change == "once":
        sent = {"sensor": [0] * 65 + [90] * 7}
        failed = [2] * 65 + [60] * 7
    elif change == "steady":
        sent = {"lamp": [5] * 72}
    else:
        sent = {}
    assert goes_with(failed, sent) is None


def test_alike_is_what_it_says():
    assert alike([1, 2, 3], [2, 4, 6]) == pytest.approx(1) and alike([1, 2, 3], [3, 2, 1]) == pytest.approx(-1)
    assert alike([1, 1, 1], [1, 2, 3]) == 0 == alike([], []) == alike([1], [2])


async def _counted(hass, freezer, hours: int = 72):
    """The same through the study's own listening: a counters' line an
    hour, and a health report every ten minutes."""
    freezer.move_to("2026-12-20T00:05:00+00:00")
    house = await _house(hass, freezer)
    failed, sent = _hours(hours)
    began, total = dt_util.utcnow().timestamp() - 3600, 0
    _health(hass, began + 3600, 3600, {HALL: (0, 0, 0)})
    await hass.async_block_till_done()
    counters = NCP.split("] ")
    numbers = counters[1].split(",")
    for lost, messages in zip(failed, sent["sensor"]):
        for part in range(6):
            freezer.tick(600)
            total += messages // 6 + (messages % 6 if part == 5 else 0)
            at = dt_util.utcnow().timestamp()
            _health(hass, at, round(at - began), {HALL: (total, 0, 0)})
        numbers[11] = str(lost)
        _log(hass, f"{counters[0]}] {','.join(numbers)}", "info")
        await hass.async_block_till_done()
    house.failed = failed
    return house


async def test_it_comes_from_what_the_study_hears(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _counted(hass, freezer)
    found = house.coord.network_failed(STACK_Z2M)
    assert (found["device"]["device_id"], found["device"]["name"]) == (house.hall.id, "Hall Light")
    # The newest hours, each with its own number, the newest last.
    assert [count for _hour, count in found["latest"]] == house.failed[-6:]
    hours = [dt_util.parse_datetime(hour) for hour, _count in found["latest"]]
    assert all(later - one == timedelta(hours=1) for one, later in zip(hours, hours[1:]))
    assert timedelta(0) <= dt_util.utcnow() - hours[-1] < timedelta(hours=2)
    assert found["device"]["alike"] >= 0.7 and found["hours"] >= 70 and found["a_day"][1] is None
    assert abs(found["a_day"][0] - sum(house.failed) / 4) < sum(house.failed) / 8
    page = house.coord.dashboard_network(STACK_Z2M)
    assert page["health"]["failed"] == found and HALL not in json.dumps(page)
    assert house.coord.network_failed(STACK_ZHA) is None


async def test_it_says_how_long_it_still_needs(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _counted(hass, freezer, 20)
    found = house.coord.network_failed(STACK_Z2M)
    assert found["device"] is None and found["hours"] < found["hours_needed"] == FAILED_HOURS_LEAST


async def test_a_coordinator_that_does_not_count_them_has_no_section(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    for minutes in (0, 10):
        at = dt_util.utcnow().timestamp() + minutes * 60
        _health(hass, at, 3600 + minutes * 60, {HALL: (minutes, 0, 0)})
    await hass.async_block_till_done()
    assert house.coord.network_failed(STACK_Z2M) is None


async def test_two_weeks_and_a_device_that_is_gone(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    freezer.move_to("2026-12-20T18:00:00+00:00")
    house = await _house(hass, freezer)
    now = dt_util.utcnow().timestamp()
    for back in range(13 * 24):
        at = now - back * HOUR
        week = back // (7 * 24)
        house.coord._netstudy_add(STACK_Z2M, at, {"messages_delivered": 100, "messages_failed": 10 if week else 20})
        house.coord._netstudy_by_hour(STACK_Z2M, at, "0xdead", 5 + back % 9)
    found = house.coord.network_failed(STACK_Z2M)
    assert found["device"] is None and found["hours"] == 0
    assert 400 <= found["a_day"][0] <= 480 and 200 <= found["a_day"][1] <= 280
    monkeypatch.setattr(house.coord, "_network_failed", lambda _key: 1 / 0)
    assert house.coord.network_failed(STACK_Z2M) is None
    freezer.tick(timedelta(days=30))
