# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_thread_study.py, Version: 0.33.15 (2027-01-01)

"""The Thread study (rule STACK-25).

A house with a Thread router (node 5), a sleepy child of it (node 6),
a child whose parent is a border router outside the fabric (node 7)
and a Wi-Fi plug (node 8). Values arrive as the server sends them:
an update naming one node and one value. Nothing may be read from a
device or sent to one, and no Thread address reaches the download.
"""

from __future__ import annotations

import base64
import json
from datetime import timedelta
from types import SimpleNamespace

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    CONF_STUDY_HARDWARE,
    DATA_THREAD_STUDY,
    STUDIABLE,
    THREAD_STUDY_PATHS,
)
from custom_components.device_sentinel.study_stacks import matter_study
from custom_components.device_sentinel.study_thread import clean_thread_study, parent_of, short_address

from tests.helpers import setup_coordinator

FABRIC = "00000000000000AB"
EXT = {5: 0x1122334455667705, 6: 0x1122334455667706, 7: 0x1122334455667707}
SHORT = {5: 0x0400, 6: 0x0401, 7: 0x0801}


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _interfaces(number: int) -> list:
    mesh_local = bytes.fromhex("fd00db8000000000") + bytes.fromhex("000000fffe00") + SHORT[number].to_bytes(2, "big")
    return [{"0": "thread", "7": 4, "4": _b64(EXT[number].to_bytes(8, "big")), "6": [_b64(mesh_local)]}]


def _thread_node(number: int, role: int, neighbours: list, reboots: int = 3) -> dict:
    return {
        "0/53/1": role, "0/53/7": neighbours, "0/53/8": [], "0/51/0": _interfaces(number),
        "0/53/14": 1, "0/53/19": 0, "0/53/21": 2, "0/51/1": reboots, "0/51/2": 3600, "0/51/4": 1,
    }


def _nodes() -> dict[int, dict]:
    return {
        5: _thread_node(5, 5, [{"0": EXT[6], "2": SHORT[6], "5": 2, "6": -75, "7": -76, "13": True}]),
        6: _thread_node(6, 2, [{"0": EXT[5], "2": SHORT[5], "5": 3, "6": -21, "7": -62}]),
        7: _thread_node(7, 3, [{"0": 0x99, "2": 0x0800, "5": 1, "6": -88, "7": -89}]),
        8: {"0/54/4": -55},
    }


class _Client:
    """Home Assistant's Matter client, as far as the study may use it.
    Anything else the study asks for is noted, and the test fails."""

    def __init__(self, tables):
        self.server_info = SimpleNamespace(schema_version=14, sdk_version="1.6.1")
        self.tables = tables
        self.listeners: dict[tuple, list] = {}
        self.asked: list[str] = []

    def _node(self, number):
        return SimpleNamespace(node_id=number, available=True, is_bridge_device=False,
                               node_data=SimpleNamespace(attributes=self.tables[number]))

    def get_nodes(self):
        return [self._node(n) for n in self.tables]

    def get_node(self, number):
        return self._node(number)

    def subscribe_events(self, callback, event_filter=None, node_filter=None, attr_path_filter=None):
        key = (node_filter, attr_path_filter)
        self.listeners.setdefault(key, []).append(callback)

        def unsub():
            self.listeners[key].remove(callback)

        return unsub

    def send(self, number, path, value):
        """The server's attribute_updated for one value of one node."""
        self.tables[number][path] = value
        for callback in list(self.listeners.get((number, path), [])):
            callback(SimpleNamespace(value="attribute_updated"), value)

    async def get_network_topology(self, refresh=False):
        self.asked.append(f"get_network_topology refresh={refresh}")
        return {"nodes": [], "connections": []}

    def __getattr__(self, name):
        self.__dict__.setdefault("asked", []).append(name)
        raise AttributeError(name)


def _house(hass, client):
    entry = MockConfigEntry(domain="matter", title="Matter")
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    entry.runtime_data = SimpleNamespace(adapter=SimpleNamespace(matter_client=client))
    registry = dr.async_get(hass)
    return {
        number: registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("matter", f"deviceid_{FABRIC}-{number:016X}-MatterNodeDevice")},
            name=f"Node {number}",
        ).id
        for number in client.tables
    }


async def _studied(hass, client=None):
    client = client or _Client(_nodes())
    devices = _house(hass, client)
    coord = await setup_coordinator(hass, {CONF_STUDY_HARDWARE: [STUDIABLE["matter"]]})
    coord._thread_study_clear()
    coord._thread_study_tick(dt_util.utcnow().timestamp())
    return coord, client, devices


async def test_each_value_of_each_thread_node_is_listened_to(hass: HomeAssistant):
    _coord, client, _devices = await _studied(hass)
    heard = {node for node, _path in client.listeners}
    assert heard == {5, 6, 7}, "the Wi-Fi plug is not a Thread node"
    assert {path for node, path in client.listeners if node == 6} == set(THREAD_STUDY_PATHS)
    _coord._thread_study_tick(dt_util.utcnow().timestamp() + 60)
    assert all(len(found) == 1 for found in client.listeners.values()), "listened to once"


async def test_an_update_is_counted_on_its_day_and_dated(hass: HomeAssistant):
    coord, client, _devices = await _studied(hass)
    client.send(6, "0/53/7", [{"0": EXT[5], "2": SHORT[5], "5": 2, "6": -70}])
    client.send(6, "0/53/7", [{"0": EXT[5], "2": SHORT[5], "5": 3, "6": -66}])
    client.send(5, "0/51/2", 7200)
    out = coord.thread_study_download()
    today = dt_util.as_local(dt_util.utcnow()).date().isoformat()
    assert out["arrivals"][today]["6"]["neighbors"] == {"events": 2}
    assert out["arrivals"][today]["5"]["uptime"] == {"events": 1}
    rows = {row["node_id"]: row for row in out["nodes"]}
    assert isinstance(rows[6]["age_s"]["neighbors"], int) and rows[6]["age_s"]["neighbors"] <= 1
    assert rows[6]["age_s"]["role"] == "before listening"
    assert out["server"] == {"sdk_version": "1.6.1", "schema": 14}
    assert out["listening"] is True


async def test_a_change_with_no_update_is_counted_apart(hass: HomeAssistant):
    """As when the server rebuilds a node that came back."""
    coord, client, _devices = await _studied(hass)
    client.tables[5]["0/53/1"] = 6
    coord._thread_study_tick(dt_util.utcnow().timestamp() + 60)
    coord._thread_study_tick(dt_util.utcnow().timestamp() + 120)
    today = dt_util.as_local(dt_util.utcnow()).date().isoformat()
    assert coord.thread_study_download()["arrivals"][today]["5"]["role"] == {"unannounced": 1}


async def test_a_restart_is_kept_with_its_reason_and_its_neighbours(hass: HomeAssistant):
    coord, client, devices = await _studied(hass)
    client.tables[5]["0/51/4"] = 2
    client.send(5, "0/51/1", 4)
    # Node 7 restarts too, seen only at the next minute (no update).
    client.tables[7]["0/51/1"] = 5
    client.tables[7]["0/51/4"] = 1
    coord._thread_study_tick(dt_util.utcnow().timestamp() + 60)
    restarts = coord.thread_study_download()["restarts"]
    assert [(r["node_id"], r["boot_reason"], r["heard_by"], r["restarts"]) for r in restarts] == [
        (5, "brown_out", "event", 1), (7, "power_on", "tick", 2),
    ]
    assert restarts[0]["together"] == [7] and restarts[1]["together"] == [5]
    assert restarts[0]["device_id"] == devices[5]
    # The same count again is no restart.
    client.send(5, "0/51/1", 4)
    assert len(coord.thread_study_download()["restarts"]) == 2


async def test_the_parent_and_the_link_both_ways(hass: HomeAssistant):
    coord, _client, _devices = await _studied(hass)
    rows = {row["node_id"]: row for row in coord.thread_study_download()["nodes"]}
    assert rows[5]["parent"] is None, "a router has no parent"
    assert rows[6]["parent"] == {
        "parent_node": 5, "outside_the_fabric": False,
        # An average RSSI above -30 dBm is a firmware's error: the last is used.
        "child_hears": {"lqi": 3, "rssi": -62},
        "parent_hears": {"lqi": 2, "rssi": -75},
    }
    assert rows[7]["parent"] == {
        "parent_node": None, "outside_the_fabric": True,
        "child_hears": {"lqi": 1, "rssi": -88}, "parent_hears": None,
    }
    assert rows[6]["role"] == "sleepy_end_device" and rows[6]["boot_reason"] == "power_on"


def test_the_short_address_follows_the_role():
    """A child that became a router can still list its old address."""
    table = _nodes()[5]
    old = bytes.fromhex("fd00db8000000000000000fffe000401")
    table["0/51/0"][0]["6"].insert(0, _b64(old))
    assert short_address(table) == 0x0400
    assert parent_of(5, {5: table}) is None


async def test_the_map_role_beside_the_nodes_own(hass: HomeAssistant):
    coord, _client, _devices = await _studied(hass)
    coord._mesh_state()["graph"] = {
        "collected_at": (dt_util.utcnow() - timedelta(hours=26)).timestamp() * 1000,
        "nodes": [{"id": "5", "node_id": 5, "role": "end_device"}], "connections": [],
    }
    out = coord.thread_study_download()
    rows = {row["node_id"]: row for row in out["nodes"]}
    assert rows[5]["role"] == "router" and rows[5]["map_role"] == "end_device"
    assert 26 * 3600 - 5 <= out["map_age_s"] <= 26 * 3600 + 5


async def test_nothing_is_asked_of_a_device(hass: HomeAssistant):
    """Only the nodes Home Assistant already holds and the listeners: no
    read, no ping, no refresh, never the server's Thread diagnostics."""
    coord, client, _devices = await _studied(hass)
    client.send(6, "0/51/1", 9)
    coord._thread_study_tick(dt_util.utcnow().timestamp() + 60)
    await matter_study(hass, coord)
    assert [name for name in client.asked if not name.startswith("get_network_topology refresh=False")] == []


async def test_no_thread_address_reaches_the_download(hass: HomeAssistant):
    coord, _client, _devices = await _studied(hass)
    text = json.dumps((await matter_study(hass, coord))["thread_study"])
    for number, ext in EXT.items():
        assert f"{ext:016x}" not in text.lower() and str(ext) not in text, number
    assert "rloc" not in text.lower() and "short_address" not in text


async def test_kept_fourteen_days_and_dropped_when_not_studied(hass: HomeAssistant):
    coord, client, _devices = await _studied(hass)
    client.send(6, "0/53/7", [])
    record = coord.data[DATA_THREAD_STUDY]
    old = (dt_util.as_local(dt_util.utcnow()).date() - timedelta(days=14)).isoformat()
    record["days"][old] = {"6": {"neighbors": {"events": 1}}}
    coord.thread_study_fold()
    assert old not in record["days"] and len(record["days"]) == 1
    entry = hass.config_entries.async_entries("device_sentinel")[0]
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_STUDY_HARDWARE: []})
    await hass.async_block_till_done()
    coord = entry.runtime_data
    coord.thread_study_fold()
    assert DATA_THREAD_STUDY not in coord.data


def test_a_damaged_record_is_read_with_care():
    record = clean_thread_study({
        "days": {"2026-12-13": {"6": {"neighbors": {"events": 2, "unannounced": -1}, "made_up": {}}},
                 "yesterday": {}, "2026-12-12": "x"},
        "last": {"6": {"neighbors": "2026-12-13T10:00:00+00:00", "x": 1}, 7: {}},
        "restarts": [{"at": "2026-12-13T10:00:00+00:00", "node_id": 6}, {"node_id": 7}, "x"],
    })
    assert record == {
        "days": {"2026-12-13": {"6": {"neighbors": {"events": 2}}}},
        "last": {"6": {"neighbors": "2026-12-13T10:00:00+00:00"}},
        "restarts": [{"at": "2026-12-13T10:00:00+00:00", "node_id": 6}],
        "links": {},
    }
    assert clean_thread_study(None) == {"days": {}, "last": {}, "restarts": [], "links": {}}


async def test_a_listener_never_raises(hass: HomeAssistant):
    coord, client, _devices = await _studied(hass)
    coord.data[DATA_THREAD_STUDY] = "damaged"
    client.send(6, "0/53/7", object())
    client.send(6, "0/51/1", "not a number")

    def broken():
        raise RuntimeError("client gone")

    client.get_nodes = broken
    coord._thread_study_tick(dt_util.utcnow().timestamp() + 60)
    assert coord.thread_study_download()["nodes"] == []


async def test_a_reloaded_matter_gets_new_listeners(hass: HomeAssistant):
    coord, client, _devices = await _studied(hass)
    other = _Client(_nodes())
    hass.config_entries.async_entries("matter")[0].runtime_data = SimpleNamespace(
        adapter=SimpleNamespace(matter_client=other)
    )
    coord._thread_study_tick(dt_util.utcnow().timestamp() + 60)
    assert all(not found for found in client.listeners.values())
    assert {node for node, _path in other.listeners} == {5, 6, 7}


def test_the_border_router_line_says_role_partition_and_prefix_as_numbers():
    from custom_components.device_sentinel.study import StudyMixin

    class _Holder:
        pass

    state = StudyMixin._meshcop_state.__get__(_Holder())
    leader_active = ((3 << 9) | (2 << 3)).to_bytes(4, "big")
    first = state({b"sb": leader_active, b"pt": b"\x12\x34\x56\x78", b"omr": b"\x40\xfd\x00\x00\x00\x00\x00\x00\x01"})
    second = state({b"sb": (1 << 9).to_bytes(4, "big"), b"pt": b"\x99\x99\x99\x99", b"omr": b"\x40\xfd\x00\x00\x00\x00\x00\x00\x01"})
    assert first == ["role leader", "interface active", "partition 1", "prefix 1"]
    assert second == ["role child", "interface not started", "partition 2", "prefix 1"]
    assert state({}) == []


async def test_each_childs_router_and_link_are_kept_when_they_change(hass: HomeAssistant, freezer):
    coord, client, _devices = await _studied(hass)
    now = dt_util.utcnow().timestamp()
    today = dt_util.as_local(dt_util.utcnow()).date().isoformat()
    links = coord.thread_study_download()["links"][today]
    assert [row[1:] for row in links["6"]] == [["5", 3, -62, 2, -75]]
    assert [row[1:] for row in links["7"]] == [["border 2", 1, -88, None, None]]
    assert "5" not in links, "a router has no router"
    # The same again is not kept; a weaker link is, at the next minute.
    client.send(6, "0/53/7", [{"0": EXT[5], "2": SHORT[5], "5": 3, "6": -62}])
    coord._thread_study_tick(now + 60)
    client.send(6, "0/53/7", [{"0": EXT[5], "2": SHORT[5], "5": 1, "6": -91}])
    coord._thread_study_tick(now + 120)
    rows = coord.thread_study_download()["links"][today]["6"]
    assert [row[2:4] for row in rows] == [[3, -62], [1, -91]]
    assert clean_thread_study(json.loads(json.dumps(coord.data[DATA_THREAD_STUDY])))["links"][today]["6"] == rows
    for level in range(30):
        client.send(6, "0/53/7", [{"0": EXT[5], "2": SHORT[5], "5": 1, "6": -60 - level}])
        coord._thread_study_tick(now + 180 + level * 60)
    assert len(coord.data[DATA_THREAD_STUDY]["links"][today]["6"]) == 12
    freezer.tick(timedelta(days=89))
    coord.thread_study_fold()
    assert today in coord.data[DATA_THREAD_STUDY]["links"]
    freezer.tick(timedelta(days=1))
    coord.thread_study_fold()
    assert coord.data[DATA_THREAD_STUDY]["links"] == {}


def test_damaged_links_are_dropped():
    good = ["2026-12-13T10:00:00+00:00", "5", 3, -62, None, None]
    raw = {"2026-12-13": {"6": [good, good[:5], [1, "5", 3, -62, None, None], ["x", "5", 1e9, 0, 0, 0], "x"], "7": "x"}, "x": {}, "2026-12-12": []}
    assert clean_thread_study({"links": raw})["links"] == {"2026-12-13": {"6": [good]}}
    assert clean_thread_study({"links": "x"})["links"] == {}
