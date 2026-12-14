# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_times.py, Version: 0.31.8 (2026-12-13)

"""Following a command from Home Assistant to the device's answer
(rules SIG-22, SIG-23, SIG-26).

The house: a three-gang Zigbee2MQTT switch ("Switch Kitchen", gangs
left and right) and a Zigbee2MQTT light ("Hall Light"). A command is a
real service call; the device's answer is the state Home Assistant
writes with the command's context, as Zigbee2MQTT's report produces on
a real house.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.device_sentinel.const import (
    CONF_MEASURE_RESPONSE,
    DATA_DEVICES,
    DEV_RESPONSE,
    RESPONSE_LIMIT_SECONDS,
    STACK_Z2M,
)
from custom_components.device_sentinel.stack_z2m import Z2MBridgeReader

from .helpers import record_events, setup_entry

BASE = "zigbee2mqtt"


def _z2m_device(hass, source, address: str, name: str, entities: list[tuple[str, str, str]]):
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("mqtt", f"zigbee2mqtt_{address}")},
        name=name,
    )
    reg = er.async_get(hass)
    ids = []
    for domain, unique, object_id in entities:
        ids.append(
            reg.async_get_or_create(
                domain, "mqtt", unique, device_id=device.id, config_entry=source,
                suggested_object_id=object_id,
            ).entity_id
        )
    return device, ids


async def _house(hass: HomeAssistant, options: dict | None = None):
    source = MockConfigEntry(domain="mqtt", title="MQTT")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    kitchen, (left, right) = _z2m_device(
        hass, source, "0x00aa", "Switch Kitchen",
        [("switch", "0x00aa_switch_left_zigbee2mqtt", "kitchen_counter_lights"),
         ("switch", "0x00aa_switch_right_zigbee2mqtt", "kitchen_island_lights")],
    )
    hall, (light,) = _z2m_device(
        hass, source, "0x00bb", "Hall Light", [("light", "0x00bb_light_zigbee2mqtt", "hall_light")],
    )
    for eid in (left, right, light):
        hass.states.async_set(eid, "off")
    calls: list[ServiceCall] = []

    @callback
    def _service(call: ServiceCall) -> None:
        calls.append(call)

    for domain in ("switch", "light"):
        for service in ("turn_on", "turn_off", "toggle"):
            hass.services.async_register(domain, service, _service)
    events = record_events(hass, "device_sentinel_response")
    entry = await setup_entry(hass, options)
    coord = entry.runtime_data
    coord._grace_until = 0.0
    for device in (kitchen, hall):
        coord._watched[device.id] = "mqtt"
    reader = Z2MBridgeReader(hass, BASE)
    reader._devices_by_name = {
        "Switch Kitchen": {"ieee_address": "0x00aa"},
        "Hall Light": {"ieee_address": "0x00bb"},
    }
    coord._bridge_readers[STACK_Z2M] = reader
    return SimpleNamespace(
        coord=coord, entry=entry, kitchen=kitchen, hall=hall, left=left, right=right,
        light=light, calls=calls, events=events,
    )


async def _command(hass, domain: str, service: str, data: dict) -> ServiceCall:
    await hass.services.async_call(domain, service, data, blocking=True)
    return None


def _answer(hass, house, entity_id: str, value: str, call_index: int = -1) -> None:
    """The device's report: the state written with the command's context."""
    hass.states.async_set(entity_id, value, context=house.calls[call_index].context)


def _set(house, topic: str) -> None:
    house.coord._resp_on_set(BASE, SimpleNamespace(topic=topic, payload="ON"))


def _when(text: str) -> datetime:
    return datetime.fromisoformat(text)


async def test_a_switch_command_is_followed_to_its_answer(hass: HomeAssistant, freezer):
    """One gang switched on: sent, the set message, the report, one event."""
    house = await _house(hass)
    await _command(hass, "switch", "turn_on", {"entity_id": house.right})
    freezer.tick(0.05)
    _set(house, f"{BASE}/Switch Kitchen/right/set")
    freezer.tick(0.09)
    _answer(hass, house, house.right, "on")
    await hass.async_block_till_done()
    assert len(house.events) == 1
    event = house.events[0]
    assert event["outcome"] == "confirmed"
    assert event["entity_id"] == house.right
    assert event["device_id"] == house.kitchen.id
    assert event["service"] == "switch.turn_on"
    assert event["context_id"] == house.calls[0].context.id
    sent, set_at, reported = (_when(event[k]) for k in ("sent", "set_message", "reported"))
    assert sent < set_at < reported
    assert round((reported - sent).total_seconds(), 3) == 0.14
    assert event["gave_up"] is None
    assert event["usual_ms"] is None  # still learning
    assert event["upstream_down"] is None
    assert event["clock_stepped"] is False
    # Microseconds always carried, and the local time zone.
    assert "." in event["sent"] and event["sent"][-6] in "+-"
    today = house.coord.data[DATA_DEVICES][house.kitchen.id][DEV_RESPONSE]["today"]
    assert (today["n"], today["ok"], today["none"]) == (1, 1, 0)
    assert round(today["max"]) == 140


async def test_a_command_that_changes_nothing_is_not_followed(hass: HomeAssistant):
    """Turning on a light that is on asks the device for nothing."""
    house = await _house(hass)
    hass.states.async_set(house.light, "on")
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    _answer(hass, house, house.light, "on")
    await hass.async_block_till_done()
    assert house.events == []
    assert house.coord._resp_state()["pending"] == {}


async def test_a_toggle_asks_for_the_opposite(hass: HomeAssistant):
    house = await _house(hass)
    hass.states.async_set(house.light, "on")
    await _command(hass, "light", "toggle", {"entity_id": house.light})
    assert house.coord._resp_state()["pending"][house.light]["want"]["states"] == ["off"]
    _answer(hass, house, house.light, "off")
    await hass.async_block_till_done()
    assert [e["outcome"] for e in house.events] == ["confirmed"]
    assert house.events[0]["service"] == "light.toggle"


async def test_a_newer_command_supersedes_the_older(hass: HomeAssistant, freezer):
    """On, then off within a second: the on is superseded, the off answered."""
    house = await _house(hass)
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    freezer.tick(0.4)
    await _command(hass, "light", "turn_off", {"entity_id": house.light})
    await hass.async_block_till_done()
    first = house.events[0]
    assert first["outcome"] == "superseded"
    assert first["reported"] is None
    assert first["service"] == "light.turn_on"
    # The off finds the light still off: nothing to carry out, no second wait.
    assert house.coord._resp_state()["pending"] == {}
    record = house.coord.data[DATA_DEVICES][house.hall.id]
    assert record[DEV_RESPONSE] is None  # a superseded command counts nothing


async def test_superseded_gave_up_is_the_newer_commands_sent(hass: HomeAssistant, freezer):
    house = await _house(hass)
    hass.states.async_set(house.light, "on")
    await _command(hass, "light", "turn_off", {"entity_id": house.light})
    freezer.tick(0.3)
    sent_second = dt_util.utcnow()
    await _command(hass, "light", "toggle", {"entity_id": house.light})
    await hass.async_block_till_done()
    first = house.events[0]
    assert first["outcome"] == "superseded"
    assert abs((_when(first["gave_up"]) - sent_second).total_seconds()) < 0.01
    # The toggle found the light on, so it waits for off.
    assert house.coord._resp_state()["pending"][house.light]["want"]["states"] == ["off"]


async def test_no_answer_within_the_limit_is_no_response(hass: HomeAssistant, freezer):
    house = await _house(hass)
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    sent = dt_util.utcnow()
    freezer.tick(RESPONSE_LIMIT_SECONDS + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(house.events) == 1
    event = house.events[0]
    assert event["outcome"] == "no_response"
    assert event["reported"] is None
    assert abs((_when(event["gave_up"]) - sent).total_seconds() - RESPONSE_LIMIT_SECONDS) < 0.01
    today = house.coord.data[DATA_DEVICES][house.hall.id][DEV_RESPONSE]["today"]
    assert (today["n"], today["ok"], today["none"]) == (1, 0, 1)


async def test_two_gangs_in_one_call_pair_by_endpoint(hass: HomeAssistant, freezer):
    """One call to both gangs: two events with one context, each set
    message paired with its own gang, whatever order they come in."""
    house = await _house(hass)
    await _command(hass, "switch", "turn_on", {"entity_id": [house.left, house.right]})
    freezer.tick(0.03)
    _set(house, f"{BASE}/Switch Kitchen/right/set")
    freezer.tick(0.03)
    _set(house, f"{BASE}/Switch Kitchen/left/set")
    pending = house.coord._resp_state()["pending"]
    assert pending[house.right]["set_at"] < pending[house.left]["set_at"]
    freezer.tick(0.1)
    _answer(hass, house, house.left, "on")
    _answer(hass, house, house.right, "on")
    await hass.async_block_till_done()
    assert sorted(e["entity_id"] for e in house.events) == sorted([house.left, house.right])
    assert len({e["context_id"] for e in house.events}) == 1


async def test_a_command_by_device_is_followed(hass: HomeAssistant):
    """Targets named by device or area are resolved as Home Assistant does."""
    house = await _house(hass)
    await _command(hass, "light", "turn_on", {"device_id": house.hall.id})
    assert house.light in house.coord._resp_state()["pending"]


async def test_all_lights_off_follows_each_one_that_is_on(hass: HomeAssistant):
    house = await _house(hass)
    hass.states.async_set(house.light, "on")
    await _command(hass, "light", "turn_off", {"entity_id": "all"})
    assert list(house.coord._resp_state()["pending"]) == [house.light]


async def test_a_state_with_another_context_inside_the_window_is_not_the_answer(hass: HomeAssistant, freezer):
    house = await _house(hass)
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    freezer.tick(0.5)
    hass.states.async_set(house.light, "on")  # a fresh context: not this command's
    await hass.async_block_till_done()
    assert house.events == []
    hass.states.async_set(house.light, "off")
    freezer.tick(6)
    hass.states.async_set(house.light, "on")  # past the window: the device's report
    await hass.async_block_till_done()
    assert [e["outcome"] for e in house.events] == ["confirmed"]


async def test_unavailable_is_never_the_answer(hass: HomeAssistant, freezer):
    house = await _house(hass)
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    hass.states.async_set(house.light, "unavailable", context=house.calls[0].context)
    await hass.async_block_till_done()
    assert house.events == []


@pytest.mark.parametrize("case", ["assumed", "foreign_platform", "not_z2m", "no_device", "unknown_state", "set_aside"])
async def test_what_is_not_followed(hass: HomeAssistant, case: str):
    house = await _house(hass)
    target = house.light
    if case == "assumed":
        hass.states.async_set(house.light, "off", {"assumed_state": True})
    elif case == "foreign_platform":
        source = MockConfigEntry(domain="hue", title="Hue")
        source.add_to_hass(hass)
        device = dr.async_get(hass).async_get_or_create(config_entry_id=source.entry_id, identifiers={("hue", "x")}, name="Hue Lamp")
        target = er.async_get(hass).async_get_or_create("light", "hue", "x", device_id=device.id, config_entry=source).entity_id
        hass.states.async_set(target, "off")
        house.coord._entity_map[target] = (device.id, source.entry_id)
        house.coord._watched[device.id] = "hue"
    elif case == "not_z2m":
        source = MockConfigEntry(domain="mqtt", title="MQTT 2")
        source.add_to_hass(hass)
        device = dr.async_get(hass).async_get_or_create(config_entry_id=source.entry_id, identifiers={("mqtt", "my_panel")}, name="Panel")
        target = er.async_get(hass).async_get_or_create("light", "mqtt", "panel", device_id=device.id, config_entry=source).entity_id
        hass.states.async_set(target, "off")
        house.coord._entity_map[target] = (device.id, source.entry_id)
        house.coord._watched[device.id] = "mqtt"
    elif case == "no_device":
        target = "light.hall_group"
        hass.states.async_set(target, "off")
    elif case == "unknown_state":
        hass.states.async_set(house.light, "unknown")
    elif case == "set_aside":
        house.coord._watched.pop(house.hall.id)
    await _command(hass, "light", "turn_on", {"entity_id": target})
    assert house.coord._resp_state()["pending"] == {}


async def test_the_setting_off_follows_nothing(hass: HomeAssistant):
    house = await _house(hass, {CONF_MEASURE_RESPONSE: False})
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    _answer(hass, house, house.light, "on")
    await hass.async_block_till_done()
    assert house.events == []
    assert house.coord._resp_state()["listening"] is False


async def test_a_clock_step_marks_the_event_and_counts_nothing(hass: HomeAssistant):
    house = await _house(hass)
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    house.coord.response_clock_mark()
    _answer(hass, house, house.light, "on")
    await hass.async_block_till_done()
    assert house.events[0]["clock_stepped"] is True
    assert house.coord.data[DATA_DEVICES][house.hall.id][DEV_RESPONSE] is None


async def test_a_network_down_names_it_and_counts_nothing(hass: HomeAssistant, monkeypatch):
    house = await _house(hass)
    monkeypatch.setattr(type(house.coord), "upstream_down_since", lambda self, device_id: ("Zigbee2MQTT", 0.0))
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    _answer(hass, house, house.light, "on")
    await hass.async_block_till_done()
    assert house.events[0]["upstream_down"] == "Zigbee2MQTT"
    assert house.coord.data[DATA_DEVICES][house.hall.id][DEV_RESPONSE] is None


async def test_events_are_sent_inside_the_startup_grace(hass: HomeAssistant):
    """A measurement, not a fault: the grace never holds it (rule NOTE-12)."""
    house = await _house(hass)
    house.coord._grace_until = dt_util.utcnow().timestamp() + 600
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    _answer(hass, house, house.light, "on")
    await hass.async_block_till_done()
    assert [e["outcome"] for e in house.events] == ["confirmed"]


@pytest.mark.parametrize(
    "topic",
    [
        f"{BASE}/Nobody/set",
        f"{BASE}/Switch Kitchen/set/state",
        f"{BASE}/Switch Kitchen",
        "other/Switch Kitchen/set",
        f"{BASE}//set",
        f"{BASE}/set",
        None,
        b"zigbee2mqtt/Switch Kitchen/set",
        f"{BASE}/Switch Kitchen/" + "x" * 5000 + "/set",
    ],
    ids=["unknown", "attribute", "report", "other_base", "empty", "bare", "none", "bytes", "huge"],
)
async def test_set_messages_that_belong_to_nothing_are_passed_over(hass: HomeAssistant, topic):
    house = await _house(hass)
    await _command(hass, "switch", "turn_on", {"entity_id": house.right})
    house.coord._resp_on_set(BASE, SimpleNamespace(topic=topic, payload=b"\xff\x00"))
    assert house.coord._resp_state()["pending"][house.right]["set_at"] is None


async def test_a_set_message_too_late_is_not_the_commands(hass: HomeAssistant, freezer):
    house = await _house(hass)
    await _command(hass, "switch", "turn_on", {"entity_id": house.right})
    freezer.tick(3)
    _set(house, f"{BASE}/Switch Kitchen/right/set")
    assert house.coord._resp_state()["pending"][house.right]["set_at"] is None


async def test_a_name_with_a_slash_is_matched_whole(hass: HomeAssistant):
    house = await _house(hass)
    reader = house.coord._bridge_readers[STACK_Z2M]
    reader._devices_by_name = {"kitchen/hall": {"ieee_address": "0x00bb"}}
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    _set(house, f"{BASE}/kitchen/hall/set")
    assert house.coord._resp_state()["pending"][house.light]["set_at"] is not None


async def test_each_bridge_is_heard_and_let_go(hass: HomeAssistant, monkeypatch):
    """Four set patterns per bridge; a bridge that goes is unsubscribed;
    a stop leaves nothing subscribed and nothing waiting."""
    from homeassistant.components import mqtt

    live: dict[str, int] = {}

    async def _subscribe(hass, topic, cb, *args, **kwargs):
        live[topic] = live.get(topic, 0) + 1

        def _unsub():
            live[topic] -= 1

        return _unsub

    monkeypatch.setattr(mqtt, "async_subscribe", _subscribe)
    house = await _house(hass)
    house.coord.response_tick()
    await hass.async_block_till_done()
    assert {t for t, n in live.items() if n and t.startswith(BASE)} == {
        f"{BASE}/+/set", f"{BASE}/+/+/set", f"{BASE}/+/+/+/set", f"{BASE}/+/+/+/+/set",
    }
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    house.coord._bridge_readers.pop(STACK_Z2M)
    house.coord.response_tick()
    assert not any(n for t, n in live.items() if t.startswith(BASE))
    house.coord.response_stop()
    assert house.coord._resp_state()["pending"] == {}
    assert house.coord._resp_state()["unsubs"] == []


async def test_a_stop_while_subscribing_leaves_nothing(hass: HomeAssistant, monkeypatch):
    """Stopped while the broker is still answering a subscribe: what
    the subscribe returns afterwards is dropped at once."""
    import asyncio

    from homeassistant.components import mqtt

    live: list[str] = []
    gate = asyncio.Event()

    async def _subscribe(hass, topic, cb, *args, **kwargs):
        if topic.startswith(BASE):
            await gate.wait()
        live.append(topic)
        return lambda: live.remove(topic)

    monkeypatch.setattr(mqtt, "async_subscribe", _subscribe)
    house = await _house(hass)
    house.coord.response_tick()
    await asyncio.sleep(0)
    house.coord.response_stop()
    gate.set()
    await hass.async_block_till_done()
    assert [t for t in live if t.startswith(BASE)] == []


async def test_one_entity_one_event_however_many_listeners(hass: HomeAssistant):
    """The freeze listener on the same command changes nothing here."""
    house = await _house(hass)
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    _answer(hass, house, house.light, "on")
    hass.states.async_set(house.light, "on", {"brightness": 3}, context=house.calls[0].context)
    await hass.async_block_till_done()
    assert len(house.events) == 1


async def test_timestamps_are_the_bus_times(hass: HomeAssistant, freezer):
    """`sent` is the command event's own time, `reported` the state's."""
    house = await _house(hass)
    before = dt_util.utcnow()
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    freezer.tick(timedelta(milliseconds=250))
    _answer(hass, house, house.light, "on")
    await hass.async_block_till_done()
    event = house.events[0]
    assert abs((_when(event["sent"]) - before).total_seconds()) < 0.01
    assert round((_when(event["reported"]) - _when(event["sent"])).total_seconds(), 3) == 0.25


async def test_a_battery_device_is_given_five_minutes(hass: HomeAssistant, freezer):
    """A lock or a radiator valve on batteries checks in only now and then."""
    house = await _house(hass)
    reader = house.coord._bridge_readers[STACK_Z2M]
    reader._devices_by_name["Hall Light"]["power_source"] = "Battery"
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    freezer.tick(RESPONSE_LIMIT_SECONDS + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert house.events == []
    freezer.tick(300 - RESPONSE_LIMIT_SECONDS)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert [e["outcome"] for e in house.events] == ["no_response"]
    assert round((_when(house.events[0]["gave_up"]) - _when(house.events[0]["sent"])).total_seconds()) == 300


async def test_its_own_mains_record_beats_zigbee2mqtts_battery(hass: HomeAssistant, freezer):
    """A wall switch with no neutral that Zigbee2MQTT lists as on batteries,
    set Mains Powered in Device Sentinel, gives up after a minute
    (rule SIG-23)."""
    house = await _house(hass)
    reader = house.coord._bridge_readers[STACK_Z2M]
    reader._devices_by_name["Hall Light"]["power_source"] = "Battery"
    house.coord.page_set_power(house.hall.id, "Mains Powered")
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    freezer.tick(RESPONSE_LIMIT_SECONDS + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert [e["outcome"] for e in house.events] == ["no_response"]
    assert round((_when(house.events[0]["gave_up"]) - _when(house.events[0]["sent"])).total_seconds()) == RESPONSE_LIMIT_SECONDS


async def test_its_own_battery_record_gives_five_minutes(hass: HomeAssistant, freezer):
    """A device set as on batteries in Device Sentinel waits five minutes
    whatever Zigbee2MQTT lists (rule SIG-23)."""
    house = await _house(hass)
    house.coord.page_set_power(house.hall.id, "AAA", 2)
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    freezer.tick(RESPONSE_LIMIT_SECONDS + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert house.events == []
    freezer.tick(300 - RESPONSE_LIMIT_SECONDS)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert [e["outcome"] for e in house.events] == ["no_response"]


async def test_a_cover_is_answered_by_its_first_movement(hass: HomeAssistant, freezer):
    source = MockConfigEntry(domain="mqtt", title="MQTT")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    curtain, (cover,) = _z2m_device(hass, source, "0x00cc", "Curtain", [("cover", "0x00cc_cover_zigbee2mqtt", "curtain")])
    house = await _house(hass)
    house.coord._watched[curtain.id] = "mqtt"
    house.coord._bridge_readers[STACK_Z2M]._devices_by_name["Curtain"] = {"ieee_address": "0x00cc"}
    hass.states.async_set(cover, "open", {"current_position": 100})
    hass.services.async_register("cover", "close_cover", lambda call: house.calls.append(call))
    await hass.services.async_call("cover", "close_cover", {"entity_id": cover}, blocking=True)
    freezer.tick(0.6)
    hass.states.async_set(cover, "closing", {"current_position": 100}, context=house.calls[-1].context)
    await hass.async_block_till_done()
    assert [(e["service"], e["outcome"]) for e in house.events] == [("cover.close_cover", "confirmed")]


async def test_the_switch_takes_effect_without_a_restart(hass: HomeAssistant):
    house = await _house(hass)
    hass.config_entries.async_update_entry(house.entry, options={**house.entry.options, CONF_MEASURE_RESPONSE: False})
    await hass.async_block_till_done()
    assert house.coord._resp_state()["listening"] is False
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    assert house.coord._resp_state()["pending"] == {}
    hass.config_entries.async_update_entry(house.entry, options={**house.entry.options, CONF_MEASURE_RESPONSE: True})
    await hass.async_block_till_done()
    hass.states.async_set(house.light, "off")
    await _command(hass, "light", "turn_on", {"entity_id": house.light})
    assert house.light in house.coord._resp_state()["pending"]
