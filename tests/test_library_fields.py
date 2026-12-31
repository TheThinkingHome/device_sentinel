# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# File: tests/test_library_fields.py, Version: 0.33.12 (2026-12-30)
"""Device Sentinel reads ZHA's, Z-Wave JS's and Matter's objects where Home
Assistant holds them, and reads a field that is not there as nothing. A
wrong name is therefore silent, and a made-up object in a test can have the
wrong name too: asking a ZHA device whether it is a router, a field only
its descriptor has, leaves the network with no router at all.

Here the real libraries are held to the names Device Sentinel uses, where
they are installed, and the ZHA tables are read from the library's own
objects (rules STACK-26, STACK-27).
"""
import inspect
import re
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from custom_components.device_sentinel.network_paths import HOME, read_zha
from custom_components.device_sentinel.study_stacks import zha_is_router

NOW = 1_798_600_000.0


def _missing(cls: type, *names: str) -> list[str]:
    """The names a class neither defines, declares nor sets on itself."""
    declared, source = set(), ""
    for each in cls.__mro__:
        declared |= set(getattr(each, "__annotations__", {}))
        try:
            source += inspect.getsource(each)
        except (OSError, TypeError):
            pass
    return [
        name for name in names
        if not hasattr(cls, name) and name not in declared and not re.search(rf"self\.{name}\b\s*[:=]", source)
    ]


def test_zhas_radio_library_has_each_field():
    pytest.importorskip("zigpy")
    from zigpy.application import ControllerApplication
    from zigpy.device import Device
    from zigpy.state import NetworkInfo, State
    from zigpy.topology import Topology
    from zigpy.zdo.types import Neighbor, NodeDescriptor, Route, RouteStatus

    assert _missing(Device, "ieee", "nwk", "relays", "node_desc", "last_seen") == []
    assert _missing(NodeDescriptor, "is_router") == []
    assert _missing(ControllerApplication, "topology", "devices", "state") == []
    assert _missing(Topology, "neighbors", "routes") == []
    assert _missing(Neighbor, "ieee", "device_type", "relationship", "lqi") == []
    assert _missing(Route, "DstNWK", "RouteStatus", "NextHop") == []
    assert _missing(State, "counters", "network_info") == [] and _missing(NetworkInfo, "channel") == []
    assert {"Child", "PreviousChild"} <= {each.name for each in getattr(Neighbor, "RelationShip", None) or Neighbor.Relationship}
    assert {"EndDevice", "Router"} <= {each.name for each in Neighbor.DeviceType}
    assert "Active" in {each.name for each in RouteStatus}


def test_zwave_js_has_each_field():
    pytest.importorskip("zwave_js_server")
    from zwave_js_server.client import Client
    from zwave_js_server.model.controller import Controller
    from zwave_js_server.model.controller.statistics import BackgroundRSSI, ChannelRSSI, ControllerStatistics
    from zwave_js_server.model.driver import Driver
    from zwave_js_server.model.node import Node
    from zwave_js_server.model.node.statistics import NodeStatistics
    from zwave_js_server.model.statistics import RouteStatistics

    from custom_components.device_sentinel.study_network import _ZWAVE_CONTROLLER, _ZWAVE_NODE

    assert _missing(Client, "driver", "connected") == [] and _missing(Driver, "controller") == []
    assert _missing(Controller, "statistics", "nodes", "home_id", "status") == []
    assert _missing(ControllerStatistics, *_ZWAVE_CONTROLLER, "background_rssi", "data") == []
    assert _missing(BackgroundRSSI, "timestamp", "channel_0", "channel_1", "channel_2", "channel_3") == []
    assert _missing(ChannelRSSI, "average") == []
    assert _missing(NodeStatistics, *_ZWAVE_NODE, "rtt", "lwr", "last_seen") == [] and _missing(RouteStatistics, "data") == []
    assert _missing(
        Node, "node_id", "is_controller_node", "statistics", "status", "ready",
        "is_listening", "is_frequent_listening", "is_routing", "last_seen") == []


def test_matter_has_each_field():
    pytest.importorskip("matter_server")
    from matter_server.client.client import MatterClient
    from matter_server.client.models.node import MatterNode
    from matter_server.common.models import MatterNodeData, ServerInfoMessage

    assert _missing(MatterClient, "get_nodes", "get_node", "server_info", "subscribe_events", "connection") == []
    assert _missing(MatterNode, "node_id", "node_data", "available", "is_bridge_device") == []
    assert _missing(MatterNodeData, "attributes") == [] and _missing(ServerInfoMessage, "schema_version", "sdk_version") == []


def _network():
    """A coordinator, two routers, a sensor on the first and one on the
    coordinator, and a plug unplugged weeks ago, in zigpy's own objects."""
    import zigpy.types as t
    from zigpy.device import Device
    from zigpy.zdo import types as z

    app = MagicMock()

    def device(number, nwk, kind, heard=NOW):
        made = Device(app, t.EUI64.convert(f"00:11:22:33:44:55:66:{number:02x}"), t.NWK(nwk))
        made.node_desc = z.NodeDescriptor(
            logical_type=kind, complex_descriptor_available=0, user_descriptor_available=0, reserved=0, aps_flags=0,
            frequency_band=z.NodeDescriptor.FrequencyBand.Freq2400MHz,
            mac_capability_flags=z.NodeDescriptor.MACCapabilityFlags.AllocateAddress, manufacturer_code=0,
            maximum_buffer_size=82, maximum_incoming_transfer_size=82, server_mask=0, maximum_outgoing_transfer_size=82,
            descriptor_capability_field=0)
        made.last_seen = heard
        return made

    kinds, neighbor = z.LogicalType, z.Neighbor
    relation = getattr(neighbor, "RelationShip", None) or neighbor.Relationship

    def hears(other, how, lqi):
        return neighbor(
            extended_pan_id=t.EUI64.convert("00:00:00:00:00:00:00:01"), ieee=other.ieee, nwk=other.nwk,
            device_type=neighbor.DeviceType[other.node_desc.logical_type.name], rx_on_when_idle=neighbor.RxOnWhenIdle.On,
            relationship=relation[how], reserved1=0, permit_joining=neighbor.PermitJoins.NotAccepting, reserved2=0, depth=1, lqi=lqi)

    def route(step):
        return z.Route(DstNWK=0, RouteStatus=z.RouteStatus.Active, MemoryConstrained=0, ManyToOne=0, RouteRecordRequired=0, Reserved=0, NextHop=step.nwk)

    home, near, far = device(0, 0, kinds.Coordinator), device(1, 0x1111, kinds.Router), device(2, 0x2222, kinds.Router)
    leak, door = device(3, 0x3333, kinds.EndDevice), device(4, 0x4444, kinds.EndDevice)
    plug = device(5, 0x5555, kinds.Router, NOW - 60 * 86_400)
    names = dict(zip((str(d.ieee) for d in (home, near, far, leak, door, plug)), ("home", "near", "far", "leak", "door", "plug"), strict=True))
    neighbors = {
        home.ieee: [hears(near, "Sibling", 200), hears(door, "Child", 180)],
        near.ieee: [hears(home, "Parent", 210), hears(far, "Sibling", 120), hears(leak, "Child", 150)],
        far.ieee: [hears(near, "Sibling", 130)],
        plug.ieee: [hears(home, "Parent", 250), hears(leak, "Child", 255)],
    }
    routes = {far.ieee: [route(near)], plug.ieee: [route(home)]}
    app = SimpleNamespace(
        devices={d.ieee: d for d in (home, near, far, leak, door, plug)}, topology=SimpleNamespace(neighbors=neighbors, routes=routes))
    return app, names


def test_zhas_own_objects_give_each_device_its_way_to_the_coordinator():
    pytest.importorskip("zigpy")
    app, names = _network()
    names[HOME] = "home"
    assert [names[str(ieee)] for ieee, device in app.devices.items() if zha_is_router(device)] == ["near", "far", "plug"]
    tables, _mark = read_zha(app, NOW)
    assert {names[node]: [(names[hop], strength) for hop, strength in hops] for node, hops in tables.paths().items()} == {
        "near": [("home", 200)],
        "far": [("near", 120), ("home", 200)],
        "leak": [("near", 150), ("home", 200)],
        "door": [("home", 180)],
    }
