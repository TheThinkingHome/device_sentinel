# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_hours.py, Version: 0.33.14 (2026-12-31)

"""A network's hours, the devices that rejoined and the routers that went
offline, kept for as long as the history (rule STACK-29)."""

from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.const import DATA_NETWORK_HOURS, DATA_NETWORK_STUDY, STACK_Z2M
from custom_components.device_sentinel.network_hours import clean_network_hours
from custom_components.device_sentinel.normalise import check_storage

from .test_network_health_study import FAILED, NCP, _device, _hours, _log, _z2m
from .test_network_health_study import _house as _study_house

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
HALL = "0x00bb"


async def _house(hass: HomeAssistant, freezer):
    """The study's house, its Zigbee2MQTT told apart as a real one is."""
    house = await _study_house(hass, freezer)
    reader = house.coord._bridge_readers[STACK_Z2M]
    reader.set_announce_recorder(house.coord._record_announced)
    reader.set_offline_recorder(house.coord._record_offline)
    return house


def _event(house, kind: str, address: str = HALL) -> None:
    house.coord._bridge_readers[STACK_Z2M]._on_event(SimpleNamespace(payload=json.dumps(
        {"type": kind, "data": {"friendly_name": "Hall Light", "ieee_address": address}})))


def _said(house, state: str, name: str = "Hall Light") -> None:
    house.coord._bridge_readers[STACK_Z2M]._on_availability(SimpleNamespace(
        topic=f"zigbee2mqtt/{name}/availability", payload=json.dumps({"state": state})))


def _hour(when: str) -> int:
    from homeassistant.util import dt as dt_util

    return int(dt_util.parse_datetime(when).timestamp())


async def test_each_rejoin_is_counted_for_its_device_and_its_hour(hass: HomeAssistant, mqtt_mock, freezer):
    freezer.move_to("2026-12-20T20:10:00+00:00")
    house = await _house(hass, freezer)
    for _again in range(3):
        _event(house, "device_announce")
    _event(house, "device_interview")
    freezer.tick(timedelta(hours=2))
    _event(house, "device_announce")
    part = _z2m(house.coord)
    assert _device(part, "Hall Light")["rejoined"] == 4
    _rows, seen = house.coord.network_hour_rows(STACK_Z2M)
    assert seen == {_hour("2026-12-20T20:00:00+00:00"): {HALL: [3, 0]}, _hour("2026-12-20T22:00:00+00:00"): {HALL: [1, 0]}}
    kept = part["kept_hours"]["seen"]["2026-12-20T20:00:00+00:00"]
    assert kept == [{"device_id": house.hall.id, "name": "Hall Light", "rejoined": 3, "went_offline": 0}]
    assert HALL not in json.dumps(part)


async def test_a_router_that_goes_offline_is_counted_once_and_a_sensor_is_not(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    reader = house.coord._bridge_readers[STACK_Z2M]
    # The word kept on the broker is where it stood, not news.
    _said(house, "offline")
    assert house.coord.network_hour_rows(STACK_Z2M)[1] == {}
    for state in ("online", "offline", "offline", "online", "offline"):
        _said(house, state)
    [row] = house.coord.network_hour_rows(STACK_Z2M)[1].values()
    assert row == {HALL: [0, 2]}
    reader._devices_by_name["Hall Light"]["type"] = "EndDevice"
    for state in ("online", "offline"):
        _said(house, state)
    _said(house, "online", "No Such Device")
    _said(house, "offline", "No Such Device")
    [row] = house.coord.network_hour_rows(STACK_Z2M)[1].values()
    assert row == {HALL: [0, 2]}


async def test_the_hours_outlive_the_study_and_end_with_the_history(hass: HomeAssistant, mqtt_mock, freezer):
    freezer.move_to("2026-12-20T20:50:00+00:00")
    house = await _house(hass, freezer)
    coord = house.coord
    _log(hass, NCP, "info")
    _log(hass, FAILED)
    await hass.async_block_till_done()
    _event(house, "device_announce")
    before = coord.network_hour_rows(STACK_Z2M)
    assert before[0] == {_hour("2026-12-20T20:00:00+00:00"): [683, 10, 1, 140]}
    for _night in range(20):
        freezer.tick(timedelta(days=1))
        coord.netstudy_fold()
    assert coord.data[DATA_NETWORK_STUDY][STACK_Z2M]["hours"] == {}
    assert coord.network_hour_rows(STACK_Z2M) == before
    assert check_storage({DATA_NETWORK_HOURS: coord.data[DATA_NETWORK_HOURS]}) == []
    freezer.tick(timedelta(days=int(coord.retention_days)))
    coord.netstudy_fold()
    assert coord.data[DATA_NETWORK_HOURS] == {}


async def test_switched_off_nothing_is_kept_and_what_was_goes(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    _event(house, "device_announce")
    hass.config_entries.async_update_entry(house.entry, options={**house.entry.options, "measure_network_health": False})
    await hass.async_block_till_done()
    coord = house.entry.runtime_data
    coord.netstudy_seen(STACK_Z2M, HALL, "rejoined")
    coord.netstudy_fold()
    assert DATA_NETWORK_HOURS not in coord.data


LOST = "z2m: Adapter disconnected, stopping"


@pytest.mark.parametrize("told", [True, False])
async def test_a_restart_says_when_the_coordinator_was_lost(hass: HomeAssistant, mqtt_mock, freezer, told):
    house = await _house(hass, freezer)
    coord, reader = house.coord, house.coord._bridge_readers[STACK_Z2M]
    reader._on_state(SimpleNamespace(payload="online"))
    coord._note_bridges()
    freezer.tick(timedelta(hours=2))
    _log(hass, LOST if told else "z2m: Stopping Zigbee2MQTT (restart=false, code=0, signal=SIGTERM)")
    await hass.async_block_till_done()
    reader._on_state(SimpleNamespace(payload="offline"))
    freezer.tick(timedelta(seconds=4))
    reader._on_state(SimpleNamespace(payload="online"))
    coord._note_bridges()
    said = "Zigbee2MQTT lost its connection to the coordinator and restarted" if told else "Zigbee2MQTT restarted"
    assert [row["said"] for row in coord.network_events(STACK_Z2M, [])] == [said]
    # An ordinary restart hours later is not that one.
    freezer.tick(timedelta(hours=2))
    reader._on_state(SimpleNamespace(payload="offline"))
    reader._on_state(SimpleNamespace(payload="online"))
    coord._note_bridges()
    assert coord.network_events(STACK_Z2M, [])[0]["said"] == "Zigbee2MQTT restarted"


async def test_an_outage_says_when_the_coordinator_was_lost(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    coord, reader = house.coord, house.coord._bridge_readers[STACK_Z2M]
    coord._grace_until = 0.0
    reader._on_state(SimpleNamespace(payload="online"))
    for minute in range(12):
        if minute == 3:
            _log(hass, LOST)
            await hass.async_block_till_done()
            reader._on_state(SimpleNamespace(payload="offline"))
        if minute in (6, 7):
            [row] = coord.network_outages(STACK_Z2M)
            assert row["open"] and row["what"].endswith(", which lost its connection to the coordinator")
        if minute == 8:
            reader._on_state(SimpleNamespace(payload="online"))
        freezer.tick(60)
        await coord._on_render_tick(None)
        await hass.async_block_till_done()
    [row] = coord.network_outages(STACK_Z2M)
    assert not row["open"] and row["what"].endswith(", which lost its connection to the coordinator")


@pytest.mark.parametrize("damaged", [
    [], "x", {"z2m": []}, {"z2m": {"hours": [], "seen": 5}}, {5: {}},
    {"z2m": {"hours": {"x": [1, 2, 3, 4], "1798000000": [1, 2, 3, 4], "1798002000": [1, 2], "1797998400": ["a", 0, 0, 0],
                       "1797994800": [True, -1, 0, 0]}, "seen": {"1797998400": {"0x1": [2**70, 1], "0x2": "x", "0x3": [0, 0]}}}},
])
async def test_a_damaged_record_is_read_with_care(hass: HomeAssistant, mqtt_mock, freezer, damaged):
    assert all(part == {"hours": {}, "seen": {}, "more": {}, "zwave": {}} for part in clean_network_hours(damaged).values())
    house = await _house(hass, freezer)
    house.coord.data[DATA_NETWORK_HOURS] = damaged
    _event(house, "device_announce")
    house.coord.netstudy_fold()
    json.dumps(house.coord.netstudy_download(), allow_nan=False)
    assert _hours(_z2m(house.coord))["rejoined"] == 1
