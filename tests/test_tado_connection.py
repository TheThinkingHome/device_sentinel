# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_tado_connection.py, Version: 0.30.15 (2026-11-30)

"""Tado devices judged by their Connection State sensors (rules STACK-16,
STACK-17, WATCH-03, REC-05).

The layout of a Tado house, as a tester's files show it: an Internet
Bridge (IB01), each valve and the Extension Kit registered via it, each
with a Connection State sensor whose unique id is
`connection state <serial> <home id>`; each room a device of model
"Zone" with its own Connectivity sensor, and the home a device of model
"Home". The tester's diary: a valve unplugged read disconnected about
5 minutes later while its room was heating; the bridge unplugged read
disconnected in about 25 minutes while nothing was, and every room then
read disconnected while some valves went on reading connected.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DEV_FIRST_OBSERVED,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    FREEZE_CATEGORY_UNAVAILABLE,
    SET_ASIDE_GROUPING,
)

from .helpers import setup_coordinator
from .outage_helpers import PIN, arm, past_grace, walk

DOMAIN = "tado"
HOME = "1234567"
HOUR = 3600.0


def _house(hass):
    source = MockConfigEntry(domain=DOMAIN)
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    devices = dr.async_get(hass)
    reg = er.async_get(hass)
    bridge = devices.async_get_or_create(
        config_entry_id=source.entry_id, identifiers={(DOMAIN, "IB0189934080")},
        name="Internet Bridge", model="IB01", manufacturer="Tado",
    )
    valve = devices.async_get_or_create(
        config_entry_id=source.entry_id, identifiers={(DOMAIN, "VA1968312064")},
        name="Living Room Valve", model="VA02", manufacturer="Tado",
    )
    valve = devices.async_update_device(valve.id, via_device_id=bridge.id)
    room = devices.async_get_or_create(
        config_entry_id=source.entry_id, identifiers={(DOMAIN, f"{HOME} 1")},
        name="Living Room", model="Zone", manufacturer="Tado",
    )
    home = devices.async_get_or_create(
        config_entry_id=source.entry_id, identifiers={(DOMAIN, HOME)},
        name="Home", model="Home", manufacturer="Tado",
    )
    ids = {
        "bridge": reg.async_get_or_create(
            "binary_sensor", DOMAIN, f"connection state IB0189934080 {HOME}", device_id=bridge.id,
            config_entry=source, entity_category=EntityCategory.DIAGNOSTIC,
        ).entity_id,
        "valve": reg.async_get_or_create(
            "binary_sensor", DOMAIN, f"connection state VA1968312064 {HOME}", device_id=valve.id,
            config_entry=source, entity_category=EntityCategory.DIAGNOSTIC,
        ).entity_id,
        "battery": reg.async_get_or_create(
            "binary_sensor", DOMAIN, f"battery state VA1968312064 {HOME}", device_id=valve.id,
            config_entry=source, entity_category=EntityCategory.DIAGNOSTIC,
        ).entity_id,
        "room_link": reg.async_get_or_create(
            "binary_sensor", DOMAIN, f"link 1 {HOME}", device_id=room.id, config_entry=source,
        ).entity_id,
        "room_temp": reg.async_get_or_create(
            "sensor", DOMAIN, f"{HOME} 1 temperature", device_id=room.id, config_entry=source,
        ).entity_id,
        "home_weather": reg.async_get_or_create(
            "sensor", DOMAIN, f"{HOME} weather", device_id=home.id, config_entry=source,
        ).entity_id,
    }
    return {"bridge": bridge, "valve": valve, "room": room, "home": home}, ids


async def _ready(hass, freezer):
    freezer.move_to(PIN)
    dev, ids = _house(hass)
    for key, value in (("bridge", "on"), ("valve", "on"), ("battery", "unknown"), ("room_link", "on"),
                       ("room_temp", "20.5"), ("home_weather", "sunny")):
        hass.states.async_set(ids[key], value)
    coord = await setup_coordinator(hass)
    record = arm(coord, dev["valve"].id, rhythm=HOUR)
    await hass.async_block_till_done()
    await past_grace(hass, freezer)
    hass.states.async_set(ids["battery"], "off")  # the valve heard once
    await hass.async_block_till_done()
    assert record["last_activity"] is not None
    return coord, dev, ids, record


def _item(coord, device_id):
    return next((i for i in coord.todo_items if i["device_id"] == device_id), None)


async def test_a_disconnected_valve_is_listed_unavailable_at_once(hass: HomeAssistant, freezer):
    """Tado has already waited about 5 minutes before the sensor reads off,
    so the valve is listed at the next minute check, dated from the change,
    and recovers when the sensor reads on again (rule STACK-16)."""
    coord, dev, ids, record = await _ready(hass, freezer)
    went = dt_util.utcnow().timestamp()
    hass.states.async_set(ids["valve"], "off")
    await hass.async_block_till_done()
    await walk(hass, freezer, 61)
    assert record[DEV_FROZEN_CATEGORY] == FREEZE_CATEGORY_UNAVAILABLE
    assert went - 1 <= record[DEV_FROZEN_SINCE] <= went + 1
    hass.states.async_set(ids["valve"], "on")
    await hass.async_block_till_done()
    await walk(hass, freezer, 120)
    assert record[DEV_FROZEN_CATEGORY] is None


async def test_a_quiet_valve_is_never_called_frozen(hass: HomeAssistant, freezer):
    """A valve in a cold room says nothing for hours: with its sensor on,
    and with its sensor unreadable, it is never called frozen by its clock."""
    coord, dev, ids, record = await _ready(hass, freezer)
    assert coord._freeze_window(record) < 4 * HOUR
    await walk(hass, freezer, 12 * HOUR, step=600)
    assert record[DEV_FROZEN_CATEGORY] is None
    hass.states.async_set(ids["valve"], "unavailable")
    await hass.async_block_till_done()
    await walk(hass, freezer, 12 * HOUR, step=600)
    assert record[DEV_FROZEN_CATEGORY] is None, "an unreadable sensor gives no word, and no clock is used"


async def test_a_valve_is_never_called_never_reported(hass: HomeAssistant, freezer):
    coord, dev, ids, _record = await _ready(hass, freezer)
    record = coord.data[DATA_DEVICES][dev["valve"].id]
    record["event_count"] = 0
    record["last_activity"] = None
    record["daily_max"] = []
    record[DEV_FIRST_OBSERVED] = (dt_util.utcnow().replace(year=2026, month=9)).isoformat()
    hass.states.async_set(ids["valve"], "unavailable")
    await hass.async_block_till_done()
    await walk(hass, freezer, 3 * HOUR, step=600)
    assert record[DEV_FROZEN_CATEGORY] is None


async def test_the_bridge_down_is_one_row_and_its_valves_wait(hass: HomeAssistant, freezer):
    """The Internet Bridge disconnected: one row for the bridge, the valve
    that connects through it not listed even when its own sensor reads off,
    and judged again by its own sensor once the bridge is back (rule STACK-17)."""
    coord, dev, ids, record = await _ready(hass, freezer)
    bridge = dev["bridge"].id
    assert coord.is_hub(bridge) and coord.hub_of(dev["valve"].id) == bridge
    assert not coord.judged_by_hub(dev["valve"].id), "the valve keeps its own judgment while the bridge is up"
    hass.states.async_set(ids["bridge"], "off")
    hass.states.async_set(ids["valve"], "off")
    hass.states.async_set(ids["room_link"], "off")
    await hass.async_block_till_done()
    await walk(hass, freezer, 2 * HOUR, step=300)
    item = _item(coord, bridge)
    assert item is not None and "Hub down, 1 device that it controls" in item["summary"], item
    assert _item(coord, dev["valve"].id) is None and record[DEV_FROZEN_CATEGORY] is None
    hass.states.async_set(ids["bridge"], "on")
    await hass.async_block_till_done()
    await walk(hass, freezer, 120)
    assert _item(coord, bridge) is None
    assert record[DEV_FROZEN_CATEGORY] == FREEZE_CATEGORY_UNAVAILABLE, "its own sensor still reads off"


async def test_rooms_and_the_home_are_set_aside(hass: HomeAssistant, freezer):
    """A room reads disconnected whenever one of its devices does, so it
    would list one dead valve twice (rule WATCH-03)."""
    from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

    coord, dev, _ids, _record = await _ready(hass, freezer)
    for name in ("room", "home"):
        assert dev[name].id not in coord._watched, name
    assert dev["valve"].id in coord._watched and dev["bridge"].id in coord._watched
    data = await async_get_config_entry_diagnostics(hass, coord.entry)
    reasons = {row["device_id"]: row["reason"] for row in data["set_aside_devices"]}
    assert reasons[dev["room"].id] == SET_ASIDE_GROUPING == reasons[dev["home"].id]


async def test_a_switched_off_sensor_is_on_the_connection_card(hass: HomeAssistant, freezer):
    """A valve or bridge whose Connection State sensor is switched off gives
    no word at all, so the Connection Sensor Switched Off card names it, and
    Turn On switches it back on (rule REC-05)."""
    coord, dev, ids, _record = await _ready(hass, freezer)
    reg = er.async_get(hass)
    for key in ("valve", "bridge"):
        reg.async_update_entity(ids[key], disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    coord._rebuild_registry_view()
    card = next(card for card in coord.device_recommendations() if card["kind"] == "hub_link_off")
    assert card["title"] == "Connection Sensor Switched Off" and card["simple"] is True
    assert {row["device_id"] for row in card["devices"]} == {dev["valve"].id, dev["bridge"].id}
    assert "behind" not in card["body"]
    assert coord.page_turn_on(dev["valve"].id, "hub_link") == 1
    assert reg.async_get(ids["valve"]).disabled_by is None
    assert reg.async_get(ids["battery"]).disabled_by is None


async def test_a_valves_page_says_it_is_judged_by_its_connection(hass: HomeAssistant, freezer):
    """No freeze window and no Slow Reporting card for a device never
    judged by its clock (rules STACK-20, REC-06)."""
    coord, dev, _ids, _record = await _ready(hass, freezer)
    assert coord._judged_by(dev["valve"].id) == {"how": "connection"}
    assert coord._slow_reporter(dev["valve"].id) is False
