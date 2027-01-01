# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_damage.py, Version: 0.33.17 (2027-01-01)

"""What a network says about itself, read back from a damaged file: the
pages and the download open, and the rest is kept (rule STOR-07)."""

from __future__ import annotations

import copy
import json
import random
import time
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_NETWORK_DAYS,
    DATA_NETWORK_HOURS,
    DATA_NETWORK_PATHS,
    DATA_NETWORK_STUDY,
    STACK_Z2M,
    STACK_ZHA,
)
from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics
from custom_components.device_sentinel.study_network import HOUR

from .test_network_zha import PORCH, _house, _joined
from .test_network_zwave_events import _network, _node

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
RECORDS = (DATA_NETWORK_STUDY, DATA_NETWORK_DAYS, DATA_NETWORK_HOURS, DATA_NETWORK_PATHS)
ODD = (None, True, -1, 0, 1e300, float("nan"), float("inf"), 10**30, "", "x", "2026-13-45", [], [None], [[]], {}, {"x": "y"}, {"2026-12-20": {"1": {}}}, [1, "a", None, {}])
HALL = "0x00bb"


async def _full(hass, freezer):
    """A house whose three networks have something in each record."""
    freezer.move_to("2026-12-20T20:10:00+00:00")
    house = await _house(hass, freezer)
    dimmer = _node(12)
    _network(hass, dimmer)
    house.minute()
    dimmer.say("dead")
    dimmer.say("alive")
    _joined(house)
    now = time.time()
    for back in range(0, 72, 3):
        for key, node in ((STACK_Z2M, HALL), (STACK_ZHA, PORCH), ("zwave_js", "12")):
            house.coord._netstudy_add(key, now - back * HOUR, {
                "messages_delivered": 50, "messages_failed": back, "radio_delivered": 40, "commands_failed": 1, "rejoined": 1,
                "went_dead": 1, "commands_received": 9, "noise_readings": 2, "noise_channel_0": 80, "noise_channel_0_max": 44}, node if back % 2 else None)
        house.coord._netstudy_by_hour(STACK_Z2M, now - back * HOUR, HALL, back + 1)
        house.coord._netstudy_needless(STACK_Z2M, now - back * HOUR, HALL)
    house.coord.network_days_fold()
    house.coord.network_hours_fold()
    return house


def _places(value, path=()):
    yield path
    if isinstance(value, dict):
        for key in value:
            yield from _places(value[key], (*path, key))
    elif isinstance(value, list):
        for at, each in enumerate(value):
            yield from _places(each, (*path, at))


def _damage(rng: random.Random, record):
    places = [path for path in _places(record) if path]
    for path in rng.sample(places, min(len(places), rng.randint(1, 4))):
        holder = record
        try:
            for step in path[:-1]:
                holder = holder[step]
            if rng.random() < 0.2 and isinstance(holder, dict):
                holder[rng.choice(["", "x", "-5", "99999", "1e9"])] = copy.deepcopy(rng.choice(ODD))
            else:
                holder[path[-1]] = copy.deepcopy(rng.choice(ODD))
        except (KeyError, IndexError, TypeError):
            continue
    return record


async def test_six_hundred_damaged_files(hass: HomeAssistant, mqtt_mock, freezer, caplog):
    house = await _full(hass, freezer)
    coord, rng = house.coord, random.Random(20270101)
    good = {name: copy.deepcopy(coord.data[name]) for name in RECORDS if name in coord.data}
    assert set(good) >= {DATA_NETWORK_STUDY, DATA_NETWORK_DAYS, DATA_NETWORK_HOURS}
    keys = (STACK_Z2M, STACK_ZHA, "zwave_js")
    for turn in range(600):
        name = rng.choice(list(good))
        for each, value in good.items():
            coord.data[each] = copy.deepcopy(value)
        coord.data[name] = _damage(rng, coord.data[name]) if turn % 20 else copy.deepcopy(rng.choice(ODD))
        caplog.clear()
        for key in keys:
            for part in ("network_health", "network_zwave", "network_zha", "network_routes", "network_signal_days"):
                json.dumps(getattr(coord, part)(key), allow_nan=False)
        json.dumps(coord.netstudy_download(), allow_nan=False)
        coord.rejoin_rows()
        coord.needless_days([house.hall.id])
        coord.netstudy_fold()
        said = [row.getMessage() for row in caplog.records if "not worked out" in row.getMessage() or "were not read" in row.getMessage()]
        assert said == [], (turn, name, said)


async def test_the_whole_download_and_each_page_open(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _full(hass, freezer)
    for name in RECORDS:
        house.coord.data[name] = {STACK_Z2M: {"by_hour": [1], "needless": 7, "hours": "x"}, STACK_ZHA: 5, "zwave_js": {"days": {"2026-12-20": [1]}}}
    for key in (STACK_Z2M, STACK_ZHA, "zwave_js"):
        assert house.coord.dashboard_network(key)
    assert await async_get_config_entry_diagnostics(hass, house.coord.entry)


async def test_what_zha_holds_can_be_anything(hass: HomeAssistant, mqtt_mock, freezer):
    """Another integration's objects: whatever is there, nothing raises."""
    house = await _full(hass, freezer)
    for odd in (None, 7, "x", [], SimpleNamespace(), SimpleNamespace(gateway_proxy=None), SimpleNamespace(gateway_proxy=SimpleNamespace(device_proxies={PORCH: None, None: 3}))):
        hass.data["zha"] = odd
        house.coord._zha_follow(time.time())
        house.minute()
        house.coord.network_routes(STACK_ZHA)
        house.coord.zha_unplaced([house.porch.id, "gone"])
    for record in (None, [], {"signal_scale": "rssi", "signal_daily_p50": "abc"}, {"signal_scale": "rssi", "signal_daily_p50": [float("nan")] * 9, "daily_dates": {"signal": {"last": 3}}}):
        house.coord.data[DATA_DEVICES][house.porch.id] = record
        assert house.coord.network_signal_days(STACK_ZHA) is None
