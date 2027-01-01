# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_paths.py, Version: 0.33.14 (2026-12-31)

"""Each device's path to the coordinator, how strong each hop is, and
when its router changed (rules STACK-13, STACK-27, DEV-21)."""

from __future__ import annotations

import copy
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_mqtt_message, async_fire_time_changed

from custom_components.device_sentinel.const import DATA_NETWORK_PATHS, STACK_Z2M, STACK_ZHA
from custom_components.device_sentinel.network_paths import (
    HOME,
    UNIT_ZIGBEE,
    UNIT_ZWAVE,
    MapRefused,
    clean_network_paths,
    read_map,
    read_zha,
    strength_word,
    zwave_hops,
)

from .test_network_health_study import _house

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])

COORD, HALL, FAR, DOOR = "0x0001", "0x00bb", "0x00cc", "0x00dd"


def _node(address: str, short: int, kind: str, failed: list | None = None) -> dict:
    return {"ieeeAddr": address, "networkAddress": short, "type": kind, "friendlyName": address, "failed": failed or []}


NODES = [_node(COORD, 0, "Coordinator"), _node(HALL, 11, "Router"), _node(FAR, 12, "Router"), _node(DOOR, 13, "EndDevice")]
SHORT = {node["ieeeAddr"]: node["networkAddress"] for node in NODES}


def _link(node: str, router: str, lqi: int, relation: int = 2, kind: int = 1, home: bool = False, status: str = "ACTIVE") -> dict:
    """A row of `router`'s table: it hears `node`, and sends through it
    to the coordinator where `home`."""
    return {
        "source": {"ieeeAddr": node, "networkAddress": SHORT.get(node, 99)},
        "target": {"ieeeAddr": router, "networkAddress": SHORT.get(router, 99)},
        "deviceType": kind, "rxOnWhenIdle": 1, "relationship": relation, "depth": 1, "lqi": lqi, "linkquality": lqi,
        "routes": [{"destinationAddress": 0, "status": status, "nextHopAddress": SHORT.get(node, 99)}] if home else [],
    }


# The door sensor is the far router's, which sends through the hall light.
LINKS = [
    _link(HALL, COORD, 210), _link(COORD, HALL, 190, kind=0, home=True),
    _link(FAR, HALL, 90), _link(HALL, FAR, 60, home=True),
    _link(DOOR, FAR, 45, relation=1, kind=2),
]
MAP = {"nodes": NODES, "links": LINKS}


def _paths(links: list, nodes: list | None = None, routed: bool = True) -> dict:
    return read_map({"nodes": nodes or NODES, "links": links}, routed)[0].paths()


def test_a_sensors_path_goes_through_each_router_to_the_coordinator():
    # Each hop as the end nearer the coordinator hears the other.
    assert _paths(LINKS) == {
        HALL: [[HOME, 210]], FAR: [[HALL, 90], [HOME, 210]], DOOR: [[FAR, 45], [HALL, 90], [HOME, 210]],
    }


def test_a_hop_the_nearer_end_does_not_hear_is_read_the_other_way_round():
    assert _paths([_link(COORD, HALL, 190, kind=0, home=True)])[HALL] == [[HOME, 190]]


def test_a_router_with_no_route_of_its_own_sends_to_a_coordinator_it_hears():
    assert _paths([_link(HALL, COORD, 210)]) == {HALL: [[HOME, 210]]}
    # Not where the routes were not asked for: then it is not known.
    assert _paths([_link(HALL, COORD, 210)], routed=False) == {}


def test_an_old_router_that_still_lists_a_sensor_loses_to_the_stronger():
    assert _paths([*LINKS, _link(DOOR, HALL, 120, relation=1, kind=2)])[DOOR][0] == [HALL, 120]


@pytest.mark.parametrize(("links", "left"), [
    # A route given up on, a former child, and a router of another house.
    ([_link(HALL, FAR, 60, home=True, status="INACTIVE")], {}),
    ([_link(DOOR, FAR, 45, relation=4, kind=2)], {}),
    ([_link("0x9999", HALL, 200)], {}),
    # Two routers that send to each other: each path stops there.
    ([_link(HALL, FAR, 60, home=True), _link(FAR, HALL, 90, home=True)], {HALL: [[FAR, 60]], FAR: [[HALL, 90]]}),
    # A strength of 0 is not heard at all.
    ([_link(DOOR, FAR, 0, relation=1, kind=2)], {DOOR: [[FAR, None]]}),
], ids=["inactive", "former child", "another network", "a loop", "not heard"])
def test_what_does_not_make_a_path(links, left):
    assert _paths(links) == left


def test_a_neighbor_with_no_address_is_found_by_its_short_one():
    link = _link(DOOR, FAR, 45, relation=1, kind=2)
    link["source"]["ieeeAddr"] = "0x0000000000000000"
    assert _paths([link]) == {DOOR: [[FAR, 45]]}


@pytest.mark.parametrize("odd", [{}, [], None, 7, True])
def test_a_link_with_no_readable_address_is_passed_over(odd):
    """One damaged link costs itself, never the map."""
    broken = [_link(DOOR, FAR, 45, relation=1, kind=2) for _ in range(2)]
    broken[0]["source"]["ieeeAddr"] = odd
    broken[1]["target"]["ieeeAddr"] = odd
    nodes = [*NODES, {"ieeeAddr": odd, "type": odd, "networkAddress": odd}]
    good = _link(DOOR, FAR, 45, relation=1, kind=2)
    assert _paths([*broken, good], nodes) == {DOOR: [[FAR, 45]]}


@pytest.mark.parametrize("value", [
    None, [], {}, {"nodes": [], "links": []}, {"nodes": None, "links": []}, {"nodes": NODES[1:], "links": LINKS},
])
def test_an_answer_that_is_no_map_is_none(value):
    assert read_map(value, True) is None


def test_the_words_for_a_strength():
    assert [strength_word(value, UNIT_ZIGBEE) for value in (201, 200, 100, 1, None)] == ["strong", "medium", "weak", "weak", None]
    assert [strength_word(value, UNIT_ZWAVE) for value in (-60, -80, -95)] == ["strong", "medium", "weak"]


# ------------------------------------------------------------ the button


def _answer(hass: HomeAssistant, value: dict, retain: bool = False, **more) -> None:
    async_fire_mqtt_message(hass, "zigbee2mqtt/bridge/response/networkmap", json.dumps(
        {"data": {"type": "raw", "routes": True, "value": value}, "status": "ok", **more}), retain=retain)


async def _mapped(hass, freezer, options=None):
    """The hall light is the house's one device with a page; the study's
    names cover the rest."""
    house = await _house(hass, freezer, options)
    return house


def _sent(mqtt_mock) -> list:
    return [call.args for call in mqtt_mock.async_publish.call_args_list if "networkmap" in str(call.args[0])]


async def test_a_press_asks_zigbee2mqtt_once_and_the_answer_is_kept(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _mapped(hass, freezer)
    # The time a map is read is kept to the second, so it can stand a
    # little after now: the wait holds all the same.
    freezer.move_to(dt_util.utcnow().replace(microsecond=900_000))
    await house.coord.network_map_ask(STACK_Z2M)
    [(topic, payload, *_rest)] = _sent(mqtt_mock)
    asked = json.loads(payload)
    assert topic == "zigbee2mqtt/bridge/request/networkmap" and asked["type"] == "raw" and asked["routes"] is True
    assert house.coord.network_routes(STACK_Z2M)["asking"] is not None
    with pytest.raises(MapRefused, match="is reading"):
        await house.coord.network_map_ask(STACK_Z2M)
    _answer(hass, MAP, transaction=asked["transaction"])
    await hass.async_block_till_done()
    page = house.coord.network_routes(STACK_Z2M)
    assert page["asking"] is None and page["failed"] is None and page["read"] is not None and page["again"] is not None
    route = house.coord.device_route(house.hall.id)
    assert route["path"] == [{"device_id": None, "name": "the coordinator", "home": True, "strength": 210, "word": "strong"}]
    # None again for half an hour, then one.
    with pytest.raises(MapRefused, match="half an hour"):
        await house.coord.network_map_ask(STACK_Z2M)
    freezer.tick(timedelta(minutes=31))
    await house.coord.network_map_ask(STACK_Z2M)
    assert len(_sent(mqtt_mock)) == 2


async def test_nothing_is_asked_for_without_a_press(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _mapped(hass, freezer)
    for minute in range(120):
        house.coord._netstudy_tick(1000.0 + 60 * minute)
    house.coord.network_routes(STACK_Z2M)
    house.coord.device_route(house.hall.id)
    house.coord.netstudy_fold()
    await hass.async_block_till_done()
    assert _sent(mqtt_mock) == []


async def test_a_press_with_network_health_off_sends_nothing(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _mapped(hass, freezer, {"measure_network_health": False})
    with pytest.raises(MapRefused, match="switched off"):
        await house.coord.network_map_ask(STACK_Z2M)
    assert _sent(mqtt_mock) == []
    assert house.coord.network_routes(STACK_Z2M) is None and house.coord.device_route(house.hall.id) is None


async def test_a_map_loaded_in_zigbee2mqtt_itself_is_kept_too(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _mapped(hass, freezer)
    _answer(hass, MAP)
    await hass.async_block_till_done()
    assert house.coord.device_route(house.hall.id)["path"]
    # One for a person's screen is a drawing, and one kept on the broker is old.
    held = copy.deepcopy(house.coord.data[DATA_NETWORK_PATHS])
    async_fire_mqtt_message(hass, "zigbee2mqtt/bridge/response/networkmap", json.dumps(
        {"data": {"type": "graphviz", "routes": False, "value": "digraph G {}"}, "status": "ok"}))
    freezer.tick(timedelta(hours=1))
    _answer(hass, MAP, retain=True)
    await hass.async_block_till_done()
    assert house.coord.data[DATA_NETWORK_PATHS] == held


@pytest.mark.parametrize(("answer", "said"), [
    ({"status": "error", "error": "Failed"}, "could not read its network map"),
    ({"data": {"type": "raw", "routes": True, "value": {}}, "status": "ok"}, "could not read."),
    (None, "within 10 minutes"),
], ids=["an error", "no map", "nothing"])
async def test_a_map_that_does_not_come_says_why_and_can_be_asked_for_again(hass: HomeAssistant, mqtt_mock, freezer, answer, said):
    house = await _mapped(hass, freezer)
    await house.coord.network_map_ask(STACK_Z2M)
    ticket = json.loads(_sent(mqtt_mock)[0][1])["transaction"]
    if answer is None:
        freezer.tick(timedelta(minutes=10, seconds=5))
        async_fire_time_changed(hass, dt_util.utcnow())
    else:
        # Another's failure is not this one's.
        async_fire_mqtt_message(hass, "zigbee2mqtt/bridge/response/networkmap", json.dumps({**answer, "transaction": "x"}))
        await hass.async_block_till_done()
        assert house.coord.network_routes(STACK_Z2M)["asking"] is not None
        async_fire_mqtt_message(hass, "zigbee2mqtt/bridge/response/networkmap", json.dumps({**answer, "transaction": ticket}))
    await hass.async_block_till_done()
    page = house.coord.network_routes(STACK_Z2M)
    assert page["asking"] is None and said in page["failed"] and page["read"] is None
    await house.coord.network_map_ask(STACK_Z2M)
    assert house.coord.network_routes(STACK_Z2M)["failed"] is None


# ------------------------------------------------------ router changes


async def test_a_changed_router_is_kept_with_when_it_was_seen(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _mapped(hass, freezer)
    _answer(hass, MAP)
    await hass.async_block_till_done()
    first = dt_util.utcnow().replace(microsecond=0)
    freezer.tick(timedelta(days=2))
    moved = [_link(HALL, FAR, 70, home=False), _link(FAR, HALL, 80, home=True), _link(COORD, FAR, 150, kind=0, home=True),
             _link(DOOR, FAR, 45, relation=1, kind=2)]
    _answer(hass, {"nodes": NODES, "links": moved})
    await hass.async_block_till_done()
    route = house.coord.device_route(house.hall.id)
    assert [hop["strength"] for hop in route["path"]] == [70, 150]
    [change] = route["changes"]
    assert (change["from"]["name"], change["to"]["name"]) == ("the coordinator", "a device not in Home Assistant")
    assert abs((dt_util.parse_datetime(change["after"]) - first).total_seconds()) <= 1
    assert [row["device_id"] for row in house.coord.network_routes(STACK_Z2M)["changes"]] == [house.hall.id]
    # The sensor's own router is the same, so nothing changed for it, though its path did.
    assert house.coord.data[DATA_NETWORK_PATHS][STACK_Z2M]["devices"][DOOR]["changes"] == []


async def test_a_device_a_map_does_not_place_keeps_its_last_path_and_its_age(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _mapped(hass, freezer)
    _answer(hass, MAP)
    await hass.async_block_till_done()
    before = house.coord.device_route(house.hall.id)
    freezer.tick(timedelta(days=1))
    nodes = [NODES[0], _node(HALL, 11, "Router", ["lqi", "routingTable"]), *NODES[2:]]
    _answer(hass, {"nodes": nodes, "links": []})
    await hass.async_block_till_done()
    after = house.coord.device_route(house.hall.id)
    assert (after["at"], after["path"]) == (before["at"], before["path"])
    page = house.coord.network_routes(STACK_Z2M)
    assert page["unanswered"] == 1 and page["read"] != before["at"]


async def test_the_page_lists_the_weakest_and_who_connects_through_a_router(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    house = await _mapped(hass, freezer)
    names = {HALL: (house.hall.id, "Hall Light"), FAR: ("far", "Far Plug"), DOOR: ("door", "Door")}
    monkeypatch.setattr(house.coord, "_netstudy_devices", lambda key: names)
    monkeypatch.setattr(house.coord, "_device_name", lambda device_id: {v[0]: v[1] for v in names.values()}[device_id])
    _answer(hass, MAP)
    await hass.async_block_till_done()
    page = house.coord.network_routes(STACK_Z2M)
    assert [(row["name"], row["strength"], row["word"], row["weak_hop"]) for row in page["weakest"]] == [
        ("Door", 45, "weak", 0), ("Far Plug", 90, "weak", 0), ("Hall Light", 210, "strong", 0)]
    assert [(row["name"], row["devices"]) for row in page["routers"]] == [("Far Plug", 1), ("Hall Light", 1)]
    assert (page["placed"], page["devices"], page["direct"]) == (3, 3, 1)
    assert [(row["name"], row["strength"], row["word"]) for row in house.coord.device_route(house.hall.id)["through"]] == [("Far Plug", 90, "weak")]


# --------------------------------------------------- ZHA and Z-Wave JS


def _enum(name: str) -> SimpleNamespace:
    return SimpleNamespace(name=name)


def _zha(heard: float | None = None) -> SimpleNamespace:
    """What zigpy holds, in its own names: whether a device is a router is
    in its node descriptor, and the device itself has no such field
    (test_library_fields.py holds zigpy to these names)."""
    heard = dt_util.utcnow().timestamp() if heard is None else heard

    def device(ieee, nwk, router):
        return SimpleNamespace(ieee=ieee, nwk=nwk, node_desc=SimpleNamespace(is_router=router), relays=None, last_seen=heard)

    def hears(ieee, lqi, relation="Sibling", kind="Router"):
        return SimpleNamespace(ieee=ieee, nwk=SHORT[ieee], lqi=lqi, relationship=_enum(relation), device_type=_enum(kind))

    home = SimpleNamespace(DstNWK=0, NextHop=0, RouteStatus=_enum("Active"))
    through = SimpleNamespace(DstNWK=0, NextHop=11, RouteStatus=_enum("Active"))
    return SimpleNamespace(
        devices={COORD: device(COORD, 0, False), HALL: device(HALL, 11, True), FAR: device(FAR, 12, True), DOOR: device(DOOR, 13, False)},
        topology=SimpleNamespace(
            neighbors={COORD: [hears(HALL, 210)], HALL: [hears(FAR, 90)], FAR: [hears(DOOR, 45, "Child", "EndDevice")]},
            routes={HALL: [home], FAR: [through]},
        ),
        state=SimpleNamespace(counters={}),
    )


def test_zhas_tables_read_by_the_same_rule():
    assert read_zha(_zha(), dt_util.utcnow().timestamp())[0].paths() == _paths(LINKS)


@pytest.mark.parametrize("silent", [None, 86_401, 40 * 86_400])
def test_a_router_unplugged_for_a_day_has_no_route_and_no_devices(silent):
    """ZHA keeps the last table of a router that stopped answering, across
    restarts too. An unplugged plug that once heard the door sensor well
    is not its router."""
    now = dt_util.utcnow().timestamp()
    app = _zha(now)
    dead = "00:00:00:00:00:00:00:99"
    app.devices[dead] = SimpleNamespace(
        ieee=dead, nwk=99, node_desc=SimpleNamespace(is_router=True), relays=None, last_seen=None if silent is None else now - silent)
    app.topology.neighbors[dead] = [
        SimpleNamespace(ieee=DOOR, nwk=13, lqi=255, relationship=_enum("Child"), device_type=_enum("EndDevice")),
        SimpleNamespace(ieee=COORD, nwk=0, lqi=255, relationship=_enum("Parent"), device_type=_enum("Coordinator")),
    ]
    app.topology.routes[dead] = [SimpleNamespace(DstNWK=0, NextHop=0, RouteStatus=_enum("Active"))]
    assert read_zha(app, now)[0].paths() == _paths(LINKS)
    # Heard an hour ago, it is a router like another.
    app.devices[dead].last_seen = now - 3600
    paths = read_zha(app, now)[0].paths()
    assert paths[dead] == [[HOME, 255]] and paths[DOOR][0] == [dead, 255]


def test_a_gone_router_listed_as_a_child_has_no_route():
    """A live router's table can list the unplugged plug as its child."""
    now = dt_util.utcnow().timestamp()
    app = _zha(now)
    dead = "00:00:00:00:00:00:00:99"
    app.devices[dead] = SimpleNamespace(
        ieee=dead, nwk=99, node_desc=SimpleNamespace(is_router=True), relays=None, last_seen=now - 60 * 86_400)
    app.topology.neighbors[HALL].append(
        SimpleNamespace(ieee=dead, nwk=99, lqi=200, relationship=_enum("Child"), device_type=_enum("EndDevice")))
    assert read_zha(app, now)[0].paths() == _paths(LINKS)


def test_a_device_with_no_descriptor_yet_is_no_router():
    app = _zha()
    app.devices[HALL].node_desc = None
    assert HALL not in read_zha(app, dt_util.utcnow().timestamp())[0].routers


async def test_zha_is_read_once_for_each_scan_and_not_again_after_a_restart(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _mapped(hass, freezer)
    app = _zha()
    start = dt_util.utcnow().timestamp()
    house.coord._paths_read_zha(app, start)
    house.coord._paths_read_zha(app, start + 60)
    record = house.coord.data[DATA_NETWORK_PATHS][STACK_ZHA]
    assert record["read"] == round(start)
    # A new scan is a new list, with the same rows or others.
    app.topology.neighbors[FAR] = list(app.topology.neighbors[FAR])
    house.coord._paths_read_zha(app, start + 14400)
    assert record["read"] == round(start + 14400)
    house.coord._paths_clear()
    house.coord._paths_read_zha(_zha(), start + 20000)
    assert record["read"] == round(start + 14400)


async def test_a_router_unplugged_for_a_day_leaves_the_page(hass: HomeAssistant, mqtt_mock, freezer):
    """The hall plug is unplugged. For a day its last route stays, as ZHA
    may only have missed it; then it goes, and with it the route of each
    device that has found no other. The door sensor has a new router, and
    that change is told."""
    house = await _mapped(hass, freezer)
    start = dt_util.utcnow().timestamp()
    app = _zha(start)
    house.coord._paths_read_zha(app, start)
    held = house.coord.data[DATA_NETWORK_PATHS][STACK_ZHA]["devices"]
    assert set(held) == {HALL, FAR, DOOR} and held[DOOR]["hops"][-1][0] == HOME

    def scan(now):
        app.topology.neighbors[COORD] = list(app.topology.neighbors[COORD])
        app.devices[DOOR].last_seen = now
        house.coord._paths_read_zha(app, now)

    scan(start + 20 * 3600)
    assert set(held) == {HALL, FAR, DOOR}
    app.topology.neighbors[COORD] = [SimpleNamespace(
        ieee=DOOR, nwk=13, lqi=150, relationship=_enum("Child"), device_type=_enum("EndDevice"))]
    scan(start + 25 * 3600)
    assert set(held) == {DOOR} and held[DOOR]["hops"] == [[HOME, 150]]
    assert [change[2:] for change in held[DOOR]["changes"]] == [[FAR, HOME]]
    # Plugged in again and heard, it is back at the next reading.
    app.devices[HALL].last_seen = app.devices[FAR].last_seen = start + 26 * 3600
    app.topology.neighbors[COORD] = _zha(start).topology.neighbors[COORD]
    scan(start + 26 * 3600)
    assert {HALL, FAR} <= set(held)


async def test_wrong_routes_an_older_release_kept_are_let_go(hass: HomeAssistant, mqtt_mock, freezer):
    """A route kept through a plug that was unplugged weeks ago goes once
    ZHA has scanned, also where the device has no other route now."""
    house = await _mapped(hass, freezer)
    now = dt_util.utcnow().timestamp()
    app = _zha(now)
    dead = "00:00:00:00:00:00:00:99"
    app.devices[dead] = SimpleNamespace(
        ieee=dead, nwk=99, node_desc=SimpleNamespace(is_router=True), relays=None, last_seen=now - 60 * 86_400)
    house.coord.data.setdefault(DATA_NETWORK_PATHS, {})[STACK_ZHA] = {"read": round(now) - 60, "unanswered": 0, "devices": {
        "00:00:00:00:00:00:00:88": {"at": round(now) - 60, "hops": [[dead, 255]], "changes": []},
    }}
    house.coord._paths_read_zha(app, now)
    app.topology.neighbors[FAR] = list(app.topology.neighbors[FAR])
    house.coord._paths_read_zha(app, now + 4 * 3600)
    assert set(house.coord.data[DATA_NETWORK_PATHS][STACK_ZHA]["devices"]) == {HALL, FAR, DOOR}


async def test_two_days_without_power_lose_no_route(hass: HomeAssistant, mqtt_mock, freezer):
    """Home Assistant and the house were off for two days. At the start no
    router has been heard since, and the routes and their changes stay."""
    house = await _mapped(hass, freezer)
    off = dt_util.utcnow().timestamp()
    house.coord._paths_read_zha(_zha(off), off)
    held = house.coord.data[DATA_NETWORK_PATHS][STACK_ZHA]["devices"]
    held[DOOR]["changes"].append([round(off), round(off) - 60, HALL, FAR])
    before = json.dumps(held)
    house.coord._paths_clear()
    house.coord._paths_read_zha(_zha(off), off + 2 * 86_400)
    assert json.dumps(house.coord.data[DATA_NETWORK_PATHS][STACK_ZHA]["devices"]) == before


async def test_the_coordinators_own_device_is_not_one_with_a_route_to_find(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    # ZHA and Z-Wave JS list the coordinator with their devices, which are
    # registered as connected through it: "3 of its 4 devices" on a house
    # whose three devices all had one.
    house = await _mapped(hass, freezer)
    registry = dr.async_get(hass)
    entry = MockConfigEntry(domain="zha", title="ZHA")
    entry.add_to_hass(hass)
    stick = registry.async_get_or_create(config_entry_id=entry.entry_id, identifiers={("zha", COORD)}, name="Stick")
    nodes = {COORD: (stick.id, "Stick")}
    for node in (HALL, FAR, DOOR, "new"):
        device = registry.async_get_or_create(config_entry_id=entry.entry_id, identifiers={("zha", node)}, name=node)
        registry.async_update_device(device.id, via_device_id=stick.id)
        nodes[node] = (device.id, node)
    monkeypatch.setattr(house.coord, "_netstudy_devices", lambda key: nodes)
    house.coord._paths_read_zha(_zha(), dt_util.utcnow().timestamp())
    page = house.coord.network_routes(STACK_ZHA)
    assert (page["placed"], page["devices"]) == (3, 4)
    del nodes["new"]
    page = house.coord.network_routes(STACK_ZHA)
    assert (page["placed"], page["devices"]) == (3, 3)
    # One with a route of its own is a device, whatever hangs from it.
    registry.async_update_device(nodes[DOOR][0], via_device_id=nodes[HALL][0])
    page = house.coord.network_routes(STACK_ZHA)
    assert (page["placed"], page["devices"]) == (3, 3)


def test_a_zwave_route_reads_from_the_device_to_the_controller():
    route = {"repeaters": [5, 9], "repeaterRSSI": [-70, -91], "rssi": -62, "protocolDataRate": 3}
    # The controller heard 5, 5 heard 9, and 9 heard the device.
    assert zwave_hops(route) == [["9", -91], ["5", -70], [HOME, -62]]
    assert zwave_hops({"repeaters": [], "rssi": 127}) == [[HOME, None]]
    assert zwave_hops({"repeaters": ["x"]}) is None and zwave_hops(None) is None


# ------------------------------------------------------------ the store


@pytest.mark.parametrize("damaged", [
    None, [], 5, {"z2m": 5}, {5: {}}, {"z2m": {"devices": []}}, {"z2m": {"devices": {HALL: {"at": "x", "hops": [[HOME, 1]]}}}},
    {"z2m": {"read": float("nan"), "devices": {HALL: {"at": 1_798_000_000, "hops": [[HOME, "x"], 5, [1, 2]], "changes": [[1], None]}}}},
])
def test_damaged_paths_are_read_with_care(damaged):
    found = clean_network_paths(damaged)
    json.dumps(found, allow_nan=False)
    for part in found.values():
        for row in part["devices"].values():
            assert row["hops"] and row["changes"] == []


async def test_the_paths_outlive_a_restart_and_go_when_it_is_switched_off(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    house = await _mapped(hass, freezer)
    _answer(hass, MAP)
    await hass.async_block_till_done()
    stored = json.loads(json.dumps(house.coord.data[DATA_NETWORK_PATHS]))
    assert clean_network_paths(stored) == stored
    # The download names each device, never its address.
    text = json.dumps(house.coord.netstudy_download())
    assert "the coordinator" in text and HALL not in text and FAR not in text
    monkeypatch.setattr(type(house.coord), "network_health_on", lambda self: False)
    house.coord.netstudy_fold()
    assert DATA_NETWORK_PATHS not in house.coord.data
    assert house.coord.device_route(house.hall.id) is None


async def test_the_dashboards_button_is_an_admins_and_says_why_when_refused(
    hass: HomeAssistant, mqtt_mock, freezer, hass_ws_client, hass_read_only_access_token
):
    await _mapped(hass, freezer)
    ask = {"type": "device_sentinel/network_map", "key": STACK_Z2M}
    reader = await hass_ws_client(hass, hass_read_only_access_token)
    await reader.send_json_auto_id(ask)
    assert (await reader.receive_json())["error"]["code"] == "unauthorized"
    assert _sent(mqtt_mock) == []

    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id(ask)
    reply = await admin.receive_json()
    assert reply["success"] and reply["result"]["asking"] is not None
    for key, why in ((STACK_Z2M, "is reading its network map"), ("zha", "switched off"), ("no such network", "switched off")):
        await admin.send_json_auto_id({**ask, "key": key})
        error = (await admin.receive_json())["error"]
        assert error["code"] == "refused" and why in error["message"]
    assert len(_sent(mqtt_mock)) == 1


async def test_a_request_the_broker_does_not_take_can_be_made_again(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _mapped(hass, freezer)
    mqtt_mock.async_publish.side_effect = HomeAssistantError("not connected")
    with pytest.raises(MapRefused, match="not connected to the MQTT broker"):
        await house.coord.network_map_ask(STACK_Z2M)
    assert house.coord.network_routes(STACK_Z2M)["asking"] is None
    mqtt_mock.async_publish.side_effect = None
    await house.coord.network_map_ask(STACK_Z2M)
    assert house.coord.network_routes(STACK_Z2M)["asking"] is not None
