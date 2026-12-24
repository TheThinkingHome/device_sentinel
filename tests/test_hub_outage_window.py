# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_hub_outage_window.py, Version: 0.32.9 (2026-12-24)

"""A hub's outage and the devices its integration marks down on their own
timers (rules STACK-22, SIG-16).

From a tester's Tado house: the Internet Bridge pulled from its cable read
down 27 minutes later; six valves and thermostats read down 5 to 10
minutes before it, and five more the same second it came back, each back
5 minutes and 1 second after that. One outage, told as one row and one
alert. A valve whose batteries came out read down 17 minutes later and
back 5 minutes after they went back in, with the bridge up throughout.
"""

from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.device_sentinel.const import (
    ACTION_BACK_WITH_HUB,
    ACTION_NOT_BACK_WITH_HUB,
    ACTION_WITH_HUB,
    DATA_INCIDENTS,
    DATA_SHORT_DROPS,
    EVENT_RECOVERED,
    EVENT_WITHDRAWN,
    WITHDRAWN_REASON_HUB_DOWN,
)

from .helpers import record_events, setup_coordinator
from .outage_helpers import PIN, arm, past_grace, walk

DOMAIN = "tado"
HOME = "1234567"
HOUR = 3600.0
MINUTE = 60.0


def _house(hass):
    source = MockConfigEntry(domain=DOMAIN, title="Jenkins's Home")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    devices = dr.async_get(hass)
    reg = er.async_get(hass)
    bridge = devices.async_get_or_create(
        config_entry_id=source.entry_id, identifiers={(DOMAIN, "IB0189934080")},
        name="Internet Bridge", model="IB01", manufacturer="Tado",
    )
    ids = {"bridge": reg.async_get_or_create(
        "binary_sensor", DOMAIN, f"connection state IB0189934080 {HOME}", device_id=bridge.id,
        config_entry=source, entity_category=EntityCategory.DIAGNOSTIC,
    ).entity_id}
    found = {"bridge": bridge}
    for index, name in enumerate(("Hall TRV", "Kitchen TRV", "Ensuite TRV")):
        serial = f"VA19683120{index}"
        valve = devices.async_get_or_create(
            config_entry_id=source.entry_id, identifiers={(DOMAIN, serial)},
            name=name, model="VA02", manufacturer="Tado",
        )
        found[name] = devices.async_update_device(valve.id, via_device_id=bridge.id)
        ids[name] = reg.async_get_or_create(
            "binary_sensor", DOMAIN, f"connection state {serial} {HOME}", device_id=valve.id,
            config_entry=source, entity_category=EntityCategory.DIAGNOSTIC,
        ).entity_id
        ids[f"{name} battery"] = reg.async_get_or_create(
            "binary_sensor", DOMAIN, f"battery state {serial} {HOME}", device_id=valve.id,
            config_entry=source, entity_category=EntityCategory.DIAGNOSTIC,
        ).entity_id
    return found, ids


async def _ready(hass, freezer):
    freezer.move_to(PIN)
    dev, ids = _house(hass)
    for key, entity in ids.items():
        hass.states.async_set(entity, "unknown" if key.endswith("battery") else "on")
    coord = await setup_coordinator(hass)
    for name in ("Hall TRV", "Kitchen TRV", "Ensuite TRV"):
        arm(coord, dev[name].id, rhythm=HOUR)
    await hass.async_block_till_done()
    await past_grace(hass, freezer)
    for key, entity in ids.items():
        if key.endswith("battery"):
            hass.states.async_set(entity, "off")
    await hass.async_block_till_done()
    return coord, dev, ids


def _pushes(coord):
    got = []
    orig = coord.async_fire_events

    async def spy(events, *a, **k):
        got.extend(line for _family, line, recovery in events if not recovery)
        return await orig(events, *a, **k)

    coord.async_fire_events = spy
    return got


def _listed(coord, device_id):
    return any(item["device_id"] == device_id for item in coord.todo_items)


async def _held_due(hass):
    """Let every alert held for its wait come due. The hold is the longer
    of the device's own debounce, 17 minutes for an hourly device, and
    its hub's wait."""
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=30))
    await hass.async_block_till_done()


async def _set(hass, entity, value):
    hass.states.async_set(entity, value)
    await hass.async_block_till_done()


async def test_devices_down_before_and_after_the_bridge_are_one_row_and_one_alert(hass: HomeAssistant, freezer):
    """The tester's bridge test: two valves read down before the bridge, one
    the second it is back; one row for the bridge, one alert, no recovery
    told for a valve that never came back on its own."""
    coord, dev, ids = await _ready(hass, freezer)
    pushes = _pushes(coord)
    withdrawn = record_events(hass, EVENT_WITHDRAWN)
    recovered = record_events(hass, EVENT_RECOVERED)
    hall, kitchen, ensuite = (dev[n].id for n in ("Hall TRV", "Kitchen TRV", "Ensuite TRV"))

    await _set(hass, ids["Kitchen TRV"], "off")
    await walk(hass, freezer, 2 * MINUTE)
    item = next(i for i in coord.todo_items if i["device_id"] == kitchen)
    assert item["summary"].startswith("Kitchen TRV: Unavailable")
    assert ("Tado can mark a device down before its Internet Bridge, so if the bridge goes down "
            "in the next few minutes, this item will be updated.") in item["description"]
    await _set(hass, ids["Hall TRV"], "off")
    await walk(hass, freezer, 3 * MINUTE)
    assert _listed(coord, hall)
    assert not [line for line in pushes if "TRV" in line], "a valve's alert waits for its bridge"

    await _set(hass, ids["bridge"], "off")
    await walk(hass, freezer, 3 * MINUTE)
    assert not _listed(coord, kitchen) and not _listed(coord, hall), "both went under the bridge"
    bridge_row = next(i for i in coord.todo_items if i["device_id"] == dev["bridge"].id)
    assert bridge_row["summary"] == "Internet Bridge: Hub down"
    reasons = {(e.get("device_id"), e.get("reason")) for e in withdrawn}
    assert (kitchen, WITHDRAWN_REASON_HUB_DOWN) in reasons and (hall, WITHDRAWN_REASON_HUB_DOWN) in reasons
    actions = [r for r in coord.data[DATA_INCIDENTS] if r.get("cause") == ACTION_WITH_HUB]
    assert {r["device_id"] for r in actions} == {kitchen, hall}

    await walk(hass, freezer, 15 * MINUTE)
    await _set(hass, ids["bridge"], "on")
    await _set(hass, ids["Ensuite TRV"], "off")
    await walk(hass, freezer, 2 * MINUTE)
    for device in (hall, kitchen, ensuite):
        row = next(i for i in coord.todo_items if i["device_id"] == device)
        assert "Its hub came back at" in row["description"], row
    for name in ("Hall TRV", "Kitchen TRV", "Ensuite TRV"):
        await _set(hass, ids[name], "on")
    await walk(hass, freezer, 15 * MINUTE)
    await _held_due(hass)
    back = [r for r in coord.data[DATA_INCIDENTS] if r.get("cause") == ACTION_BACK_WITH_HUB]
    assert {r["device_id"] for r in back} == {hall, kitchen, ensuite}

    trv = [line for line in pushes if "TRV" in line]
    bridge = [line for line in pushes if "Internet Bridge" in line]
    assert trv == [], pushes
    assert bridge and all("Tado's Internet Bridge" in line for line in bridge), bridge
    assert not [e for e in recovered if e.get("device_id") in (hall, kitchen, ensuite)]
    assert not [i for i in coord.todo_items if i["device_id"] in (hall, kitchen, ensuite)]


async def test_a_valve_down_on_its_own_is_listed_at_once_and_alerted_after_the_wait(hass: HomeAssistant, freezer):
    """Batteries out with the bridge up: listed at once, the alert once
    the wait has passed, and the note gone then."""
    coord, dev, ids = await _ready(hass, freezer)
    pushes = _pushes(coord)
    hall = dev["Hall TRV"].id
    await _set(hass, ids["Hall TRV"], "off")
    await walk(hass, freezer, 2 * MINUTE)
    assert _listed(coord, hall)
    assert not [line for line in pushes if "Hall TRV" in line]
    await _held_due(hass)
    assert [line for line in pushes if "Hall TRV" in line], pushes
    await walk(hass, freezer, 13 * MINUTE)
    item = next(i for i in coord.todo_items if i["device_id"] == hall)
    assert "next few minutes" not in item["description"]


async def test_back_within_the_wait_sends_nothing(hass: HomeAssistant, freezer):
    """A valve back before its alert was due: nothing reaches the phone."""
    coord, dev, ids = await _ready(hass, freezer)
    pushes = _pushes(coord)
    await _set(hass, ids["Hall TRV"], "off")
    await walk(hass, freezer, 5 * MINUTE)
    await _set(hass, ids["Hall TRV"], "on")
    await walk(hass, freezer, 15 * MINUTE)
    await _held_due(hass)
    assert not [line for line in pushes if "Hall TRV" in line], pushes


async def test_a_device_broken_long_before_the_bridge_keeps_its_own_row(hass: HomeAssistant, freezer):
    """Down well before the bridge went: not the bridge's doing."""
    coord, dev, ids = await _ready(hass, freezer)
    hall = dev["Hall TRV"].id
    await _set(hass, ids["Hall TRV"], "off")
    await walk(hass, freezer, 30 * MINUTE)
    await _set(hass, ids["bridge"], "off")
    await walk(hass, freezer, 5 * MINUTE)
    assert _listed(coord, hall)


async def test_a_device_still_down_after_the_window_becomes_its_own_problem(hass: HomeAssistant, freezer):
    """Marked down with the bridge and never back: listed with no alert
    while the bridge's devices reconnect, then its own problem, with its
    alert, once 30 minutes have passed."""
    coord, dev, ids = await _ready(hass, freezer)
    pushes = _pushes(coord)
    hall = dev["Hall TRV"].id
    await _set(hass, ids["bridge"], "off")
    await walk(hass, freezer, 3 * MINUTE)
    await _set(hass, ids["Hall TRV"], "off")
    await walk(hass, freezer, 5 * MINUTE)
    assert not _listed(coord, hall)
    await _set(hass, ids["bridge"], "on")
    await walk(hass, freezer, 5 * MINUTE)
    row = next(i for i in coord.todo_items if i["device_id"] == hall)
    assert "; it may be slow to reconnect." in row["description"], row
    await walk(hass, freezer, 20 * MINUTE)
    assert not [line for line in pushes if "Hall TRV" in line], pushes
    await walk(hass, freezer, 7 * MINUTE)
    row = next(i for i in coord.todo_items if i["device_id"] == hall)
    assert row["summary"] == "Hall TRV: Unavailable" and "came back" not in row["description"], row
    assert [line for line in pushes if "Hall TRV" in line], pushes
    assert [r for r in coord.data[DATA_INCIDENTS]
            if r.get("device_id") == hall and r.get("cause") == ACTION_NOT_BACK_WITH_HUB]


async def test_no_short_drop_outs_behind_a_hub(hass: HomeAssistant, freezer):
    """A valve that drops and comes back twice has no short drop-outs: it
    reports no signal, and its outages are told as unavailable (rule
    SIG-16)."""
    coord, dev, ids = await _ready(hass, freezer)
    hall = dev["Hall TRV"].id
    for _ in range(2):
        await _set(hass, ids["Hall TRV"], "off")
        await walk(hass, freezer, 5 * MINUTE)
        await _set(hass, ids["Hall TRV"], "on")
        await walk(hass, freezer, 20 * MINUTE)
    assert not [r for r in coord.data.get(DATA_SHORT_DROPS) or [] if r.get("device_id") == hall]
    assert not coord.is_flapping(hall)
    assert coord.short_drops_of(hall) is None
    assert not [i for i in coord.todo_items if i["device_id"] == hall]


async def test_drop_outs_saved_before_the_update_stop_counting(hass: HomeAssistant, freezer):
    """Drop-outs an older release saved for a valve are not counted, and
    its short drop-outs item leaves the list (rule SIG-16)."""
    coord, dev, ids = await _ready(hass, freezer)
    hall = dev["Hall TRV"].id
    now = dt_util.utcnow().timestamp()
    coord.data.setdefault(DATA_SHORT_DROPS, []).extend([
        {"device_id": hall, "went": now - 3 * HOUR, "length": 300.0, "window": 1800.0,
         "signal_went": None, "signal_back": None, "signal_usual": None},
        {"device_id": hall, "went": now - 2 * HOUR, "length": 300.0, "window": 1800.0,
         "signal_went": None, "signal_back": None, "signal_usual": None},
    ])
    await walk(hass, freezer, 2 * MINUTE)
    assert not coord.is_flapping(hall)
    assert coord.short_drops_by_device([hall]) == {}
    assert not [i for i in coord.todo_items if i["device_id"] == hall]


async def test_the_bridge_keeps_its_own_drop_outs(hass: HomeAssistant, freezer):
    """The bridge itself is the one thing that can be seen: its drop-outs
    are counted."""
    coord, dev, ids = await _ready(hass, freezer)
    assert coord.drops_counted(dev["bridge"].id)
    assert not coord.drops_counted(dev["Hall TRV"].id)


async def test_the_bridge_page_says_why_an_alert_waits(hass: HomeAssistant, freezer):
    """The bridge's page names Tado, not Lutron, and carries the note."""
    coord, dev, ids = await _ready(hass, freezer)
    view = coord.hub_self_view(dev["bridge"].id, dt_util.utcnow().timestamp())
    assert view["integration"] == "Tado"
    assert view["note"] == (
        "When a Tado Internet Bridge loses its connection to the internet, Tado can report its devices "
        "down up to 10 minutes before the bridge. So when a Tado device is reported down, its phone "
        "alert waits while Device Sentinel makes sure the bridge is not the cause."
    )


async def test_a_valve_with_nothing_learned_still_waits_for_its_bridge(hass: HomeAssistant, freezer):
    """A Tado valve has no rhythm of its own to hold its alert by, so the
    bridge's wait is the whole hold: nothing at 13 minutes, sent by 15."""
    coord, dev, ids = await _ready(hass, freezer)
    coord._notification_delay = lambda _device_id: 0.0  # type: ignore[method-assign]
    pushes = _pushes(coord)
    await _set(hass, ids["Hall TRV"], "off")
    await walk(hass, freezer, MINUTE)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=12))
    await hass.async_block_till_done()
    assert not [line for line in pushes if "Hall TRV" in line], pushes
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=14))
    await hass.async_block_till_done()
    assert [line for line in pushes if "Hall TRV" in line], pushes


async def test_valves_marked_down_ten_minutes_before_the_bridge_are_the_bridges(hass: HomeAssistant, freezer):
    """The tester's own times: two valves read down at 14:10:01 and the
    bridge at 14:20:02, dated down at the next minute check. Both valves
    go under the bridge, and neither alert is sent."""
    coord, dev, ids = await _ready(hass, freezer)
    pushes = _pushes(coord)
    hall, kitchen = dev["Hall TRV"].id, dev["Kitchen TRV"].id
    await _set(hass, ids["Hall TRV"], "off")
    await _set(hass, ids["Kitchen TRV"], "off")
    await walk(hass, freezer, 10 * MINUTE + 1)
    await _set(hass, ids["bridge"], "off")
    await walk(hass, freezer, 3 * MINUTE)
    assert not _listed(coord, hall) and not _listed(coord, kitchen)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=1))
    await hass.async_block_till_done()
    assert not [line for line in pushes if "TRV" in line], pushes



async def test_back_ten_minutes_after_the_bridge_is_the_bridges_outage(hass: HomeAssistant, freezer):
    """The tester's second bridge test: a valve marked down the second the
    bridge came back, back 10 minutes later. Listed with no alert, then
    told as back after its hub, never as a recovery."""
    coord, dev, ids = await _ready(hass, freezer)
    pushes = _pushes(coord)
    recovered = record_events(hass, EVENT_RECOVERED)
    withdrawn = record_events(hass, EVENT_WITHDRAWN)
    kitchen = dev["Kitchen TRV"].id
    await _set(hass, ids["bridge"], "off")
    await walk(hass, freezer, 10 * MINUTE)
    await _set(hass, ids["bridge"], "on")
    await _set(hass, ids["Kitchen TRV"], "off")
    await walk(hass, freezer, 2 * MINUTE)
    row = next(i for i in coord.todo_items if i["device_id"] == kitchen)
    assert row["summary"] == "Kitchen TRV: Unavailable" and "Its hub came back at " in row["description"], row
    await walk(hass, freezer, 8 * MINUTE)
    await _set(hass, ids["Kitchen TRV"], "on")
    await walk(hass, freezer, 2 * MINUTE)
    await _held_due(hass)
    assert not _listed(coord, kitchen)
    assert not [line for line in pushes if "Kitchen TRV" in line], pushes
    assert not [e for e in recovered if e.get("device_id") == kitchen]
    assert (kitchen, WITHDRAWN_REASON_HUB_DOWN) in {(e.get("device_id"), e.get("reason")) for e in withdrawn}
    back = [r for r in coord.data[DATA_INCIDENTS]
            if r.get("device_id") == kitchen and r.get("cause") == ACTION_BACK_WITH_HUB]
    assert len(back) == 1
    # Timed from the minute check that saw the bridge back, so a minute
    # either way.
    assert coord._brief_phrase(back[0]) in ("came back 9m after its hub", "came back 10m after its hub")
    sentence = coord._compose_event(back[0])
    assert sentence.startswith("Kitchen TRV came back ") and " after its hub, at " in sentence, sentence


async def test_a_valve_down_just_before_the_bridge_waits_with_it(hass: HomeAssistant, freezer):
    """The tester's Kitchen Thermostat: down 49 seconds before the bridge
    was, its alert still held. It goes under the bridge, and once the
    bridge is back it waits for its devices with the rest."""
    coord, dev, ids = await _ready(hass, freezer)
    pushes = _pushes(coord)
    hall = dev["Hall TRV"].id
    await _set(hass, ids["Hall TRV"], "off")
    await walk(hass, freezer, 49)
    await _set(hass, ids["bridge"], "off")
    await walk(hass, freezer, 4 * MINUTE)
    assert not _listed(coord, hall)
    await _set(hass, ids["bridge"], "on")
    await walk(hass, freezer, 8 * MINUTE)
    row = next(i for i in coord.todo_items if i["device_id"] == hall)
    assert "Its hub came back at" in row["description"], row
    await _set(hass, ids["Hall TRV"], "on")
    await walk(hass, freezer, 2 * MINUTE)
    await _held_due(hass)
    assert not [line for line in pushes if "Hall TRV" in line], pushes


async def test_a_device_broken_before_the_bridge_gets_no_wait_after_it(hass: HomeAssistant, freezer):
    """Down well before the bridge went: after the bridge is back it reads
    plain unavailable, not as reconnecting."""
    coord, dev, ids = await _ready(hass, freezer)
    hall = dev["Hall TRV"].id
    await _set(hass, ids["Hall TRV"], "off")
    await walk(hass, freezer, 30 * MINUTE)
    await _set(hass, ids["bridge"], "off")
    await walk(hass, freezer, 5 * MINUTE)
    await _set(hass, ids["bridge"], "on")
    await walk(hass, freezer, 2 * MINUTE)
    row = next(i for i in coord.todo_items if i["device_id"] == hall)
    assert row["summary"] == "Hall TRV: Unavailable" and "came back" not in row["description"], row
    assert coord.hub_return_hold(hall, dt_util.utcnow().timestamp()) == 0.0


async def test_drops_with_the_bridge_are_not_repeat_offenders(hass: HomeAssistant, freezer):
    """Two bridge outages, a valve down with each: Repeat Offenders does not
    list it, since its hub explains both (rule BRIEF-09). The same valve
    down twice with the bridge up is listed."""
    coord, dev, ids = await _ready(hass, freezer)
    hall, kitchen = dev["Hall TRV"].id, dev["Kitchen TRV"].id
    for _ in range(2):
        await _set(hass, ids["Hall TRV"], "off")
        await walk(hass, freezer, 3 * MINUTE)
        await _set(hass, ids["bridge"], "off")
        await walk(hass, freezer, 10 * MINUTE)
        await _set(hass, ids["bridge"], "on")
        await walk(hass, freezer, 5 * MINUTE)
        await _set(hass, ids["Hall TRV"], "on")
        await walk(hass, freezer, 60 * MINUTE)
    for _ in range(2):
        await _set(hass, ids["Kitchen TRV"], "off")
        await walk(hass, freezer, 20 * MINUTE)
        await _set(hass, ids["Kitchen TRV"], "on")
        await walk(hass, freezer, 60 * MINUTE)
    listed = {row["device_id"] for row in coord._repeat_offender_rows(dt_util.utcnow().timestamp())}
    assert hall not in listed, listed
    assert kitchen in listed, listed
