# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_zwave_events.py, Version: 0.33.14 (2026-12-31)

"""What happens on a Z-Wave network, as Z-Wave JS says it (rule STACK-32)."""

from __future__ import annotations

import json
import random
import time
from types import SimpleNamespace

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import DATA_NETWORK_HOURS, DATA_NETWORK_STUDY
from custom_components.device_sentinel.network_hours import clean_network_hours
from custom_components.device_sentinel.network_zwave import DEVICE_EVENTS_MOST
from custom_components.device_sentinel.study_network import clean_network_study

from .test_network_health_study import _house

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])

ALIVE, DEAD, ASLEEP, UNKNOWN = 4, 3, 1, 0


class Source:
    """An object of the Z-Wave library that says what happens to it."""

    def __init__(self, **has) -> None:
        self.__dict__.update(has)
        self.heard: dict[str, list] = {}

    def on(self, event, handler):
        self.heard.setdefault(event, []).append(handler)
        return lambda: self.heard[event].remove(handler)

    def say(self, event, **data) -> None:
        for handler in list(self.heard.get(event, [])):
            handler({"event": event, **data})

    @property
    def listeners(self) -> int:
        return sum(len(each) for each in self.heard.values())


def _node(number: int, status: int = ALIVE, **stats) -> Source:
    return Source(node_id=number, is_controller_node=number == 1, status=status, statistics=SimpleNamespace(
        commands_tx=stats.get("sent", 10), commands_rx=5, commands_dropped_tx=0, commands_dropped_rx=0, timeout_response=0, rtt=30.0,
        lwr=SimpleNamespace(data=stats.get("route") or {"protocolDataRate": 3, "repeaters": []})))


def _network(hass: HomeAssistant, *nodes: Source, status: int = 0) -> Source:
    controller = Source(status=status, statistics=None, nodes={node.node_id: node for node in (_node(1), *nodes)})
    hass.config_entries.async_entries("zwave_js")[0].runtime_data = SimpleNamespace(
        client=SimpleNamespace(driver=SimpleNamespace(controller=controller)))
    return controller


async def _zwave(hass: HomeAssistant, freezer, *nodes: Source, status: int = 0):
    # Ten past an hour, so that no test runs over the end of one.
    freezer.move_to("2026-12-20 20:10:00+00:00")
    house = await _house(hass, freezer)
    house.zwave = _network(hass, *nodes, status=status)
    return house


def _tick(house, freezer, seconds: float = 60) -> None:
    freezer.tick(seconds)
    house.coord._netstudy_tick(time.time())


def _page(house) -> list[dict]:
    return house.coord.network_zwave("zwave_js")["latest"]


def _part(house) -> dict:
    return house.coord.netstudy_download()["networks"]["zwave_js"]


async def test_a_device_dead_for_a_second_is_seen(hass: HomeAssistant, mqtt_mock, freezer):
    dimmer = _node(12)
    house = await _zwave(hass, freezer, dimmer)
    _tick(house, freezer)
    assert _page(house) == []
    for lasted in (1.2, 45):
        dimmer.say("dead")
        freezer.tick(lasted)
        dimmer.say("alive")
        freezer.tick(600)
    [row] = _page(house)
    assert (row["name"], row["what"], row["times"], row["lasted"], row["now"]) == ("Den Dimmer", "went_dead", 2, [1.2, 45.0], False)
    assert row["device_id"] and row["since"] < row["at"]
    part = _part(house)
    assert [(one["what"], one["why"]) for one in part["events"]] == [("went_dead", ""), ("came_back", "1.2"), ("went_dead", ""), ("came_back", "45.0")]
    [day] = next(one for one in part["devices"] if one["name"] == "Den Dimmer")["days"].values()
    assert (day["went_dead"], day["came_back"]) == (2, 2)
    # By the hour, for as long as the history.
    [hour] = part["kept_hours"]["seen"].values()
    assert hour == [{"device_id": row["device_id"], "name": "Den Dimmer", "came_back": 2, "went_dead": 2}]


async def test_a_device_still_dead_says_so(hass: HomeAssistant, mqtt_mock, freezer):
    dimmer = _node(12)
    house = await _zwave(hass, freezer, dimmer)
    _tick(house, freezer)
    dimmer.say("dead")
    dimmer.status = DEAD
    for _ in range(3):
        _tick(house, freezer)
    [row] = _page(house)
    assert (row["times"], row["lasted"], row["now"]) == (1, [], True)
    assert [one["name"] for one in _part(house)["dead_now"]] == ["Den Dimmer"]


async def test_a_spare_that_was_dead_before_is_no_event(hass: HomeAssistant, mqtt_mock, freezer):
    """Nor when Z-Wave JS restarts and calls it dead again."""
    spare = _node(12, DEAD)
    house = await _zwave(hass, freezer, spare)
    _tick(house, freezer)
    spare.say("dead")
    house.zwave = _network(hass, again := _node(12, UNKNOWN))
    _tick(house, freezer)
    again.say("dead")
    assert _page(house) == [] and spare.listeners == 0 and _part(house)["dead_now"][0]["since"] is None
    # Plugged in at last: it came back, for a time nobody knows.
    again.say("alive")
    [row] = _page(house)
    assert (row["times"], row["lasted"], row["now"]) == (0, [], False)


async def test_what_was_missed_while_nobody_listened(hass: HomeAssistant, mqtt_mock, freezer):
    """Dead, and later back, without a word heard: the next look says it."""
    dimmer, sensor = _node(12), _node(20, ASLEEP)
    house = await _zwave(hass, freezer, dimmer, sensor)
    _tick(house, freezer)
    house.zwave = _network(hass, _node(12, DEAD), _node(20, ASLEEP))
    _tick(house, freezer)
    house.zwave = _network(hass, _node(12, ALIVE), _node(20, ASLEEP))
    _tick(house, freezer, 120)
    [row] = _page(house)
    assert (row["name"], row["times"], row["lasted"]) == ("Den Dimmer", 1, [120.0, 120.0])


async def test_the_controllers_trouble(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _zwave(hass, freezer, _node(12))
    _tick(house, freezer)
    controller = house.zwave
    controller.say("status changed", status=1)
    freezer.tick(8)
    controller.say("status changed", status=2)
    freezer.tick(30)
    controller.say("status changed", status=0)
    for odd in (7, None, True, "ready"):
        controller.say("status changed", status=odd)
    jammed, silent = _page(house)
    assert (silent["what"], silent["name"], silent["lasted"], silent["now"]) == ("controller_unresponsive", "the controller", [8.0, 8.0], False)
    assert (jammed["what"], jammed["times"], jammed["lasted"]) == ("controller_jammed", 1, [30.0, 30.0])
    # In trouble when Home Assistant starts: told once, and still is.
    house.zwave.status = 1
    _tick(house, freezer)
    _tick(house, freezer)
    row = _page(house)[0]
    assert (row["what"], row["times"], row["now"]) == ("controller_unresponsive", 2, True)
    assert _part(house)["controller_trouble"]["what"] == "controller_unresponsive"


async def test_what_is_done_to_the_network(hass: HomeAssistant, mqtt_mock, freezer):
    dimmer = _node(12)
    house = await _zwave(hass, freezer, dimmer)
    _tick(house, freezer)
    dimmer.say("interview failed", args={"isFinal": False, "errorMessage": "x"})
    assert _page(house) == []
    dimmer.say("interview failed", args={"isFinal": True, "errorMessage": "x"})
    house.zwave.say("rebuild routes done", result={})
    house.zwave.say("node added", node=_node(33))
    # Home Assistant takes the device away before the word is read.
    gone = next(one for one in _page(house) if one["name"] == "Den Dimmer")["device_id"]
    dr.async_get(hass).async_remove_device(gone)
    house.zwave.say("node removed", node=dimmer, reason=0)
    house.zwave.say("node removed", node=None)
    assert [(one["what"], one["name"], one["device_id"]) for one in _page(house)] == [
        ("device_removed", "Den Dimmer", None), ("device_added", "a device no longer here", None),
        ("routes_rebuilt", "the controller", None), ("interviews_failed", "Den Dimmer", None)], "its name is kept"


async def test_where_a_message_failed_on_its_way(hass: HomeAssistant, mqtt_mock, freezer):
    def route(pair, sent):
        return _node(12, sent=sent, route={"protocolDataRate": 2, "repeaters": [20], **({"routeFailedBetween": pair} if pair else {})})

    house = await _zwave(hass, freezer, route([1, 20], 10))
    _tick(house, freezer)
    assert _page(house) == [], "the first look can be of a message counted before"
    for pair, sent in (([1, 20], 10), ([1, 20], 11), ([1, 20], 12), (None, 13), ([20, 12], 14), ("x", 15), ([1], 16), ([True, 2], 17)):
        house.zwave = _network(hass, route(pair, sent))
        _tick(house, freezer)
    rows = _page(house)
    assert [([one["name"] for one in row["between"]], row["times"]) for row in rows] == [(["Garage Door", "Den Dimmer"], 1), ([rows[1]["between"][0]["name"], "Garage Door"], 1)]
    part = _part(house)
    assert sum(hour.get("route_failed", 0) for hour in part["hours"].values()) == 3
    assert [(one["name"], one["kbps"]) for one in part["speeds_kbps"]] == [("Den Dimmer", 40)]


async def test_the_hours_are_kept_with_the_history(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _zwave(hass, freezer, dimmer := _node(12, sent=10))
    _tick(house, freezer)
    house.zwave.say("status changed", status=2)
    dimmer.say("dead")
    house.zwave = _network(hass, _node(12, sent=14))
    _tick(house, freezer)
    house.coord.netstudy_fold()
    freezer.tick(20 * 86400)
    house.coord.netstudy_fold()
    part = _part(house)
    assert part["hours"] == {} and part["events"] == []
    [(hour, row)] = part["kept_hours"]["hours"].items()
    named = dict(zip(part["kept_hours"]["columns"], row))
    assert (named["commands_sent"], named["controller_jammed"]) == (4, 1)
    assert list(part["kept_hours"]["seen"]) == [hour]
    assert house.coord.data[DATA_NETWORK_HOURS]["zwave_js"]["hours"] == {}


async def test_one_device_does_not_push_the_others_out(hass: HomeAssistant, mqtt_mock, freezer):
    dimmer, sensor = _node(12), _node(20)
    house = await _zwave(hass, freezer, dimmer, sensor)
    _tick(house, freezer)
    sensor.say("dead")
    for _ in range(1200):
        dimmer.say("dead")
        freezer.tick(2)
        dimmer.say("alive")
    rows = {row["name"]: row for row in _page(house)}
    assert set(rows) == {"Den Dimmer", "Garage Door"}
    assert len(_part(house)["events"]) == DEVICE_EVENTS_MOST + 1
    [day] = next(one for one in _part(house)["devices"] if one["name"] == "Den Dimmer")["days"].values()
    assert day["went_dead"] == 1200


async def test_switched_off_nothing_is_listened_to(hass: HomeAssistant, mqtt_mock, freezer):
    dimmer = _node(12)
    house = await _zwave(hass, freezer, dimmer)
    _tick(house, freezer)
    assert dimmer.listeners == 3 and house.zwave.listeners == 4
    _tick(house, freezer)
    assert dimmer.listeners == 3, "once each"
    house.coord._netstudy_clear()
    assert dimmer.listeners == 0 and house.zwave.listeners == 0


async def test_a_library_that_behaves_oddly_costs_only_what_it_breaks(hass: HomeAssistant, mqtt_mock, freezer):
    class Broken(Source):
        def on(self, event, handler):
            if event == "dead":
                raise RuntimeError("moved")
            super().on(event, handler)

    odd = Broken(node_id=12, is_controller_node=False, status=ALIVE, statistics=None)
    house = await _zwave(hass, freezer, odd, Source(node_id=20, is_controller_node=False))
    _tick(house, freezer)
    odd.status = DEAD
    _tick(house, freezer)
    assert [row["name"] for row in _page(house)] == ["Den Dimmer"], "the look once a minute sees it"
    house.zwave.heard["status changed"][0]("not a message")
    house.coord._netstudy_clear()


@pytest.mark.parametrize("damaged", [
    {"dead": []}, {"dead": {"12": "x", "13": True, "14": -5}}, {"trouble": ["x", 1]}, {"trouble": ["controller_jammed", None]},
    {"trouble": [None, 1_798_000_000]}, {"gone": {"12": 5, "13": "x" * 900}}, {"heard": "x"}, {"events": [[1_798_000_000, "came_back", "12", "x"], [1_798_000_000, "controller_ready", "the controller", ""], [1_798_000_000, "route_failed", "12", ">>"]]}])
async def test_a_damaged_record_is_read_with_care(hass: HomeAssistant, mqtt_mock, freezer, damaged):
    dimmer = _node(12)
    house = await _zwave(hass, freezer, dimmer)
    house.coord.data[DATA_NETWORK_STUDY] = {"zwave_js": {"heard": 1_798_000_000, **damaged}}
    _tick(house, freezer)
    dimmer.say("dead")
    dimmer.say("alive")
    json.dumps([_part(house), house.coord.network_zwave("zwave_js")], allow_nan=False)
    assert _page(house)[0]["what"] == "went_dead"


async def test_a_restart_goes_on_from_what_was_known(hass: HomeAssistant, mqtt_mock, freezer):
    dimmer = _node(12)
    house = await _zwave(hass, freezer, dimmer)
    _tick(house, freezer)
    dimmer.say("dead")
    house.coord._netstudy_clear()
    house.coord.data[DATA_NETWORK_STUDY] = clean_network_study(json.loads(json.dumps(house.coord.data[DATA_NETWORK_STUDY])))
    house.zwave = _network(hass, _node(12, ALIVE))
    _tick(house, freezer, 240)
    [row] = _page(house)
    assert (row["times"], row["lasted"], row["now"]) == (1, [240.0, 240.0], False)


async def test_the_page_has_it_only_for_zwave_and_only_while_it_is_on(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _zwave(hass, freezer, _node(12))
    assert house.coord.network_zwave("zwave_js") is None, "before the first look"
    _tick(house, freezer)
    assert house.coord.dashboard_network("zwave_js")["zwave"]["latest"] == []
    assert house.coord.network_zwave("z2m") is None and house.coord.network_zwave("zha") is None
    hass.config_entries.async_update_entry(house.coord.entry, options={**house.coord.entry.options, "measure_network_health": False})
    await hass.async_block_till_done()
    assert house.coord.network_zwave("zwave_js") is None


async def test_two_networks_are_each_listened_to(hass: HomeAssistant, mqtt_mock, freezer):
    """One number on two networks is two devices."""
    house = await _zwave(hass, freezer, upstairs := _node(12))
    _tick(house, freezer)
    first = hass.config_entries.async_entries("zwave_js")[0]
    second = MockConfigEntry(domain="zwave_js", title="Shed", state=ConfigEntryState.LOADED, data=dict(first.data))
    second.add_to_hass(hass)
    shed = _node(12)
    second.runtime_data = SimpleNamespace(client=SimpleNamespace(driver=SimpleNamespace(
        controller=Source(status=0, statistics=None, nodes={12: shed}))))
    _tick(house, freezer)
    shed.say("dead")
    assert upstairs.listeners == 3 and shed.listeners == 3
    counts = [len(part["events"]) for key, part in house.coord.netstudy_download()["networks"].items() if key.startswith("zwave_js")]
    assert sorted(counts) == [0, 0, 1], "the network's old name, and each by its own"


@pytest.mark.parametrize("seed", range(6))
async def test_whatever_happens_each_dead_device_is_known(hass: HomeAssistant, mqtt_mock, freezer, seed):
    """Devices dead and back, Z-Wave JS and Home Assistant restarting, in
    any order: who is dead now, and how often each went, stay right."""
    draw = random.Random(seed)
    status = {number: draw.choice([ALIVE, DEAD, ASLEEP, UNKNOWN]) for number in (12, 20, 33)}
    house = await _zwave(hass, freezer, *[_node(number, one) for number, one in status.items()])
    _tick(house, freezer)
    dead, went = {number for number, one in status.items() if one == DEAD}, dict.fromkeys(status, 0)
    data = house.coord.data
    for _ in range(120):
        freezer.tick(draw.choice([0.2, 3, 30, 400]))
        number, chance = draw.choice(list(status)), draw.random()
        node = house.zwave.nodes[number]
        if chance < 0.4:
            node.status = DEAD
            node.say("dead")
            went[number] += number not in dead
            dead.add(number)
        elif chance < 0.8:
            node.status = ALIVE
            node.say("alive")
            dead.discard(number)
        elif chance < 0.88:
            house.zwave = _network(hass, *[_node(each, UNKNOWN) for each in status])
        elif chance < 0.96:
            house.coord._netstudy_clear()
            data[DATA_NETWORK_STUDY] = clean_network_study(json.loads(json.dumps(data[DATA_NETWORK_STUDY])))
            data[DATA_NETWORK_HOURS] = clean_network_hours(json.loads(json.dumps(data.get(DATA_NETWORK_HOURS) or {})))
        house.coord._netstudy_tick(time.time())
    assert set(data[DATA_NETWORK_STUDY]["zwave_js"]["dead"]) == {str(number) for number in dead}
    seen = data[DATA_NETWORK_HOURS]["zwave_js"]["seen"].values()
    assert {number: sum(row.get(str(number), [0, 0])[1] for row in seen) for number in status} == went
