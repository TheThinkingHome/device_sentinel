# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_matter_heard.py, Version: 0.30.17 (2026-12-01)

"""Each message a Matter device sends is the device heard (rule STACK-06).

As a Last Seen entity moving does: its clock moves, its
rhythm is learned from those times, and a frozen verdict ends when it
speaks. With no study switched on. A whole-node update from the server is
not the device; a message does not end an unavailable verdict, which ends
when Home Assistant shows the device available; and a device behind a
Matter hub, which has no node of its own, is left as it was.
"""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    DEV_FROZEN_CATEGORY,
    DEV_LAST_ACTIVITY,
    FREEZE_CATEGORY_FROZEN,
    FREEZE_CATEGORY_UNAVAILABLE,
)

from tests.helpers import registry_settled, setup_coordinator

FABRIC = "00000000000000AB"


class _Event:
    def __init__(self, value):
        self.value = value


class _Client:
    def __init__(self, numbers):
        self.server_info = SimpleNamespace(schema_version=13)
        self.nodes = [SimpleNamespace(node_id=n, node_data=SimpleNamespace(attributes={})) for n in numbers]
        self.listeners: dict[int, list] = {}

    def get_nodes(self):
        return self.nodes

    def get_node(self, number):
        return next((n for n in self.nodes if n.node_id == number), None)

    def subscribe_events(self, callback, event_filter=None, node_filter=None):
        self.listeners.setdefault(node_filter, []).append(callback)
        return lambda: self.listeners[node_filter].remove(callback)

    def send(self, number, what="attribute_updated"):
        for callback in list(self.listeners.get(number, [])):
            callback(_Event(what), None)

    async def get_network_topology(self, refresh=False):
        return {"nodes": [], "connections": []}


def _house(hass: HomeAssistant, client) -> dict[str, str]:
    """A Thread sensor (node 5), a bridge (node 12) and a sensor behind it."""
    entry = MockConfigEntry(domain="matter", title="Matter")
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    entry.runtime_data = SimpleNamespace(adapter=SimpleNamespace(matter_client=client))
    registry = dr.async_get(hass)
    entities = er.async_get(hass)
    found = {}
    for key, ident, name in (
        ("sensor", f"deviceid_{FABRIC}-{5:016X}-MatterNodeDevice", "Smoke Alarm"),
        ("bridge", f"deviceid_{FABRIC}-{12:016X}-MatterNodeDevice", "Hub"),
        ("behind", f"deviceid_{FABRIC}-{12:016X}-3-MatterNodeDevice", "Door Behind the Hub"),
    ):
        device = registry.async_get_or_create(config_entry_id=entry.entry_id, identifiers={("matter", ident)}, name=name)
        entity = entities.async_get_or_create(
            "sensor", "matter", f"{key}_temp", device_id=device.id, config_entry=entry,
        ).entity_id
        hass.states.async_set(entity, "21.5")
        found[key] = device.id
    return found


async def _ready(hass, freezer):
    client = _Client([5, 12])
    devices = _house(hass, client)
    coord = await setup_coordinator(hass)
    await registry_settled(hass)
    coord._grace_until = 0.0
    coord._matter_contact_tick(dt_util.utcnow().timestamp())
    freezer.tick(timedelta(hours=3))
    return client, devices, coord


async def test_a_message_with_no_entity_change_is_the_device_heard(hass: HomeAssistant, freezer):
    client, devices, coord = await _ready(hass, freezer)
    record = coord.data["devices"][devices["sensor"]]
    before = record[DEV_LAST_ACTIVITY]
    client.send(5)
    now = dt_util.utcnow().timestamp()
    assert record[DEV_LAST_ACTIVITY] == now and now != before
    freezer.tick(timedelta(hours=5))
    client.send(5, "node_event")
    assert record[DEV_LAST_ACTIVITY] == dt_util.utcnow().timestamp(), "a press is heard too"


async def test_heard_without_any_study_switched_on(hass: HomeAssistant, freezer):
    client, _devices, coord = await _ready(hass, freezer)
    assert not coord.studied
    assert 5 in client.listeners and 12 in client.listeners


async def test_a_server_update_is_not_the_device(hass: HomeAssistant, freezer):
    client, devices, coord = await _ready(hass, freezer)
    record = coord.data["devices"][devices["sensor"]]
    before = record[DEV_LAST_ACTIVITY]
    client.send(5, "node_updated")
    client.send(5, "node_removed")
    assert record[DEV_LAST_ACTIVITY] == before


async def test_a_frozen_verdict_ends_when_it_speaks(hass: HomeAssistant, freezer):
    client, devices, coord = await _ready(hass, freezer)
    record = coord.data["devices"][devices["sensor"]]
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_FROZEN
    client.send(5)
    assert record[DEV_FROZEN_CATEGORY] is None


async def test_a_message_does_not_end_an_unavailable_verdict(hass: HomeAssistant, freezer):
    """Home Assistant showing it available again ends it; a message alone
    would end it and the next minute raise it again."""
    client, devices, coord = await _ready(hass, freezer)
    record = coord.data["devices"][devices["sensor"]]
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_UNAVAILABLE
    before = record[DEV_LAST_ACTIVITY]
    client.send(5)
    assert record[DEV_FROZEN_CATEGORY] == FREEZE_CATEGORY_UNAVAILABLE and record[DEV_LAST_ACTIVITY] == before


async def test_a_device_behind_a_hub_is_left_as_it_was(hass: HomeAssistant, freezer):
    """The hub's node is heard as the hub; the device behind it has no node
    of its own and its clock does not move (waiting on Walter's hub)."""
    client, devices, coord = await _ready(hass, freezer)
    hub = coord.data["devices"][devices["bridge"]]
    behind = coord.data["devices"][devices["behind"]]
    was = behind[DEV_LAST_ACTIVITY]
    client.send(12)
    assert hub[DEV_LAST_ACTIVITY] == dt_util.utcnow().timestamp()
    assert behind[DEV_LAST_ACTIVITY] == was


async def test_a_device_not_watched_is_not_heard(hass: HomeAssistant, freezer):
    client, devices, coord = await _ready(hass, freezer)
    coord._watched.pop(devices["sensor"], None)
    record = coord.data["devices"][devices["sensor"]]
    before = record[DEV_LAST_ACTIVITY]
    client.send(5)
    assert record[DEV_LAST_ACTIVITY] == before


async def test_a_listener_that_meets_a_fault_never_raises(hass: HomeAssistant, freezer):
    client, devices, coord = await _ready(hass, freezer)

    def broken(*_args, **_kwargs):
        raise RuntimeError("bad")

    coord._record_activity = broken
    client.send(5)
    assert coord.matter_contact_view()[5]["heard"] == 1, "the count still kept"


async def test_a_server_reconnecting_is_not_an_update_burst(hass: HomeAssistant, freezer):
    """A Matter server that reconnects hears from every device at once. That
    is not the integration reloading, and two such mornings must never read
    Matter as a cloud that polls (rule UP-17)."""
    numbers = list(range(100, 120))
    client = _Client(numbers)
    entry = MockConfigEntry(domain="matter", title="Matter")
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    entry.runtime_data = SimpleNamespace(adapter=SimpleNamespace(matter_client=client))
    registry = dr.async_get(hass)
    entities = er.async_get(hass)
    for number in numbers:
        device = registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("matter", f"deviceid_{FABRIC}-{number:016X}-MatterNodeDevice")}, name=f"Sensor {number}",
        )
        entity = entities.async_get_or_create(
            "sensor", "matter", f"t{number}", device_id=device.id, config_entry=entry,
        ).entity_id
        hass.states.async_set(entity, "20")
    coord = await setup_coordinator(hass)
    await registry_settled(hass)
    coord._grace_until = 0.0
    coord._matter_contact_tick(dt_util.utcnow().timestamp())
    freezer.tick(timedelta(hours=1))
    for number in numbers:
        client.send(number)
    assert not coord._storm_active.get(entry.entry_id)
