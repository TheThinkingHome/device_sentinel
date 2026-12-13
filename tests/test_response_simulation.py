# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_simulation.py, Version: 0.31.6 (2026-12-12)

"""A simulated Zigbee2MQTT house through days of commands (rules SIG-22
to SIG-26): a thousand commands a day, as on the author's house, with a
slowing light, a dead light, a bridge outage, a clock step, a five-light
group call and quick on-and-off pairs. What is counted, what is sent on
the bus, and what it costs."""

from __future__ import annotations

import random
import time
from datetime import timedelta
from types import SimpleNamespace

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.device_sentinel.const import DATA_DEVICES, DEV_RESPONSE, STACK_Z2M
from custom_components.device_sentinel.stack_z2m import Z2MBridgeReader

from .helpers import record_events, setup_entry

BASE = "zigbee2mqtt"
LIGHTS = 10
SLOW, DEAD = 3, 7


async def _house(hass: HomeAssistant):
    source = MockConfigEntry(domain="mqtt", title="MQTT")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    devices, lights = [], []
    for index in range(LIGHTS):
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=source.entry_id, identifiers={("mqtt", f"zigbee2mqtt_0x{index:04x}")}, name=f"Light {index}",
        )
        entity = er.async_get(hass).async_get_or_create(
            "light", "mqtt", f"0x{index:04x}_light", device_id=device.id, config_entry=source,
            suggested_object_id=f"light_{index}",
        ).entity_id
        hass.states.async_set(entity, "off")
        devices.append(device)
        lights.append(entity)
    calls: list[ServiceCall] = []

    @callback
    def _service(call: ServiceCall) -> None:
        calls.append(call)

    for service in ("turn_on", "turn_off", "toggle"):
        hass.services.async_register("light", service, _service)
    events = record_events(hass, "device_sentinel_response")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = 0.0
    reader = Z2MBridgeReader(hass, BASE)
    reader._devices_by_name = {f"Light {i}": {"ieee_address": f"0x{i:04x}"} for i in range(LIGHTS)}
    coord._bridge_readers[STACK_Z2M] = reader
    for device in devices:
        coord._watched[device.id] = "mqtt"
    return SimpleNamespace(coord=coord, devices=devices, lights=lights, calls=calls, events=events)


async def _switch(hass, house, freezer, index: int, delay: float | None, *, set_message: bool = True) -> None:
    """One command to one light; the device answers after `delay` seconds,
    or never."""
    entity = house.lights[index]
    want = "off" if hass.states.get(entity).state == "on" else "on"
    await hass.services.async_call("light", f"turn_{want}", {"entity_id": entity}, blocking=True)
    if set_message:
        freezer.tick(0.02)
        house.coord._resp_on_set(BASE, SimpleNamespace(topic=f"{BASE}/Light {index}/set", payload="{}"))
    if delay is None:
        return
    freezer.tick(max(0.0, delay - (0.02 if set_message else 0.0)))
    context = house.calls[-1].context if delay <= 5 else None
    hass.states.async_set(entity, want, context=context)


async def _day(hass, house, freezer, rng, commands: int, *, slow_light: bool) -> float:
    """A day of commands spread over the waking hours, then midnight.
    Returns the loop time Device Sentinel spent per command, in ms."""
    spent = 0.0
    start = dt_util.now().replace(hour=7, minute=0, second=0, microsecond=0)
    freezer.move_to(start)
    for n in range(commands):
        index = rng.randrange(LIGHTS)
        if index == DEAD:
            delay = None
        elif index == SLOW and slow_light:
            delay = rng.uniform(3.0, 6.0)
        else:
            delay = rng.uniform(0.08, 0.45)
        began = time.process_time()
        await _switch(hass, house, freezer, index, delay)
        spent += time.process_time() - began
        if delay is None:
            freezer.tick(61)
            async_fire_time_changed(hass)
        await hass.async_block_till_done()
        # A thousand commands fit in the waking hours: one every 40 seconds.
        freezer.tick(40)
    assert dt_util.now().date() == start.date(), "the day's commands stayed inside the day"
    midnight = (start + timedelta(days=1)).replace(hour=0, minute=0, second=0)
    freezer.move_to(midnight)
    # Midnight as Home Assistant's own clock reaches it, so the fold runs
    # once, on time.
    async_fire_time_changed(hass, midnight)
    await hass.async_block_till_done()
    return spent / commands * 1000


async def test_days_of_commands_teach_each_light_its_normal(hass: HomeAssistant, freezer):
    rng = random.Random(11)
    house = await _house(hass)
    for _ in range(3):
        await _day(hass, house, freezer, rng, 300, slow_light=False)
    cost = await _day(hass, house, freezer, rng, 1000, slow_light=True)
    coord = house.coord
    assert coord._resp_state()["pending"] == {}, "nothing left waiting"
    outcomes = {e["outcome"] for e in house.events}
    assert outcomes == {"confirmed", "no_response"}
    assert len(house.events) == 1900, "one event per command, no more, no less"
    yesterday = (dt_util.now().date() - timedelta(days=1)).isoformat()
    ordinary = coord.response_view(house.devices[0].id)
    assert ordinary["learning"] is False
    assert 200 <= ordinary["usual_ms"] <= 320
    assert coord.response_yesterday(house.devices[0].id, yesterday) is None
    print("ROWS", yesterday, dt_util.now(), coord.data[DATA_DEVICES][house.devices[SLOW].id][DEV_RESPONSE])
    slow = coord.response_yesterday(house.devices[SLOW].id, yesterday)
    assert slow is not None and slow[5] > 50, "the slowing light had a slow day"
    dead = coord.data[DATA_DEVICES][house.devices[DEAD].id][DEV_RESPONSE]["days"][-1]
    assert dead[3] == dead[6] and dead[4] == 0, "every command to the dead light had no response"
    brief = "\n".join(coord._slow_to_respond_section())
    assert "Light 3 was slow to respond" in brief
    assert "Light 7 did not respond to" in brief
    assert "Light 0" not in brief
    # Device Sentinel's own part of a command, measured with the test's
    # own service call and state write around it, stays small.
    assert cost < 25, f"{cost:.2f} ms a command"


async def test_a_five_light_call_sends_five_events_with_one_context(hass: HomeAssistant, freezer):
    house = await _house(hass)
    five = house.lights[:5]
    await hass.services.async_call("light", "turn_on", {"entity_id": five}, blocking=True)
    freezer.tick(0.2)
    for entity in five:
        hass.states.async_set(entity, "on", context=house.calls[-1].context)
    await hass.async_block_till_done()
    assert len(house.events) == 5
    assert len({e["context_id"] for e in house.events}) == 1
    assert sorted(e["entity_id"] for e in house.events) == sorted(five)


async def test_quick_on_and_off_counts_only_the_last(hass: HomeAssistant, freezer):
    house = await _house(hass)
    for _ in range(20):
        await hass.services.async_call("light", "turn_on", {"entity_id": house.lights[0]}, blocking=True)
        freezer.tick(0.3)
        await hass.services.async_call("light", "turn_off", {"entity_id": house.lights[0]}, blocking=True)
        freezer.tick(0.3)
    await hass.async_block_till_done()
    assert [e["outcome"] for e in house.events] == ["superseded"] * 20
    assert house.coord.data[DATA_DEVICES][house.devices[0].id][DEV_RESPONSE] is None
    assert house.coord._resp_state()["pending"] == {}


async def test_a_flood_of_commands_holds_one_per_light(hass: HomeAssistant, freezer):
    """Ten thousand commands that are never answered: at most one waits
    per light, and each older one ends superseded."""
    house = await _house(hass)
    for n in range(10_000):
        entity = house.lights[n % LIGHTS]
        hass.states.async_set(entity, "off")
        await hass.services.async_call("light", "turn_on", {"entity_id": entity}, blocking=False)
    await hass.async_block_till_done()
    assert len(house.coord._resp_state()["pending"]) == LIGHTS
    assert sum(1 for e in house.events if e["outcome"] == "superseded") == 10_000 - LIGHTS


async def test_a_stall_is_inside_the_measurement_but_marked_by_nothing(hass: HomeAssistant, freezer):
    """A stall between the command and the report lengthens the reading;
    Device Sentinel cannot tell it apart, so the event carries both times
    and Latency Sentinel marks it from its own stall records."""
    house = await _house(hass)
    await _switch(hass, house, freezer, 0, 0.9)
    await hass.async_block_till_done()
    event = house.events[0]
    taken = (dt_util.parse_datetime(event["reported"]) - dt_util.parse_datetime(event["sent"])).total_seconds()
    assert round(taken, 2) == 0.9
    assert event["set_message"] is not None
