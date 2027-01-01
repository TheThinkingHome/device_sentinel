# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_several_devices_one_alert.py, Version: 0.33.14 (2026-12-31)

"""Several devices that fail or come back together are one alert (rules
NOTE-03, NOTE-15).

An integration can lose its cloud while Home Assistant keeps it loaded.
Twenty devices then went unavailable in one minute, and the phone rang
twenty times; when they came back, it named the last of them. The phone
now hears one alert that counts them and one that counts them back. The
Problem List and the bus keep each device.
"""

from __future__ import annotations

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.device_sentinel.const import (
    CONF_HIGH_PRIORITY_TARGETS,
    CONF_UNAVAILABLE_MUTED_DEVICES,
    DATA_DEVICES,
    DATA_TODO_ITEMS,
    DEV_DAILY_MAX,
    DEV_DOWN_SINCE,
    DEV_EVENT_COUNT,
    DEV_LAST_ACTIVITY,
    EVENT_FAULT,
    EVENT_RECOVERED,
    LEARNING_MIN_DAYS,
)
from custom_components.device_sentinel.problem_list import DATA_HELD_FAULTS
from custom_components.device_sentinel.push_lines import PushLine, headline, named

from .helpers import record_events, register_fleet, setup_entry


async def _house(hass: HomeAssistant, count: int, mute: tuple[int, ...] = (), rhythm: float = 600.0):
    """One loaded integration with `count` devices, each learned."""
    source = MockConfigEntry(domain="tuya", title="tuya")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    fleet = register_fleet(hass, source, count)
    for _device, entity_id in fleet:
        hass.states.async_set(entity_id, "1")
    phone = async_mock_service(hass, "notify", "phone")
    entry = await setup_entry(hass, {
        CONF_HIGH_PRIORITY_TARGETS: ["notify.phone"],
        CONF_UNAVAILABLE_MUTED_DEVICES: [fleet[i][0].id for i in mute],
    })
    coord = entry.runtime_data
    _learned(coord, fleet, rhythm)
    return coord, fleet, phone, source


def _learned(coord, fleet, rhythm: float) -> None:
    now = dt_util.utcnow().timestamp()
    coord._grace_until = 0.0
    coord._started_at = now - 60
    for device, _entity_id in fleet:
        record = coord.data[DATA_DEVICES][device.id]
        record[DEV_EVENT_COUNT] = 500
        record[DEV_LAST_ACTIVITY] = now
        record[DEV_DAILY_MAX] = [rhythm] * (LEARNING_MIN_DAYS + 2)


async def _minutes(hass, coord, freezer, count: int, alive=()):
    for _ in range(count):
        freezer.tick(60)
        for entity_id in alive:
            hass.states.async_set(entity_id, "1", {"at": dt_util.utcnow().timestamp()})
        coord._sample_integrations(dt_util.utcnow().timestamp())
        coord._judge_all_devices()
        coord._sync_problem_list()
        await hass.async_block_till_done()


def _down(hass, fleet) -> None:
    for _device, entity_id in fleet:
        hass.states.async_set(entity_id, "unavailable")


def _said(phone, start: int = 0) -> list[str]:
    return [call.data.get("message", "").split(" Summary:")[0] for call in phone[start:]]


async def test_five_that_went_together_are_one_alert_and_one_back(hass: HomeAssistant, freezer):
    coord, fleet, phone, _source = await _house(hass, 7)
    faults, back = record_events(hass, EVENT_FAULT), record_events(hass, EVENT_RECOVERED)
    others = [entity_id for _device, entity_id in fleet[5:]]
    _down(hass, fleet[:5])
    await _minutes(hass, coord, freezer, 40, alive=others)
    [line] = _said(phone)
    assert " 5 of 7 tuya devices became unavailable together: dev 0, dev 1, dev 2 and 2 more. " in line
    assert line.endswith("Look for one cause, such as a hub, a router or a cloud service.")
    # The list and the bus keep each device.
    assert len(coord.data[DATA_TODO_ITEMS]) == 5
    assert len(faults) == 5
    every = [entity_id for _device, entity_id in fleet]
    await _minutes(hass, coord, freezer, 5, alive=every)
    [line] = _said(phone, 1)
    assert line.endswith(", 5 devices recovered: dev 0, dev 1, dev 2 and 2 more.")
    assert len(back) == 5
    assert coord._told_together == {}


async def test_two_are_told_one_by_one(hass: HomeAssistant, freezer):
    coord, fleet, phone, _source = await _house(hass, 4)
    _down(hass, fleet[:2])
    await _minutes(hass, coord, freezer, 40, alive=[e for _d, e in fleet[2:]])
    assert sorted(line.split(", ")[1] for line in _said(phone)) == ["dev 0 became unavailable.", "dev 1 became unavailable."]


async def test_one_that_went_an_hour_before_is_not_counted(hass: HomeAssistant, freezer):
    coord, fleet, phone, _source = await _house(hass, 6)
    _down(hass, fleet[:1])
    await _minutes(hass, coord, freezer, 60, alive=[e for _d, e in fleet[1:]])
    _down(hass, fleet[1:4])
    await _minutes(hass, coord, freezer, 40, alive=[e for _d, e in fleet[4:]])
    first, second = _said(phone)
    assert first.endswith("dev 0 became unavailable.")
    assert " 3 of 6 tuya devices became unavailable together: dev 1, dev 2 and dev 3. " in second


async def test_one_told_a_moment_before_is_not_told_twice(hass: HomeAssistant, freezer):
    """The first to go is told by itself, and the alert for the others
    counts only them."""
    coord, fleet, phone, _source = await _house(hass, 8)
    coord.data[DATA_DEVICES][fleet[0][0].id][DEV_DAILY_MAX] = []  # nothing learned: told at once
    others = [entity_id for _device, entity_id in fleet[1:]]
    _down(hass, fleet[:1])
    await _minutes(hass, coord, freezer, 2, alive=others)
    _down(hass, fleet[1:5])
    await _minutes(hass, coord, freezer, 40, alive=others[4:])
    first, second = _said(phone)
    assert first.endswith("dev 0 became unavailable.")
    assert " 4 more tuya devices became unavailable: dev 1, dev 2, dev 3 and 1 more. Look for one cause" in second


async def test_two_after_one_told_alone_are_two_more(hass: HomeAssistant, freezer):
    coord, fleet, phone, _source = await _house(hass, 6)
    coord.data[DATA_DEVICES][fleet[0][0].id][DEV_DAILY_MAX] = []
    others = [entity_id for _device, entity_id in fleet[1:]]
    _down(hass, fleet[:1])
    await _minutes(hass, coord, freezer, 2, alive=others)
    _down(hass, fleet[1:3])
    await _minutes(hass, coord, freezer, 40, alive=others[2:])
    _first, second = _said(phone)
    assert " 2 more tuya devices became unavailable: dev 1 and dev 2. " in second


async def test_the_alert_gives_the_time_the_first_one_went(hass: HomeAssistant, freezer):
    """With its date where that was yesterday."""
    await hass.config.async_set_time_zone("America/Guayaquil")
    freezer.move_to("2026-12-25 04:57:30+00:00")  # 11:57 PM in the house
    coord, fleet, phone, _source = await _house(hass, 5)
    every = [entity_id for _device, entity_id in fleet]
    for at in range(3):
        _down(hass, fleet[at:at + 1])
        await _minutes(hass, coord, freezer, 1, alive=every[at + 1:])
    await _minutes(hass, coord, freezer, 40, alive=every[3:])
    [line] = _said(phone)
    assert line.startswith("At Dec 24, 11:57 PM, 3 of 5 tuya devices became unavailable together: "), line


async def test_a_restart_after_the_alert_does_not_send_it_again(hass: HomeAssistant, freezer):
    """The alert was sent while the others' own alerts were waiting."""
    coord, fleet, phone, _source = await _house(hass, 8, rhythm=6000.0)
    coord.data[DATA_DEVICES][fleet[0][0].id][DEV_DAILY_MAX] = [600.0] * (LEARNING_MIN_DAYS + 2)
    others = [entity_id for _device, entity_id in fleet[5:]]
    _down(hass, fleet[:5])
    while not phone:
        await _minutes(hass, coord, freezer, 1, alive=others)
    assert " 5 of 8 tuya devices became unavailable together: " in _said(phone)[0]
    assert not coord.data.get(DATA_HELD_FAULTS)
    await coord._save_now()
    assert await hass.config_entries.async_reload(coord.entry.entry_id)
    await hass.async_block_till_done()
    coord = coord.entry.runtime_data
    coord._grace_until = 0.0
    coord._rearm_held_faults()
    await _minutes(hass, coord, freezer, 60, alive=others)
    assert len(phone) == 1, _said(phone)
    await _minutes(hass, coord, freezer, 4, alive=[entity_id for _device, entity_id in fleet])
    [line] = _said(phone, 1)
    assert line.endswith(", 5 devices recovered: dev 0, dev 1, dev 2 and 2 more.")


async def test_a_muted_device_and_a_ticked_one_are_not_counted(hass: HomeAssistant, freezer):
    coord, fleet, phone, _source = await _house(hass, 8, mute=(4,))
    others = [entity_id for _device, entity_id in fleet[5:]]
    _down(hass, fleet[:5])
    await _minutes(hass, coord, freezer, 4, alive=others)
    # Ticked before its alert came due.
    item = next(i for i in coord.data[DATA_TODO_ITEMS] if i["device_id"] == fleet[3][0].id)
    await coord.async_todo_update(uid=item["uid"], status="completed")
    await _minutes(hass, coord, freezer, 40, alive=others)
    [line] = _said(phone)
    assert " 3 of 8 tuya devices became unavailable together: dev 0, dev 1 and dev 2. " in line


async def test_one_that_comes_back_inside_its_own_wait_is_told_back(hass: HomeAssistant, freezer):
    """It was counted in the alert, so its return is news though its own
    alert was never due."""
    coord, fleet, phone, _source = await _house(hass, 5)
    slow = coord.data[DATA_DEVICES][fleet[2][0].id]
    slow[DEV_DAILY_MAX] = [40000.0] * (LEARNING_MIN_DAYS + 2)
    others = [entity_id for _device, entity_id in fleet[3:]]
    _down(hass, fleet[:3])
    await _minutes(hass, coord, freezer, 20, alive=others)
    [line] = _said(phone)
    assert " 3 of 5 tuya devices became unavailable together: " in line
    await _minutes(hass, coord, freezer, 5, alive=[fleet[2][1], *others])
    [line] = _said(phone, 1)
    assert line.endswith("dev 2 recovered.")


async def test_its_next_outage_is_told_again(hass: HomeAssistant, freezer):
    coord, fleet, phone, _source = await _house(hass, 3)
    every = [entity_id for _device, entity_id in fleet]
    _down(hass, fleet)
    await _minutes(hass, coord, freezer, 40)
    await _minutes(hass, coord, freezer, 30, alive=every)
    start = len(phone)
    _down(hass, fleet[:1])
    await _minutes(hass, coord, freezer, 40, alive=every[1:])
    [line] = _said(phone, start)
    assert line.endswith("dev 0 became unavailable.")


@pytest.mark.parametrize("rhythm", [None, 600.0, 6000.0])
async def test_nearly_all_of_them_are_the_integrations_outage(hass: HomeAssistant, freezer, rhythm):
    """Four in five or more is one outage, told once, whatever each
    device has learned (rule UP-23)."""
    coord, fleet, phone, _source = await _house(hass, 5, rhythm=rhythm or 600.0)
    if rhythm is None:
        for device, _entity_id in fleet:
            coord.data[DATA_DEVICES][device.id][DEV_DAILY_MAX] = []
    faults = record_events(hass, EVENT_FAULT)
    others = [fleet[4][1]]
    _down(hass, fleet[:4])
    await _minutes(hass, coord, freezer, 60, alive=others)
    assert _said(phone) == ["tuya down: 4 of 5 total devices unavailable."]
    assert len(coord.data[DATA_TODO_ITEMS]) == 1 and not faults
    await _minutes(hass, coord, freezer, 40, alive=[entity_id for _device, entity_id in fleet])
    assert _said(phone, 1)[0].endswith("4 of its 5 devices went down.") and len(phone) == 2 and not coord.data[DATA_TODO_ITEMS]


async def test_that_outage_is_told_no_sooner_than_the_first_device_would_be(hass: HomeAssistant, freezer):
    """Televisions on a socket that is off for hours each night have
    learned a long wait. One alert for them all keeps it."""
    coord, fleet, phone, _source = await _house(hass, 4, rhythm=36000.0)
    first = coord._notification_delay(fleet[0][0].id)
    assert first > 1200
    every = [entity_id for _device, entity_id in fleet]
    _down(hass, fleet)
    await _minutes(hass, coord, freezer, int(first // 60) - 2)
    assert not phone and len(coord.data[DATA_TODO_ITEMS]) == 1, "listed as one, and not told yet"
    await _minutes(hass, coord, freezer, 40, alive=every)
    assert not phone and not coord.data[DATA_TODO_ITEMS], "back before its wait was over: never told"

    _down(hass, fleet)
    await _minutes(hass, coord, freezer, int(first // 60) + 4)
    assert _said(phone) == ["tuya down: 4 of 4 total devices unavailable."]


async def test_devices_muted_for_unavailable_are_no_outage(hass: HomeAssistant, freezer):
    coord, fleet, phone, _source = await _house(hass, 6, mute=(0, 1, 2, 3))
    others = [entity_id for _device, entity_id in fleet[4:]]
    _down(hass, fleet[:4])
    await _minutes(hass, coord, freezer, 40, alive=others)
    assert not phone and not coord.data[DATA_TODO_ITEMS]


async def test_every_device_muted_is_no_outage(hass: HomeAssistant, freezer):
    coord, fleet, phone, _source = await _house(hass, 4, mute=(0, 1, 2, 3))
    _down(hass, fleet)
    await _minutes(hass, coord, freezer, 40)
    assert not phone and not coord.data[DATA_TODO_ITEMS]


async def test_a_failed_integration_is_its_outage_alone(hass: HomeAssistant, freezer):
    coord, fleet, phone, source = await _house(hass, 4)
    source.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    _down(hass, fleet)
    await _minutes(hass, coord, freezer, 40)
    assert not any("together" in line for line in _said(phone)), _said(phone)
    assert len(phone) == 1


@pytest.mark.parametrize("damaged", [None, [], [1.0], ["x", "unavailable"], [True, "unavailable"], [float("nan"), "unavailable"], [5.0, 3]])
async def test_a_damaged_start_is_left_out(hass: HomeAssistant, freezer, damaged):
    coord, fleet, phone, _source = await _house(hass, 6, rhythm=6000.0)
    _down(hass, fleet[:4])
    await _minutes(hass, coord, freezer, 4, alive=[entity_id for _device, entity_id in fleet[4:]])
    assert len(coord.data[DATA_TODO_ITEMS]) == 4 and not phone
    coord.data[DATA_DEVICES][fleet[3][0].id][DEV_DOWN_SINCE] = damaged
    line = coord._together_line(fleet[0][0].id)
    assert " 3 of 6 tuya devices " in line
    assert coord._together_line(fleet[3][0].id) is None


async def test_a_recovery_takes_the_stored_alert_with_it(hass: HomeAssistant, freezer):
    """A held alert cancelled by the device's return stayed in the stored
    file, so a restart could send it again with the old time."""
    coord, fleet, phone, _source = await _house(hass, 1, rhythm=6000.0)
    _down(hass, fleet)
    await _minutes(hass, coord, freezer, 5)
    assert coord.data.get(DATA_HELD_FAULTS)
    await _minutes(hass, coord, freezer, 5, alive=[fleet[0][1]])
    assert not coord.data.get(DATA_HELD_FAULTS)
    assert _said(phone) == []


def test_the_headline_counts_what_several_did():
    recovered = [PushLine("1:12 PM", name, "recovered") for name in ("B", "a", "C", "D")]
    assert headline(recovered) == "At 1:12 PM, 4 devices recovered: a, B, C and 1 more."
    assert headline(recovered[:2]) == "At 1:12 PM, 2 devices recovered: a and B."
    assert headline(recovered[:1]) == "At 1:12 PM, B recovered."
    # The same device twice, two different things, a plain line among
    # them, or words that hold one device only: the last line.
    assert headline([recovered[0], recovered[0]]) == recovered[0]
    other = PushLine("1:12 PM", "X", "stopped reporting")
    assert headline([*recovered, other]) == other
    assert headline([*recovered, "At 1:12 PM, X was confirmed."]) == "At 1:12 PM, X was confirmed."
    odd = [PushLine("1:12 PM", name, "signal railed") for name in "AB"]
    assert headline(odd) == odd[-1]


def test_names_are_said_as_a_person_would():
    assert named([]) == ""
    assert named(["A"]) == "A"
    assert named(["b", "A"]) == "A and b"
    assert named(["b", "A", "c"]) == "A, b and c"
    assert named(["d", "b", "A", "c"]) == "A, b, c and 1 more"


async def test_a_fault_is_told_before_a_recovery_in_the_same_push(hass: HomeAssistant):
    coord, _fleet, phone, _source = await _house(hass, 1)
    await coord.async_fire_events([
        ("freeze", PushLine("1:12 PM", "A", "stopped reporting"), False),
        ("freeze", PushLine("1:12 PM", "B", "recovered"), True),
    ])
    [call] = phone
    assert "A stopped reporting." in call.data["message"]
