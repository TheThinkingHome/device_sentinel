# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_events.py, Version: 0.33.14 (2026-12-31)

"""What Zigbee2MQTT saw happen, whatever coordinator it has (rule
STACK-31), and what it counted of one device (rule DEV-24)."""

from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import DATA_NETWORK_HOURS, DATA_NETWORK_STUDY, STACK_Z2M
from custom_components.device_sentinel.network_hours import clean_network_hours
from custom_components.device_sentinel.normalise import check_storage
from custom_components.device_sentinel.study_network import clean_network_study

from .test_network_health_study import FAILED, NCP, PING, _log
from .test_network_hours import HALL, _event, _house, _said

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
TEXAS = FAILED.split(" failed: ")[0] + " failed: 'Error: ZCL command failed (Data request failed with error: 'MAC_NO_ACK' (0xe9))'"


def _coordinator(house, kind: str = "ZStack3x0", availability: bool | None = True) -> None:
    house.coord._bridge_readers[STACK_Z2M]._on_info(SimpleNamespace(retain=True, payload=json.dumps({
        "version": "2.14.4", "log_level": "info",
        "coordinator": {"type": kind, "ieee_address": "0x0001", "meta": {"revision": 20240316}},
        "config": {"availability": {"enabled": availability}},
    })))


def _happened(house) -> dict:
    found = house.coord.network_health(STACK_Z2M)["events"]
    json.dumps(found, allow_nan=False)
    assert HALL not in json.dumps(found)
    return found


async def _texas(hass: HomeAssistant, freezer):
    freezer.move_to("2026-12-20T20:10:00+00:00")
    house = await _house(hass, freezer)
    _coordinator(house)
    return house


async def test_each_hour_has_what_went_wrong_in_it(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _texas(hass, freezer)
    _log(hass, TEXAS)
    _log(hass, TEXAS)
    _event(house, "device_announce")
    for state in ("online", "offline"):
        _said(house, state)
    # One breakdown: it fails, and Zigbee2MQTT stops.
    _log(hass, "zh:zstack:znp: Error while parsing to ZpiObject 'x'")
    _log(hass, "z2m: Adapter disconnected, stopping")
    freezer.tick(timedelta(hours=2))
    _log(hass, "z2m:mqtt: MQTT publish: topic 'zigbee2mqtt/Hall Light', payload '{}'", "info")
    await hass.async_block_till_done()
    found = _happened(house)
    [day] = found["squares"]
    cells = [(at, cell) for at, cell in enumerate(day["cells"]) if cell is not None]
    # Failed commands, rejoins, routers offline and the coordinator; then an
    # hour with nothing, and none where nothing was heard.
    assert [cell for _at, cell in cells] == [[2, 1, 1, 1], [0, 0, 0, 0]] and cells[1][0] - cells[0][0] == 2
    assert found["weeks"][0] == {"failed": 2, "rejoined": 1, "offline": 1, "coordinator": 1, "counted": 2, "rejoin_hours": 2, "enough": False}
    assert (found["weeks"][1]["counted"], found["weeks"][1]["rejoined"]) == (0, None)
    assert found["reasons"] == [{"why": "not acknowledged", "times": 2, "devices": 1, "last": "2026-12-20T20:10:00+00:00"}]
    [router] = found["offline"]
    assert router == {"device_id": house.hall.id, "name": "Hall Light", "times": 1, "before": 0, "last": "2026-12-20T20:10:00+00:00"}
    assert [(row["name"], row["times"]) for row in found["rejoins"]] == [("Hall Light", 1)]
    # A row for each device and each reason, and how often it came.
    assert [(row["what"], row["name"], row["why"], row["times"]) for row in found["latest"]] == [
        ("coordinator_lost", "the coordinator", "was lost", 1), ("coordinator_errors", "the coordinator", "reported an error", 1),
        ("went_offline", "Hall Light", "went offline", 1),
        ("commands_failed", "Hall Light", "not acknowledged", 2)]
    assert (found["events"], found["availability"], found["coordinator"], found["roles"]) == (5, True, "ZStack3x0", [])
    assert found["days"] == [{"day": day["day"], "wrong": [2, 1, 1, 1]}]


async def test_a_silicon_labs_coordinator_has_no_such_squares(hass: HomeAssistant, mqtt_mock, freezer):
    """It says how many messages got no answer, which tells more: from its
    first hour, and before it."""
    house = await _texas(hass, freezer)
    _coordinator(house, "EmberZNet")
    _log(hass, FAILED)
    await hass.async_block_till_done()
    found = _happened(house)
    assert found["squares"] is None and found["weeks"][0]["failed"] == 1 and found["latest"]
    # Nor one whose kind is not known yet, once its counters came.
    house.coord._bridge_readers[STACK_Z2M]._coordinator_type = None
    assert _happened(house)["squares"] is not None
    freezer.tick(timedelta(minutes=45))
    _log(hass, NCP, "info")
    await hass.async_block_till_done()
    assert _happened(house)["squares"] is None


async def test_what_happened_outlives_the_study(hass: HomeAssistant, mqtt_mock, freezer):
    """The squares are of the last fifteen days, and a lost coordinator is
    in them after the study's own fourteen."""
    house = await _texas(hass, freezer)
    _log(hass, "z2m: Adapter disconnected, stopping")
    await hass.async_block_till_done()
    for _night in range(14):
        freezer.tick(timedelta(days=1))
        house.coord.netstudy_fold()
    freezer.tick(timedelta(minutes=30))
    house.coord.netstudy_fold()
    assert house.coord._netstudy_record()[STACK_Z2M]["hours"] == {}
    squares = _happened(house)["squares"]
    assert len(squares) == 15
    assert [cell for cell in squares[0]["cells"] if cell] == [[0, 0, 0, 1]]


async def test_the_busiest_devices_and_zigbee2mqtts_own_figures(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _texas(hass, freezer)
    now = 1_797_797_400
    for at, uptime, sent in ((0, 1000, 10), (600, 1600, 110), (1200, 60, 40)):
        async_report(hass, now + at, uptime, {HALL: (sent, 0, 0), "0x0099": (sent // 2, 1, 0)}, memory=150.4 + at / 100)
        freezer.tick(timedelta(minutes=10))
    await hass.async_block_till_done()
    found = _happened(house)
    # A device Home Assistant has not is no row, and is in the whole.
    [talker] = found["talkers"]
    assert (talker["name"], talker["share"]) == ("Hall Light", round(140 / (140 + 70), 4))
    assert talker["a_day"] == 140
    rows = found["figures"]["rows"]
    assert (rows["messages"], rows["starts"], rows["memory"]) == ([210, None], [1, None], [162, None])
    assert found["figures"]["enough"] is False


async def test_what_was_not_counted_yet_is_not_told_as_none(hass: HomeAssistant, mqtt_mock, freezer):
    """A house that comes from a release before has ten days of the older
    counts, and none of the newer ones."""
    house = await _texas(hass, freezer)
    for _day in range(10):
        _log(hass, "z2m: Adapter disconnected, stopping")
        await hass.async_block_till_done()
        freezer.tick(timedelta(days=1))
    record = house.coord._netstudy_record()[STACK_Z2M]
    record["fuller"] = None
    _log(hass, "z2m: Entity 'x' is unknown")
    await hass.async_block_till_done()
    figures = _happened(house)["figures"]
    assert (figures["rows"]["lost"], figures["rows"]["refused"]) == ([6, 4], [1, None])
    # Nor is a health report that never came a house with no messages.
    assert figures["rows"]["messages"] == [None, None]
    assert figures["enough"] is True
    weeks = _happened(house)["weeks"]
    assert (weeks[0]["coordinator"], weeks[1]["coordinator"], weeks[1]["rejoined"], weeks[1]["failed"]) == (6, None, None, 0)


def async_report(hass: HomeAssistant, at: float, uptime: int, devices: dict, memory: float) -> None:
    from pytest_homeassistant_custom_component.common import async_fire_mqtt_message

    async_fire_mqtt_message(hass, "zigbee2mqtt/bridge/health", json.dumps({
        "response_time": round(at * 1000), "process": {"uptime_sec": uptime, "memory_used_mb": memory, "memory_percent": 1.2},
        "mqtt": {"connected": True, "queued": 0},
        "devices": {address: {"messages": m, "leave_count": left, "network_address_changes": moved} for address, (m, left, moved) in devices.items()},
    }))


async def test_routers_and_other_devices_side_by_side(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _texas(hass, freezer)
    house.coord._bridge_readers[STACK_Z2M]._on_devices(SimpleNamespace(payload=json.dumps([
        {"friendly_name": "Coordinator", "ieee_address": "0x0001", "type": "Coordinator", "network_address": 0},
        {"friendly_name": "Hall Light", "ieee_address": HALL, "type": "Router", "network_address": 52853},
        {"friendly_name": "Door", "ieee_address": "0x00cc", "type": "EndDevice", "network_address": 5},
        {"friendly_name": "Window", "ieee_address": "0x00dd", "type": "EndDevice", "network_address": 6}])))
    _log(hass, TEXAS)
    for _again in range(3):
        _log(hass, TEXAS.replace("Hall Light", "Door"))
    _log(hass, TEXAS.replace("Hall Light", "All Lights"))
    _event(house, "device_announce", "0x00dd")
    await hass.async_block_till_done()
    assert _happened(house)["roles"] == [
        {"role": "routers", "devices": 1, "failed": 1, "rejoined": 0, "a_day": 0},
        {"role": "others", "devices": 2, "failed": 3, "rejoined": 1, "a_day": 0}]


async def test_a_device_has_its_own_figures(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _texas(hass, freezer)
    assert house.coord.device_on_network(house.hall.id) is None
    _log(hass, TEXAS)
    _log(hass, PING.replace("attempt N", "attempt 2"), "warning")
    _log(hass, "zhc:tuya: Failed to sync time with 'Hall Light' (Error: x)")
    freezer.tick(timedelta(days=8))
    _event(house, "device_announce")
    await hass.async_block_till_done()
    found = house.coord.device_on_network(house.hall.id)
    assert found["rows"] == {"rejoined": [1, 0], "failed": [0, 1], "reads": [0, 1]}
    # No health report came, so its messages are not counted, and not none.
    assert (found["days"], found["a_day"], found["enough"]) == ([1.0, 1.0], [None, None], False)
    assert house.coord.dashboard_device(house.hall.id)["on_network"] == found
    assert house.coord.device_on_network(house.porch.id) is None
    # Before rejoins were counted there are none to tell.
    record = house.coord._netstudy_record()[STACK_Z2M]
    record["fuller"] += 8 * 86400
    assert house.coord.device_on_network(house.hall.id)["rows"]["rejoined"] == [1, None]


async def test_switched_off_a_device_has_none(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _texas(hass, freezer)
    _log(hass, TEXAS)
    await hass.async_block_till_done()
    assert house.coord.device_on_network(house.hall.id) is not None
    hass.config_entries.async_update_entry(house.entry, options={**house.entry.options, "measure_network_health": False})
    await hass.async_block_till_done()
    assert house.entry.runtime_data.device_on_network(house.hall.id) is None


async def test_a_page_that_cannot_work_it_out_shows_the_rest(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _texas(hass, freezer)
    assert house.coord.network_health(STACK_Z2M)["events"] is None
    _log(hass, TEXAS)
    await hass.async_block_till_done()
    house.coord._network_happened = lambda key: 1 / 0
    health = house.coord.network_health(STACK_Z2M)
    assert health["events"] is None and health["days"]


async def test_a_network_with_paths_and_no_count_yet_has_no_squares(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _texas(hass, freezer)
    house.coord._netstudy_part(STACK_Z2M, 1_797_797_400.0)
    found = _happened(house)
    assert (found["squares"], found["days"], found["weeks"][0]["counted"]) == (None, [], 0)


async def test_what_is_kept_is_stored_and_read_back_whole(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _texas(hass, freezer)
    _log(hass, TEXAS)
    _log(hass, "z2m: Adapter disconnected, stopping")
    await hass.async_block_till_done()
    house.coord.netstudy_fold()
    held = {name: house.coord.data[name] for name in (DATA_NETWORK_STUDY, DATA_NETWORK_HOURS)}
    assert check_storage(held) == []
    read = json.loads(json.dumps(held))
    assert clean_network_study(read[DATA_NETWORK_STUDY]) == held[DATA_NETWORK_STUDY]
    assert clean_network_hours(read[DATA_NETWORK_HOURS]) == held[DATA_NETWORK_HOURS]


async def test_the_hour_that_comes_twice_is_both_of_them(hass: HomeAssistant, mqtt_mock, freezer):
    await hass.config.async_set_time_zone("America/Chicago")
    freezer.move_to("2026-11-01T06:10:00+00:00")
    house = await _house(hass, freezer)
    _coordinator(house)
    for _again in range(3):
        _log(hass, TEXAS)
        await hass.async_block_till_done()
        freezer.tick(timedelta(hours=1))
    [day] = _happened(house)["squares"]
    assert (day["cells"][1], day["cells"][2]) == ([2, 0, 0, 0], [1, 0, 0, 0])




async def test_latest_events_have_a_row_for_each_device_and_reason(hass: HomeAssistant, mqtt_mock, freezer):
    """However the events of two devices come mixed, and beyond the newest
    hundred: when last, since when and how many times."""
    house = await _texas(hass, freezer)
    began = dt_util.utcnow()
    for turn in range(130):
        _log(hass, TEXAS if turn % 2 else "z2m: Device 'Hall Light' left the network", "error" if turn % 2 else "warning")
        freezer.tick(60)
    await hass.async_block_till_done()
    found = _happened(house)
    assert [(row["what"], row["times"]) for row in found["latest"]] == [("commands_failed", 65), ("left_the_network", 65)]
    assert found["latest"][1]["since"] == began.isoformat()
    assert found["latest"][1]["at"] == (began + timedelta(minutes=128)).isoformat()
    assert found["events"] == 130
