# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_cards.py, Version: 0.33.2 (2026-12-28)

"""The Response cards: commands sent again, which entity, the newest that
went wrong, the average of the other devices, and a network's Worst
Offenders (rules SIG-23, SIG-30, SIG-31)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DEV_RESPONSE,
    DEV_RESPONSE_DETAIL,
    RESPONSE_LAST_KEEP,
    RESPONSE_LIMIT_SECONDS,
)
from custom_components.device_sentinel.normalise import check_records
from custom_components.device_sentinel.response_days import new_block
from custom_components.device_sentinel.response_detail import count_command, detail_ok, entity_totals

from .helpers import register_device, setup_coordinator
from .response_house import answer, command, response_house


def _day(back: int) -> str:
    return (dt_util.now().date() - timedelta(days=back)).isoformat()


def _known(coord, device_id: str, usual: float = 400.0) -> dict:
    """Ten days of ordinary commands, so its usual speed is known."""
    block = new_block(_day(0))
    block["days"] = [[_day(back), usual, 900.0, 6, 6, 0, 0] for back in range(10, 0, -1)]
    coord.data[DATA_DEVICES][device_id][DEV_RESPONSE] = block
    return block


def _failed(coord, device_id: str, missed: int, slow: int, sent: int = 40) -> None:
    block = _known(coord, device_id)
    block["days"][-1] = [_day(1), 400.0, 900.0, sent, sent - missed, slow, missed]


# ------------------------------------------------------------ sent again


async def test_a_command_sent_again_after_the_slow_line_is_missed(hass: HomeAssistant, freezer):
    """The light did nothing, and the command went again 12 seconds later."""
    house = await response_house(hass)
    block = _known(house.coord, house.hall.id)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(12)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(0.4)
    answer(hass, house, house.hall_light, "on")
    await hass.async_block_till_done()
    # What other integrations hear is unchanged (rule SIG-22).
    assert [e["outcome"] for e in house.events] == ["superseded", "confirmed"]
    today = block["today"]
    assert (today["n"], today["ok"], today["none"], today["slow"]) == (2, 1, 1, 0)
    last = house.coord.data[DATA_DEVICES][house.hall.id][DEV_RESPONSE_DETAIL]["last"]
    assert [(row[2], row[3], row[4]) for row in last] == [("light.turn_on", "sent_again", None)]


async def test_a_command_replaced_sooner_counts_nothing(hass: HomeAssistant, freezer):
    """An automation that sends twice in a fifth of a second is no fault."""
    house = await response_house(hass)
    block = _known(house.coord, house.hall.id)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(1.2)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(0.4)
    answer(hass, house, house.hall_light, "on")
    await hass.async_block_till_done()
    assert (block["today"]["n"], block["today"]["none"]) == (1, 0)


async def test_while_learning_a_command_sent_again_counts_nothing(hass: HomeAssistant, freezer):
    house = await response_house(hass)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(30)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    await hass.async_block_till_done()
    assert house.coord.data[DATA_DEVICES][house.hall.id][DEV_RESPONSE] is None


async def test_with_its_network_down_a_command_sent_again_counts_nothing(hass: HomeAssistant, freezer, monkeypatch):
    house = await response_house(hass)
    block = _known(house.coord, house.hall.id)
    monkeypatch.setattr(house.coord, "upstream_down_since", lambda _device: ("bridge", 0.0))
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(12)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    await hass.async_block_till_done()
    assert block["today"]["n"] == 0
    assert house.coord.data[DATA_DEVICES][house.hall.id][DEV_RESPONSE_DETAIL] is None


# ---------------------------------------------------------- which entity


async def test_each_entity_keeps_its_own_count(hass: HomeAssistant, freezer):
    house = await response_house(hass)
    _known(house.coord, house.pump.id)
    # One relay answers; the other never does.
    await command(hass, "switch", "turn_on", {"entity_id": house.pump_one})
    freezer.tick(0.3)
    answer(hass, house, house.pump_one, "on")
    await command(hass, "switch", "turn_on", {"entity_id": house.pump_two})
    freezer.tick(RESPONSE_LIMIT_SECONDS + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    page = house.coord.response_page(house.pump.id)
    rows = {row["entity_id"]: (row["commands"], row["missed"], row["slow"]) for row in page["entities"]}
    assert rows == {house.pump_two: (1, 1, 0), house.pump_one: (1, 0, 0)}
    assert page["entities"][0]["entity_id"] == house.pump_two  # the worse first
    assert [(row["service"], row["outcome"]) for row in page["last"]] == [("turn_on", "missed")]


async def test_a_slow_answer_keeps_its_time(hass: HomeAssistant, freezer):
    house = await response_house(hass)
    _known(house.coord, house.hall.id)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(5.5)
    answer(hass, house, house.hall_light, "on")
    await hass.async_block_till_done()
    row = house.coord.response_page(house.hall.id)["last"][0]
    assert row["outcome"] == "slow"
    assert row["ms"] == pytest.approx(5500, abs=5)


async def test_a_renamed_entity_keeps_its_count_and_a_removed_one_goes(hass: HomeAssistant):
    house = await response_house(hass)
    _known(house.coord, house.pump.id)
    registry = er.async_get(hass)
    one, two = registry.async_get(house.pump_one), registry.async_get(house.pump_two)
    record = house.coord.data[DATA_DEVICES][house.pump.id]
    block = None
    for entry in (one, two):
        block = count_command(block, _day(0), entry.id, "switch.turn_on", 1.0, "missed", None)
    record[DEV_RESPONSE_DETAIL] = block
    registry.async_update_entity(house.pump_one, name="Pump Relay Pool", new_entity_id="switch.pool")
    registry.async_remove(house.pump_two)
    page = house.coord.response_page(house.pump.id)
    # Its name on its own device's page, without the device's before it.
    assert [(row["name"], row["entity_id"]) for row in page["entities"]] == [("Pool", "switch.pool")]
    assert [row["name"] for row in page["last"]] == [None, "Pool"]


def test_the_detail_keeps_a_week_and_the_newest_few():
    block = None
    today = dt_util.now().date()
    for back in range(20, -1, -1):
        day = (today - timedelta(days=back)).isoformat()
        block = count_command(block, day, "a", "light.turn_on", 100.0 - back, "missed" if back % 2 else None, None)
        if back > 10:
            block = count_command(block, day, "gone", "light.turn_on", 0.0, None, None)
        assert detail_ok(block)
    assert set(block["entities"]) == {"a"}  # not commanded for a week
    assert [row[0] for row in block["entities"]["a"]] == [_day(back) for back in range(6, -1, -1)]
    assert len(block["last"]) == RESPONSE_LAST_KEEP
    assert entity_totals(block, _day(0)) == {"a": {"commands": 7, "slow": 0, "missed": 3}}


def test_a_clock_put_back_over_midnight_writes_no_day_twice():
    block = count_command(None, "2026-12-28", "a", "light.turn_on", 1.0, None, None)
    block = count_command(block, "2026-12-27", "a", "light.turn_on", 2.0, "slow", 4000.0)
    block = count_command(block, "2026-12-28", "a", "light.turn_on", 3.0, None, None)
    assert block["entities"]["a"] == [["2026-12-27", 1, 1, 0], ["2026-12-28", 2, 0, 0]]
    assert detail_ok(block)


@pytest.mark.parametrize(
    "damage",
    [
        "x", 3, [], {"entities": {}}, {"entities": [], "last": []}, {"entities": {}, "last": {}},
        {"entities": {"a": []}, "last": []},
        {"entities": {"a": [["2026-12-28", 1, 0]]}, "last": []},
        {"entities": {"a": [["2026-13-45", 1, 0, 0]]}, "last": []},
        {"entities": {"a": [["2026-12-28", -1, 0, 0]]}, "last": []},
        {"entities": {"a": [["2026-12-28", True, 0, 0]]}, "last": []},
        {"entities": {"a": [["2026-12-28", 10**400, 0, 0]]}, "last": []},
        {"entities": {"a": [["2026-12-28", 1, 0, 0], ["2026-12-28", 1, 0, 0]]}, "last": []},
        {"entities": {}, "last": [[1.0, "a", "light.turn_on", ["missed"], None]]},
        {"entities": {}, "last": [[1.0, "a", "light.turn_on", "eaten", None]]},
        {"entities": {}, "last": [[float("nan"), "a", "light.turn_on", "slow", 1.0]]},
        {"entities": {}, "last": [[1e300, "a", "light.turn_on", "slow", 1.0]]},
        {"entities": {}, "last": [[1.0, "a", "light.turn_on", "slow", 1.0]] * (RESPONSE_LAST_KEEP + 1)},
    ],
)
async def test_a_damaged_detail_is_found_and_the_page_still_opens(hass: HomeAssistant, damage):
    hall, _ = register_device(hass, "hall", "Hall Light")
    coord = await setup_coordinator(hass)
    _known(coord, hall.id)
    record = coord.data[DATA_DEVICES][hall.id]
    record[DEV_RESPONSE_DETAIL] = damage
    assert not detail_ok(damage)
    faults = check_records({"d": record})
    assert [fault for fault in faults if fault[1] == DEV_RESPONSE_DETAIL], faults
    page = coord.response_page(hall.id)
    assert page["entities"] == [] and page["last"] == []
    # The next command starts it again.
    assert detail_ok(count_command(damage, _day(0), "a", "light.turn_on", 1.0, None, None))


# --------------------------------------------------- the other devices


async def _network(hass: HomeAssistant, monkeypatch, count: int):
    ids = [register_device(hass, f"d{n}", f"Device {n}")[0].id for n in range(count)]
    coord = await setup_coordinator(hass)
    monkeypatch.setattr(coord, "device_networks", lambda device_id: ["z2m"] if device_id in ids else [])
    return coord, ids


async def test_the_average_is_the_other_devices_share_of_this_ones_commands(hass: HomeAssistant, monkeypatch):
    coord, ids = await _network(hass, monkeypatch, 3)
    _failed(coord, ids[0], missed=20, slow=0, sent=40)
    _failed(coord, ids[1], missed=3, slow=1, sent=50)
    _failed(coord, ids[2], missed=0, slow=1, sent=50)
    others = coord.response_page(ids[0])["others"]
    # 5 of their 100 yesterday, so 2 of its 40; its own 20 are left out.
    assert others["expected"][-2] == 2.0
    assert (others["commands"][-2], others["failed"][-2]) == (100, 5)
    assert others["devices"] == 2
    assert others["network"] == "Zigbee2MQTT"


async def test_too_few_commands_draw_no_average(hass: HomeAssistant, monkeypatch):
    coord, ids = await _network(hass, monkeypatch, 2)
    _failed(coord, ids[0], missed=1, slow=0, sent=40)
    block = new_block(_day(0))
    block["days"] = [[_day(1), 400.0, 900.0, 9, 5, 0, 4]]
    coord.data[DATA_DEVICES][ids[1]][DEV_RESPONSE] = block
    assert set(coord.response_page(ids[0])["others"]["expected"]) == {None}


async def test_a_device_alone_on_its_network_has_no_average(hass: HomeAssistant, monkeypatch):
    coord, ids = await _network(hass, monkeypatch, 2)
    _failed(coord, ids[0], missed=1, slow=0)
    assert coord.response_page(ids[0])["others"] is None


# ------------------------------------------------------- the network


async def test_a_network_adds_its_devices_up_and_names_the_worst(hass: HomeAssistant, monkeypatch):
    coord, ids = await _network(hass, monkeypatch, 5)
    _failed(coord, ids[0], missed=2, slow=1, sent=300)
    _failed(coord, ids[1], missed=9, slow=4, sent=60)
    _failed(coord, ids[2], missed=1, slow=0, sent=2)  # half of its two: not a worst offender
    _failed(coord, ids[3], missed=0, slow=0, sent=40)
    card = coord.dashboard_network("z2m")["response"]
    assert card["measured"] == 4  # the fifth has had no command
    assert card["window"] == {"commands": 402 + 4 * 5 * 6, "slow": 5, "missed": 12}
    assert [(row["name"], row["missed"], row["slow"]) for row in card["worst"]] == [("Device 1", 9, 4), ("Device 0", 2, 1)]
    assert card["worst"][0]["day"] == _day(1)
    assert card["worst"][0]["at"] is None  # from before the list was kept
    assert card["missed"][-2:] == [12, 0]


async def test_a_network_whose_devices_take_no_commands_has_no_card(hass: HomeAssistant, monkeypatch):
    coord, _ids = await _network(hass, monkeypatch, 2)
    assert coord.dashboard_network("z2m")["response"] is None


async def test_with_response_times_off_there_is_no_card(hass: HomeAssistant, monkeypatch):
    coord, ids = await _network(hass, monkeypatch, 1)
    _failed(coord, ids[0], missed=5, slow=0)
    monkeypatch.setattr(coord, "response_enabled", lambda: False)
    assert coord.dashboard_network("z2m")["response"] is None
    assert coord.response_page(ids[0]) is None


async def test_a_fault_in_the_card_leaves_the_page(hass: HomeAssistant, monkeypatch):
    coord, ids = await _network(hass, monkeypatch, 1)
    _failed(coord, ids[0], missed=5, slow=0)

    def _broken(*_args):
        raise RuntimeError("no")

    monkeypatch.setattr(coord, "network_response", _broken)
    assert coord.dashboard_network("z2m")["response"] is None


@pytest.mark.parametrize("old", ["1970-01-01", "back"], ids=["a clock that was wrong", "used once a week"])
async def test_the_chart_is_the_last_thirty_days_and_today(hass: HomeAssistant, monkeypatch, old):
    """Thirty rows are kept, not thirty days: a device used once a week
    has rows from months ago, and a network's page would have drawn all
    of those days for it."""
    coord, ids = await _network(hass, monkeypatch, 2)
    block = _known(coord, ids[0])
    block["days"] = [[_day(200) if old == "back" else old, 400.0, 900.0, 6, 5, 0, 1], *block["days"]]
    page = coord.response_page(ids[0])
    assert page["first"] == _day(10) and len(page["commands"]) == len(page["usual"]) == 11
    whole = coord.network_response("z2m", [ids[0]])
    assert whole["first"] == _day(10) and len(whole["commands"]) == 11
    # Nothing in the last thirty days: the card opens without a chart.
    block["days"] = block["days"][:1]
    page = coord.response_page(ids[0])
    assert (page["first"], page["commands"], page["usual"]) == (None, [], [])
