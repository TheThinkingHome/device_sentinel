# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_damaged_values_at_start.py, Version: 0.33.15 (2027-01-01)

"""A damaged stored value never stops a start or the download (rule STOR-07).

Three values passed the shape check and then raised: a percentile state
whose positions no estimator could write divided by zero in the fold of
a missed midnight, a skipped-days list that was not a list raised in the
same fold, so Device Sentinel did not start, and a Wi-Fi tracker's wired
or wireless count holding text stopped the download. Each was found by
starting the reference house from files damaged at random.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_WIFI_MEDIUM,
    DEV_SIGNAL_P50_STATE,
    STORAGE_CLOCKS_KEY,
    STORAGE_KEY,
)
from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics
from custom_components.device_sentinel.psquare import psquare_state_ok

from .helpers import register_device, setup_entry

GOOD_STATE = [9.0, -80.0, -78.0, -75.0, -71.0, -60.0, 1.0, 3.0, 5.0, 7.0, 9.0]


def test_a_state_the_estimator_writes_is_accepted():
    assert psquare_state_ok(GOOD_STATE)
    assert psquare_state_ok([2.0, -80.0, -70.0, 0.0, 0.0, 0.0, 1.0, 2.0, 2.0, 2.0, 2.0])


@pytest.mark.parametrize(
    "state",
    [
        [9.0, -80.0, -78.0, -75.0, -71.0, -60.0, 1.0, 3.0, 5.0, -1.0, 9.0],
        [9.0, -80.0, -78.0, -75.0, -71.0, -60.0, 1.0, 3.0, 3.0, 7.0, 9.0],
        [9.0, -60.0, -78.0, -75.0, -71.0, -80.0, 1.0, 3.0, 5.0, 7.0, 9.0],
        [9.5, -80.0, -78.0, -75.0, -71.0, -60.0, 1.0, 3.0, 5.0, 7.0, 9.0],
        [9.0, -80.0, -78.0],
    ],
)
def test_a_state_no_estimator_writes_is_refused(state):
    assert not psquare_state_ok(state)


async def _restart_with(hass, hass_storage, freezer, caplog, damage):
    freezer.move_to("2026-12-10 20:00:00+00:00")
    device, (entity_id,) = register_device(hass, "dm", name="Damage Probe")
    hass.states.async_set(entity_id, "-70")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord.data[DATA_WIFI_MEDIUM] = {"device_tracker.phone": {"wired": 2, "wireless": 40}}
    await coord._save_now()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    damage(hass_storage, device.id)
    # A day later, so the start folds the missed midnight.
    freezer.tick(timedelta(days=1))
    caplog.set_level(logging.WARNING)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    for _ in range(3):
        freezer.tick(timedelta(seconds=60))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()
    json.dumps(await async_get_config_entry_diagnostics(hass, entry), default=str)
    errors = [r.getMessage()[:160] for r in caplog.records if r.levelno >= logging.ERROR]
    assert not errors, errors
    return coord, device


REFERENCE = os.path.join(os.path.dirname(__file__), "fleets", "reference")
FILES = ["device_sentinel.storage", "device_sentinel.history", "device_sentinel.clocks", "device_sentinel.answers"]


async def _reference_with(hass, hass_storage, freezer, caplog, damage):
    """The reference house, damaged, started a day after its last save so
    the start folds the midnight it missed."""
    freezer.move_to("2026-12-10 20:00:00+00:00")
    for name in FILES:
        with open(os.path.join(REFERENCE, name), encoding="utf-8") as handle:
            hass_storage[name] = json.load(handle)
    damage(hass_storage)
    caplog.set_level(logging.WARNING)
    entry = await setup_entry(hass)
    for _ in range(3):
        freezer.tick(timedelta(seconds=60))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()
    json.dumps(await async_get_config_entry_diagnostics(hass, entry), default=str)
    errors = [r.getMessage()[:160] for r in caplog.records if r.levelno >= logging.ERROR]
    assert not errors, errors
    return entry.runtime_data


async def test_an_impossible_percentile_state_never_stops_a_start(hass, hass_storage, freezer, caplog):
    def damage(storage):
        state = storage[STORAGE_CLOCKS_KEY]["data"]["clocks"]["02fa0000000000000000000000000003"]
        state[DEV_SIGNAL_P50_STATE][8] = -1.0

    coord = await _reference_with(hass, hass_storage, freezer, caplog, damage)
    record = coord.data[DATA_DEVICES]["02fa0000000000000000000000000003"]
    state = record.get(DEV_SIGNAL_P50_STATE)
    assert state is None or psquare_state_ok(state)


async def test_skipped_days_that_are_no_list_never_stop_a_start(hass, hass_storage, freezer, caplog):
    def damage(storage):
        record = storage[STORAGE_KEY]["data"]["devices"]["02fa0000000000000000000000000003"]
        record["daily_dates"]["daily_max"]["skipped"] = True

    await _reference_with(hass, hass_storage, freezer, caplog, damage)


@pytest.mark.parametrize("value", ["x", None, [], -5, True])
async def test_a_damaged_wifi_count_never_stops_the_download(hass, hass_storage, freezer, caplog, value):
    def damage(storage, _device_id):
        storage[STORAGE_KEY]["data"][DATA_WIFI_MEDIUM] = {"device_tracker.phone": {"wired": value, "wireless": 40}}

    coord, _device = await _restart_with(hass, hass_storage, freezer, caplog, damage)
    assert coord.wifi_medium_of("device_tracker.phone") == "wireless"


def _nested(depth: int = 200) -> dict:
    found: dict = {}
    for _ in range(depth):
        found = {"a": found}
    return found


@pytest.mark.parametrize("key", ["wifi_medium", "wifi_medium_rejected", "routers_seen"])
@pytest.mark.parametrize("value", ["x", 7, True, None, [[1]], {"device_tracker.phone": "x"}, {"device_tracker.phone": [1]},
                                   {"device_tracker.phone": {"wired": {}}}, [None, 3], {"a": None}, _nested()],
                         ids=["text", "number", "yes", "nothing", "lists", "text row", "list row", "deep count", "no names", "no row", "nested"])
async def test_a_damaged_wifi_list_never_stops_a_start_or_a_download(hass, hass_storage, freezer, caplog, key, value):
    """Three lists were kept as they were read, and 11 of 15 kinds of
    damage stopped the download or the start."""
    from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

    def damage(storage, _device_id):
        storage[STORAGE_KEY]["data"][key] = value

    coord, _device = await _restart_with(hass, hass_storage, freezer, caplog, damage)
    assert await async_get_config_entry_diagnostics(hass, coord.entry)
    coord.dashboard_integrations()
    coord.rebuild_wifi_ties() if hasattr(coord, "rebuild_wifi_ties") else None
    coord._score_wifi_medium("device_tracker.phone", "wireless", 1.0)
    assert coord.wifi_medium_of("device_tracker.phone") == "wireless"


async def test_one_bad_wifi_row_costs_only_itself(hass, hass_storage, freezer, caplog):
    def damage(storage, _device_id):
        storage[STORAGE_KEY]["data"]["wifi_medium"] = {"device_tracker.good": {"wired": 0, "wireless": 40}, "device_tracker.bad": [1]}
        storage[STORAGE_KEY]["data"]["wifi_medium_rejected"] = {"device_tracker.good": 2, "device_tracker.bad": -1}

    coord, _device = await _restart_with(hass, hass_storage, freezer, caplog, damage)
    assert coord.wifi_medium_of("device_tracker.good") == "wireless"
    assert coord.wifi_medium_rejected == {"device_tracker.good": 2}
