# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_todo.py, Version: 0.30.16 (2026-12-01)

"""The problem list: one item per device, maintained by the sync
(rules LIST-01, LIST-03, LIST-05, LIST-06, LIST-07, NOTE-12).

The todo entity is where a person reads trouble devices. The
detection-to-todo sync alone maintains it: one item per device keyed by
device_id however many detections tag it, added on first appearance,
its text following the kinds as they come and go, deleted the moment
the last clears. A person can check an item to acknowledge it (it stays,
marked done, its check time untouched by the sync) or hand-delete it (a
still-troubled device is re-added fresh next sync). Every addition lands
in the bounded journal. This file holds the entity surface, the sync
lifecycle, the bus events, and the real-plumbing wiring.
"""

import random
import re
from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_INCIDENTS,
    DATA_TODO_JOURNAL,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_LOW,
    DEV_BATTERY_SINCE,
    DEV_BATTERY_VALUE,
    DEV_DAILY_MAX,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    DEV_LAST_ACTIVITY,
    EVENT_ACKNOWLEDGED,
    EVENT_FAULT,
    EVENT_RECOVERED,
    FREEZE_ARMING_DAYS,
    FREEZE_CATEGORY_FROZEN,
    FREEZE_CATEGORY_UNAVAILABLE,
    INC_EVENT,
    INCIDENT_OPENED,
    STARTUP_GRACE_SECONDS,
    TODO_JOURNAL_KEEP,
    TODO_KIND_FALLING_BATTERY,
    TODO_KIND_FROZEN,
    TODO_KIND_LOW_BATTERY,
    TODO_KIND_UNAVAILABLE,
    UNASSIGNED_AREA,
)
from custom_components.device_sentinel.normalise import repair_tables
from tests.helpers import record_events, register_device, settle_parked, setup_coordinator, setup_entry

# A real moment for the fixtures' stamps: the storage check refuses
# a time before 2020 as impossible (rule STOR-07).
TIME_BASE = 1_780_000_000.0

DOMAIN = "device_sentinel"
LIST_ENTITY = "todo.device_sentinel_problem_list"



# A recorded battery moved down to end at 21.5 percent: steady, then
# speeding up.
SPEEDING = [round(level - 36.0, 1) for level in [
    73.5, 74.0, 74.0, 74.0, 74.5, 74.5, 75.0, 74.5, 74.5, 74.5, 74.5, 74.5,
    74.0, 74.0, 74.0, 74.0, 72.5, 73.0, 72.5, 72.5, 72.5, 72.0, 70.5, 70.0,
    68.5, 67.0, 67.5, 67.5, 65.0, 65.5, 65.0, 64.5, 63.0, 61.5, 60.5, 59.5,
    58.0, 57.5, 57.5]]

def _register_device(hass, uid: str, name: str, battery: bool = False):
    """A device with a plain sensor and, optionally, a battery entity.

    Returns (device, entity_ids) where entity_ids is a dict with a
    "plain" key and, when battery is set, a "pct" key, matching the
    shape the sync tests drive.
    """
    source = MockConfigEntry(domain="test", title="Source")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("test", uid)},
        name=name,
    )
    ent_reg = er.async_get(hass)
    plain = ent_reg.async_get_or_create(
        "sensor", "test", f"{uid}_0",
        device_id=device.id, config_entry=source,
    )
    entity_ids = {"plain": plain.entity_id}
    if battery:
        pct = ent_reg.async_get_or_create(
            "sensor", "test", f"{uid}_pct",
            device_id=device.id, config_entry=source,
            original_device_class="battery",
        )
        entity_ids["pct"] = pct.entity_id
    return device, entity_ids


def _freeze(coord, device_id, since=1_780_000_000.0,
            category=FREEZE_CATEGORY_FROZEN):
    """Plant a stored down verdict the sync reads as a freeze-family
    input, with an armed rhythm and a past clock so a reload's
    judgment re-derives the same verdict (the reboot-survival path)."""
    record = coord.data["devices"][device_id]
    record[DEV_DAILY_MAX] = [3600.0] * (FREEZE_ARMING_DAYS + 2)
    record[DEV_LAST_ACTIVITY] = since - 10.0
    record[DEV_FROZEN_CATEGORY] = category
    record[DEV_FROZEN_SINCE] = since


def _clear_freeze(coord, device_id):
    record = coord.data["devices"][device_id]
    record[DEV_FROZEN_CATEGORY] = None
    record[DEV_FROZEN_SINCE] = None


def _battery_low(coord, device_id, level=14.0,
                 since="2026-07-20T15:02:00+00:00"):
    record = coord.data["devices"][device_id]
    record[DEV_BATTERY_LOW] = True
    record[DEV_BATTERY_VALUE] = level
    record[DEV_BATTERY_SINCE] = since


def _item_for(coord, device_id):
    for record in coord.todo_items:
        if record["device_id"] == device_id:
            return record
    return None


async def _items(hass):
    result = await hass.services.async_call(
        "todo", "get_items", {"entity_id": LIST_ENTITY},
        blocking=True, return_response=True,
    )
    return result[LIST_ENTITY]["items"]


# ------------------------------------------------- the entity surface

async def test_list_exists_and_starts_empty(hass: HomeAssistant):
    await setup_entry(hass)
    state = hass.states.get(LIST_ENTITY)
    assert state is not None
    assert state.state == "0"
    assert await _items(hass) == []


async def test_add_item_is_rejected(hass: HomeAssistant):
    """No add box, no add service: detections alone fill the list."""
    await setup_entry(hass)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "todo", "add_item",
            {"entity_id": LIST_ENTITY, "item": "Buy AA batteries"},
            blocking=True,
        )
    assert await _items(hass) == []


async def test_check_acknowledges_and_delete_removes(hass: HomeAssistant):
    device, eids = _register_device(hass, "t1", "Attic Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "21.5")
    _freeze(coord, device.id)
    coord._sync_problem_list()
    await hass.async_block_till_done()

    items = await _items(hass)
    assert len(items) == 1
    assert items[0]["summary"] == "Attic Sensor: stopped reporting"

    # Checking acknowledges: the item stays, marked completed.
    await hass.services.async_call(
        "todo", "update_item",
        {
            "entity_id": LIST_ENTITY,
            "item": items[0]["uid"],
            "status": "completed",
        },
        blocking=True,
    )
    await hass.async_block_till_done()
    assert coord.todo_items[0]["status"] == "completed"
    assert coord.todo_items[0]["acked_at"] is not None
    assert len(coord.todo_items) == 1  # checking never removes

    # A sync pass leaves the acknowledgment alone.
    coord._sync_problem_list()
    assert coord.todo_items[0]["status"] == "completed"

    # Hand-deleting removes it now; the device is still frozen, so
    # the next sync re-adds it fresh: the hard un-acknowledge.
    await hass.services.async_call(
        "todo", "remove_item",
        {"entity_id": LIST_ENTITY, "item": items[0]["uid"]},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert coord.todo_items == []
    coord._sync_problem_list()
    assert len(coord.todo_items) == 1
    assert coord.todo_items[0]["status"] == "needs_action"


async def test_a_missing_status_does_not_reopen_an_item(
    hass: HomeAssistant,
):
    """A status Home Assistant did not send is not needs_action.

    The coordinator ignores a status of None, and the entity must not
    fold None into needs_action before that guard sees it, or a
    caller updating text alone would throw away an acknowledgment
    (rule LIST-03).
    """
    from homeassistant.components.todo import TodoItem

    device, eids = _register_device(hass, "t9", "Guard Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "21.5")
    _freeze(coord, device.id)
    coord._sync_problem_list()
    await hass.async_block_till_done()

    uid = coord.todo_items[0]["uid"]
    await coord.async_todo_update(uid=uid, status="completed")
    acked = coord.todo_items[0]["acked_at"]
    assert acked is not None

    entity = hass.data["entity_components"]["todo"].get_entity(
        LIST_ENTITY
    )
    await entity.async_update_todo_item(
        TodoItem(uid=uid, summary="anything", status=None)
    )

    assert coord.todo_items[0]["status"] == "completed"
    assert coord.todo_items[0]["acked_at"] == acked


async def test_a_hand_deletion_does_not_orphan_a_live_episode(
    hass: HomeAssistant,
):
    """Each opening pairs with its own recovery.

    The brief matches each opening to its recovery on a key of device
    and kind. A second opening on a key that already has one pending
    must not overwrite the entry, or the real opening is orphaned and
    rendered as a fault that never resolved, while the spurious one
    pairs with the eventual recovery.
    """
    device, eids = _register_device(hass, "t8", "Episode Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "21.5")
    _freeze(coord, device.id)
    coord._sync_problem_list()

    uid = coord.todo_items[0]["uid"]
    await coord.async_todo_delete([uid])
    coord._sync_problem_list()

    # The device recovers for real.
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_FROZEN_CATEGORY] = None
    record[DEV_FROZEN_SINCE] = None
    coord._sync_problem_list()
    await settle_parked(hass, coord)

    units = coord._pair_incidents(coord.data[DATA_INCIDENTS])
    unpaired = [
        first
        for first, second in units
        if second is None and first[INC_EVENT] == INCIDENT_OPENED
    ]
    assert unpaired == [], "the real opening was orphaned"


async def test_items_survive_reload(hass: HomeAssistant):
    """An acknowledged item rides the reload: still listed, still
    checked, same since. The reboot-survival proof at bench scale."""
    device, eids = _register_device(hass, "t2", "Cellar Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "7")
    _freeze(coord, device.id, since=TIME_BASE + 2_000_000.0)
    coord._sync_problem_list()
    await hass.async_block_till_done()
    uid = coord.todo_items[0]["uid"]
    await coord.async_todo_update(uid=uid, status="completed")
    await hass.async_block_till_done()

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    coord2 = entry.runtime_data
    # The frozen verdict survives in storage, the setup judgment
    # rebuilds the detection, and the sync keeps the same item.
    assert len(coord2.todo_items) == 1
    record = coord2.todo_items[0]
    assert record["status"] == "completed"
    assert record["device_id"] == device.id
    assert record["kinds"][FREEZE_CATEGORY_FROZEN] == TIME_BASE + 2_000_000.0
    # The entity state counts open items, so a list whose only item
    # is acknowledged reads zero: nothing needs action.
    assert hass.states.get(LIST_ENTITY).state == "0"


# ------------------------------------------- the detection-to-todo sync

async def test_detection_adds_and_recovery_deletes(hass: HomeAssistant):
    """The core lifecycle: appear on detection, go on recovery."""
    device, eids = _register_device(hass, "s1", "Presence Guest")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "on")

    _freeze(coord, device.id)
    coord._sync_problem_list()
    item = _item_for(coord, device.id)
    assert item is not None
    assert item["summary"] == "Presence Guest: stopped reporting"
    assert item["sort_name"] == "Presence Guest"
    assert item["status"] == "needs_action"
    assert item["kinds"] == {FREEZE_CATEGORY_FROZEN: 1_780_000_000.0}

    _clear_freeze(coord, device.id)
    coord._sync_problem_list()
    await settle_parked(hass, coord)
    assert _item_for(coord, device.id) is None


async def test_one_item_per_device_across_lists(hass: HomeAssistant):
    """A device frozen and battery-low carries two kinds, one item,
    the name front and center, freeze first then battery."""
    device, eids = _register_device(hass, "s2", "FJ40 Vibration",
                                    battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "on")

    _freeze(coord, device.id, category=FREEZE_CATEGORY_UNAVAILABLE)
    _battery_low(coord, device.id, level=14.0)
    coord._sync_problem_list()

    assert len(coord.todo_items) == 1
    item = _item_for(coord, device.id)
    assert item["summary"] == "FJ40 Vibration: unavailable, battery 14%, crossed the threshold on Jul 20, replace or recharge it"
    assert set(item["kinds"]) == {
        FREEZE_CATEGORY_UNAVAILABLE, TODO_KIND_LOW_BATTERY,
    }
    # The battery since came through as epoch seconds.
    assert isinstance(item["kinds"][TODO_KIND_LOW_BATTERY], float)
    assert "since" in (item["description"] or "")


async def test_kind_joins_and_leaves_one_item(hass: HomeAssistant):
    """A second kind updates the item in place; losing one kind while
    another remains updates the text and keeps the item."""
    device, eids = _register_device(hass, "s3", "Laundry Leak",
                                    battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "on")

    _freeze(coord, device.id)
    coord._sync_problem_list()
    uid = _item_for(coord, device.id)["uid"]

    _battery_low(coord, device.id, level=9.0)
    coord._sync_problem_list()
    item = _item_for(coord, device.id)
    assert item["uid"] == uid  # same item, not a duplicate
    assert item["summary"] == "Laundry Leak: stopped reporting, battery 9%, crossed the threshold on Jul 20, replace or recharge it"

    _clear_freeze(coord, device.id)
    coord._sync_problem_list()
    item = _item_for(coord, device.id)
    assert item["uid"] == uid
    assert item["summary"] == "Laundry Leak: battery 9%, crossed the threshold on Jul 20, replace or recharge it"
    assert list(item["kinds"]) == [TODO_KIND_LOW_BATTERY]


async def test_acknowledged_item_updates_and_recovers(
    hass: HomeAssistant,
):
    """The FJ40 rule: an acknowledged item stays acknowledged through
    kind changes, keeps its check time, and only recovery deletes
    it."""
    device, eids = _register_device(hass, "s4", "Truck Sensor",
                                    battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "on")

    _freeze(coord, device.id)
    coord._sync_problem_list()
    uid = _item_for(coord, device.id)["uid"]
    await coord.async_todo_update(uid=uid, status="completed")
    acked_at = _item_for(coord, device.id)["acked_at"]
    assert acked_at is not None

    # A new kind arrives: the item updates, stays acknowledged.
    _battery_low(coord, device.id)
    coord._sync_problem_list()
    item = _item_for(coord, device.id)
    assert item["status"] == "completed"
    assert item["acked_at"] == acked_at
    assert "battery" in item["summary"]

    # Full recovery deletes it, acknowledged or not.
    _clear_freeze(coord, device.id)
    coord.data["devices"][device.id][DEV_BATTERY_LOW] = False
    coord._sync_problem_list()
    await settle_parked(hass, coord)
    assert _item_for(coord, device.id) is None


async def test_display_order_two_blocks(hass: HomeAssistant):
    """Open items alphabetical; acknowledged after them in the order
    checked, oldest first."""
    d1, e1 = _register_device(hass, "s5a", "Zebra Sensor")
    d2, e2 = _register_device(hass, "s5b", "Apple Sensor")
    d3, e3 = _register_device(hass, "s5c", "Mango Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    for eids in (e1, e2, e3):
        hass.states.async_set(eids["plain"], "on")
    for device in (d1, d2, d3):
        _freeze(coord, device.id)
    coord._sync_problem_list()

    # Check Zebra first, then Apple: acknowledged order is check
    # order, not the alphabet.
    await coord.async_todo_update(
        uid=_item_for(coord, d1.id)["uid"], status="completed"
    )
    await coord.async_todo_update(
        uid=_item_for(coord, d2.id)["uid"], status="completed"
    )
    names = [r["sort_name"] for r in coord.todo_items]
    assert names == ["Mango Sensor", "Zebra Sensor", "Apple Sensor"]


async def test_journal_on_addition(hass: HomeAssistant):
    """Every addition lands in the journal, once (rule LIST-05)."""
    device, eids = _register_device(hass, "s6", "Porch Motion",
                                    battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "on")

    _freeze(coord, device.id)
    coord._sync_problem_list()
    _battery_low(coord, device.id)
    coord._sync_problem_list()
    await hass.async_block_till_done()

    journal = coord.data[DATA_TODO_JOURNAL]
    kinds = [(e["name"], e["kind"]) for e in journal]
    assert ("Porch Motion", FREEZE_CATEGORY_FROZEN) in kinds
    assert ("Porch Motion", TODO_KIND_LOW_BATTERY) in kinds
    # A clean pass adds nothing.
    before = len(journal)
    coord._sync_problem_list()
    assert len(coord.data[DATA_TODO_JOURNAL]) == before


async def test_battery_flip_syncs_without_a_tick(hass: HomeAssistant):
    """The live path: a battery crossing the line lists the device in
    the same evaluation, no render tick needed."""
    device, eids = _register_device(hass, "s7", "Door Contact",
                                    battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    # Battery mechanics, not restart behavior: the startup window
    # the harness opens is shut so flags apply at once (rule BAT-03).
    coord._grace_until = 0.0
    hass.states.async_set(eids["plain"], "on")

    hass.states.async_set(eids["pct"], "14")
    coord._evaluate_battery(device.id)
    item = _item_for(coord, device.id)
    assert item is not None
    assert re.fullmatch(r"Door Contact: battery 14%" + r", crossed the threshold on [A-Z][a-z]{2} \d{1,2}, replace or recharge it", item["summary"]), item["summary"]

    # A new cell: 35 would still be the tired one (rule BAT-03).
    hass.states.async_set(eids["pct"], "60")
    coord._evaluate_battery(device.id)
    await settle_parked(hass, coord)
    assert _item_for(coord, device.id) is None


async def test_setup_purges_hand_typed_items(hass: HomeAssistant):
    """A hand-typed item with no device_id is purged at setup; engine
    items gain the new fields in place (rule LIST-01)."""
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord.data["todo_items"] = [
        {"uid": "hand1", "summary": "Buy AA batteries",
         "description": None, "status": "needs_action",
         "sort_name": "Buy AA batteries", "kind": None, "ours": False},
    ]
    await coord._store.async_save(coord.data)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.todo_items == []


# --------------------------------------------- the real-plumbing wiring

async def test_tick_carries_a_freeze_into_the_list(
    hass: HomeAssistant, freezer
):
    """End to end on HA's own timer: a device with an armed rhythm
    goes silent, the render tick judges it frozen and the same tick
    lists it, with no test code calling the machinery directly."""
    device, eids = _register_device(hass, "t1w", "Tick Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    # Past the startup grace, where a first value is the device's own.
    coord._grace_until = 0.0
    hass.states.async_set(eids["plain"], "1")
    await hass.async_block_till_done()

    # Arm the rhythm: an hourly reporter, learned past the gate. The
    # last activity is real (the state write above); the window is an
    # hour, so silence beyond it must fire on a natural tick.
    record = coord.data["devices"][device.id]
    record[DEV_DAILY_MAX] = [3600.0] * (FREEZE_ARMING_DAYS + 2)

    # Leave the startup grace, then go silent far past the window.
    freezer.tick(timedelta(seconds=STARTUP_GRACE_SECONDS + 5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _item_for(coord, device.id) is None  # inside its window

    freezer.tick(timedelta(hours=4))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    item = _item_for(coord, device.id)
    assert item is not None
    assert "Tick Sensor" in item["summary"]
    assert item["status"] == "needs_action"


async def test_option_exclusion_clears_the_item(hass: HomeAssistant):
    """Through the real path: excluding a listed device by updating
    the entry's options deletes its item via the update listener, no
    direct sync call."""
    device, eids = _register_device(hass, "o1", "Excluded Later")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "21.5")

    record = coord.data["devices"][device.id]
    record[DEV_DAILY_MAX] = [3600.0] * (FREEZE_ARMING_DAYS + 2)
    record[DEV_LAST_ACTIVITY] = (
        dt_util.utcnow().timestamp() - 8 * 3600
    )
    # Past the startup grace, inside which nothing is judged or
    # pushed (rule WATCH-10); this test is not about a start.
    coord._grace_until = 0.0
    coord._judge_all_devices()
    coord._sync_problem_list()
    assert _item_for(coord, device.id) is not None

    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "muted_devices": [device.id]}
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert _item_for(coord, device.id) is None


async def test_journal_cap_evicts_only_the_oldest(hass: HomeAssistant):
    """Entry 101 evicts entry 1 and nothing else; the bound holds at
    exactly TODO_JOURNAL_KEEP."""
    entry = await setup_entry(hass)
    coord = entry.runtime_data

    for n in range(TODO_JOURNAL_KEEP + 1):
        coord._journal_addition(f"dev{n}", f"Device {n}", "frozen")

    journal = coord.data[DATA_TODO_JOURNAL]
    assert len(journal) == TODO_JOURNAL_KEEP
    names = [e["name"] for e in journal]
    assert "Device 0" not in names          # the oldest, evicted
    assert names[0] == "Device 1"           # order preserved
    assert names[-1] == f"Device {TODO_JOURNAL_KEEP}"


async def test_a_falling_cell_reaches_the_problem_list(
    hass: HomeAssistant,
):
    """Low is a level that has been crossed; falling is one that is
    going to be, and the two rarely name the same device. The forecast
    is worth a person's attention on its own, so it reaches the list
    like any other kind rather than living only on a report they may
    never open (rule BAT-14).

    It reads as a warning rather than a fault, because the cell is
    working: what is wrong is where it is heading.
    """
    device, eids = _register_device(hass, "bf1", "Falling Cell",
                                    battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "on")

    record = coord.data["devices"][device.id]
    # Speeding up, the only fall that reaches the list: a steady one is
    # a battery to watch (rule BAT-14).
    record[DEV_BATTERY_DAILY] = list(SPEEDING)
    record[DEV_BATTERY_VALUE] = SPEEDING[-1]
    coord._sync_problem_list()

    item = _item_for(coord, device.id)
    assert item is not None
    # The time left runs to the 20 percent threshold of a battery whose type is not set (rules BAT-03, BAT-13).
    assert item["summary"] == (
        "Falling Cell: battery decay is accelerating, reaches 20% in under a week"
    )


async def test_low_and_falling_read_as_one_line(
    hass: HomeAssistant,
):
    """One device, one item, one line: the level then where it is
    heading, rather than two phrases stacked (rule BAT-14)."""
    device, eids = _register_device(hass, "bf2", "Dying Cell",
                                    battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "on")

    summary, _description = coord._problem_item_text(
        "Dying Cell",
        {TODO_KIND_LOW_BATTERY: None, TODO_KIND_FALLING_BATTERY: None},
        16.0,
        "decay is accelerating, empty in about 2 weeks",
    )
    assert summary == (
        "Dying Cell: battery 16%, crossed the threshold, decay is accelerating, empty in about 2 weeks, "
        "replace or recharge it"
    )


async def test_the_falling_kind_keeps_an_acknowledgment(
    hass: HomeAssistant,
):
    """Acknowledging silences the phone and not the record, so a person
    who ticked off a forecast still watches it come true on the list:
    the item stays, gains the level, and says nothing further to anyone
    (rule NOTE-08).

    Acknowledging a forecast does not acknowledge the event it
    forecasts, and it does not need to: the item is still there.
    """
    device, eids = _register_device(hass, "bf3", "Watched Cell",
                                    battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eids["plain"], "on")

    record = coord.data["devices"][device.id]
    # Speeding up, the only fall that reaches the list: a steady one is
    # a battery to watch (rule BAT-14).
    record[DEV_BATTERY_DAILY] = list(SPEEDING)
    record[DEV_BATTERY_VALUE] = SPEEDING[-1]
    coord._sync_problem_list()
    uid = _item_for(coord, device.id)["uid"]
    await coord.async_todo_update(uid=uid, status="completed")
    acked_at = _item_for(coord, device.id)["acked_at"]
    assert acked_at is not None

    # The cell crosses the threshold. The item gains the level and
    # stays acknowledged.
    _battery_low(coord, device.id)
    coord._sync_problem_list()
    item = _item_for(coord, device.id)
    assert item["status"] == "completed"
    assert item["acked_at"] == acked_at
    assert "battery" in item["summary"]


async def test_the_falling_line_says_what_is_empty(
    hass: HomeAssistant,
):
    """The item may carry the forecast and nothing else, and "Door 2nd
    Bedroom: empty in about 2 weeks" beside "Soil Irrigation: battery
    0%" leaves a reader to guess what is empty. It reads once when both
    kinds are present, because the level clause ahead of it has already
    said the word (rule BAT-14).
    """
    coord = await setup_coordinator(hass)

    alone, _ = coord._problem_item_text(
        "Falling Cell",
        {TODO_KIND_FALLING_BATTERY: None},
        None,
        "decay is accelerating, empty in about 2 weeks",
    )
    assert alone == "Falling Cell: battery decay is accelerating, empty in about 2 weeks"

    both, _ = coord._problem_item_text(
        "Dying Cell",
        {TODO_KIND_LOW_BATTERY: None, TODO_KIND_FALLING_BATTERY: None},
        16.0,
        "decay is accelerating, empty in about 2 weeks",
    )
    assert both == (
        "Dying Cell: battery 16%, crossed the threshold, decay is accelerating, empty in about 2 weeks, "
        "replace or recharge it"
    )
    assert both.count("battery") == 1

    # No projection yet, so it says the direction without a time.
    vague, _ = coord._problem_item_text(
        "Vague Cell", {TODO_KIND_FALLING_BATTERY: None}, None, None
    )
    assert vague == "Vague Cell: battery decay is accelerating"


# --------------------------------------------------------- bus events


def _listen(hass, event_type):
    """Collect every event of one type, in order."""
    return record_events(hass, event_type)


async def test_a_fault_fires_once_on_the_transition(hass: HomeAssistant):
    """The event rides the problem-list boundary, not the verdict.

    That boundary already carries the debounce and the collapse, so an
    automation gets the same filtering a person gets (rule NOTE-12). It
    fires when the line appears and stays quiet while it stands.
    """
    device, eids = _register_device(hass, "e1", "Attic Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = 0.0
    faults = _listen(hass, EVENT_FAULT)
    hass.states.async_set(eids["plain"], "21.5")
    _freeze(coord, device.id)
    coord._sync_problem_list()
    await hass.async_block_till_done()

    assert len(faults) == 1, faults
    payload = faults[0]
    assert payload["device_id"] == device.id
    assert payload["name"] == "Attic Sensor"
    assert payload["kinds"] == [TODO_KIND_FROZEN]
    assert payload["renewed"] is False
    assert payload["area"] == UNASSIGNED_AREA

    # Re-evaluating the same standing fault says nothing more.
    coord._sync_problem_list()
    coord._sync_problem_list()
    await hass.async_block_till_done()
    assert len(faults) == 1, faults


async def test_the_since_stamp_is_timezone_aware(hass: HomeAssistant):
    """An automation comparing it to now() needs the offset."""
    device, eids = _register_device(hass, "e2", "Attic Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = 0.0
    faults = _listen(hass, EVENT_FAULT)
    hass.states.async_set(eids["plain"], "21.5")
    _freeze(coord, device.id)
    coord._sync_problem_list()
    await hass.async_block_till_done()

    parsed = dt_util.parse_datetime(faults[0]["since"])
    assert parsed is not None and parsed.tzinfo is not None


async def test_nothing_fires_during_the_startup_grace(hass: HomeAssistant):
    """Everything reports at once on a restart and none of it is news
    (rule NOTE-12)."""
    device, eids = _register_device(hass, "e3", "Attic Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = dt_util.utcnow().timestamp() + 300.0
    faults = _listen(hass, EVENT_FAULT)
    hass.states.async_set(eids["plain"], "21.5")
    _freeze(coord, device.id)
    coord._sync_problem_list()
    await hass.async_block_till_done()
    assert faults == []

    # And it is announced once the grace ends, rather than lost.
    coord._grace_until = 0.0
    _clear_freeze(coord, device.id)
    coord._sync_problem_list()
    await settle_parked(hass, coord)
    _freeze(coord, device.id, since=TIME_BASE + 2_000_000.0)
    coord._sync_problem_list()
    await hass.async_block_till_done()
    assert len(faults) == 1, faults


async def test_a_recovery_names_the_kind_and_how_it_ended(
    hass: HomeAssistant,
):
    device, eids = _register_device(hass, "e4", "Attic Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = 0.0
    recovered = _listen(hass, EVENT_RECOVERED)
    hass.states.async_set(eids["plain"], "21.5")
    _freeze(coord, device.id)
    coord._sync_problem_list()
    await hass.async_block_till_done()

    _clear_freeze(coord, device.id)
    coord._sync_problem_list()
    await settle_parked(hass, coord)
    await hass.async_block_till_done()

    assert len(recovered) == 1, recovered
    payload = recovered[0]
    assert payload["kind"] == TODO_KIND_FROZEN
    assert payload["device_id"] == device.id
    assert payload["down_for"] is not None
    # Three values, and unknown when nobody knows.
    assert payload["resolved_by"] in {"self", "intervention", "unknown"}


async def test_ticking_fires_and_unticking_renews_the_fault(
    hass: HomeAssistant,
):
    """Unticking has no event of its own: it is the soft
    un-acknowledge, so the fault fires again carrying renewed and an
    automation needs no knowledge of acknowledgment (rule NOTE-12)."""
    device, eids = _register_device(hass, "e5", "Attic Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = 0.0
    faults = _listen(hass, EVENT_FAULT)
    acked = _listen(hass, EVENT_ACKNOWLEDGED)
    hass.states.async_set(eids["plain"], "21.5")
    _freeze(coord, device.id)
    coord._sync_problem_list()
    await hass.async_block_till_done()
    items = await _items(hass)

    await hass.services.async_call(
        "todo", "update_item",
        {"entity_id": LIST_ENTITY, "item": items[0]["uid"],
         "status": "completed"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert len(acked) == 1, acked
    assert acked[0]["kinds"] == [TODO_KIND_FROZEN]
    assert len(faults) == 1, "ticking must not re-announce the fault"

    await hass.services.async_call(
        "todo", "update_item",
        {"entity_id": LIST_ENTITY, "item": items[0]["uid"],
         "status": "needs_action"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert len(faults) == 2, faults
    assert faults[-1]["renewed"] is True
    assert len(acked) == 1, "unticking has no acknowledged event"


async def test_two_faults_at_once_fire_one_event_worst_first(
    hass: HomeAssistant,
):
    """One line per device holds on the bus as well as on the screen.

    _journal_addition runs once per kind, so firing there would give
    this device two events. The fire point is after the kind map has
    settled, and kinds[0] is the headline (rule NOTE-12).
    """
    device, eids = _register_device(hass, "e6", "Attic Sensor", battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    # Battery mechanics, not restart behavior: the startup window
    # the harness opens is shut so flags apply at once (rule BAT-03).
    coord._grace_until = 0.0
    coord._grace_until = 0.0
    faults = _listen(hass, EVENT_FAULT)
    # Both faults are staged behind the grace, so they land in one
    # sync pass. Set them the other way round and the battery reading
    # itself makes the device alive, which clears the freeze: a device
    # reporting its cell is not an unavailable device.
    coord._grace_until = dt_util.utcnow().timestamp() + 300.0
    hass.states.async_set(eids["plain"], "21.5")
    hass.states.async_set(eids["pct"], "4")
    await hass.async_block_till_done()
    _freeze(coord, device.id, category=FREEZE_CATEGORY_UNAVAILABLE)
    coord._grace_until = 0.0
    # The real grace close sweeps held battery flags (rule BAT-03); a
    # test that shuts the window by hand sweeps the same way.
    coord._evaluate_all_batteries()
    coord._sync_problem_list()
    await hass.async_block_till_done()

    assert len(faults) == 1, faults
    kinds = faults[0]["kinds"]
    assert set(kinds) == {TODO_KIND_UNAVAILABLE, TODO_KIND_LOW_BATTERY}
    assert kinds[0] == TODO_KIND_UNAVAILABLE, "unavailable leads"
    assert faults[0]["battery_level"] == 4.0


async def test_a_whole_line_clearing_answers_every_fault(
    hass: HomeAssistant,
):
    """Every kind that landed is answered by exactly one recovery, so a
    device leaving the list can fire more than once in the same instant.
    A fault left with no answer is one an automation cannot recover
    from (rule NOTE-12)."""
    device, eids = _register_device(hass, "e7", "Attic Sensor", battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    recovered = _listen(hass, EVENT_RECOVERED)
    coord._grace_until = dt_util.utcnow().timestamp() + 300.0
    hass.states.async_set(eids["plain"], "21.5")
    hass.states.async_set(eids["pct"], "4")
    await hass.async_block_till_done()
    _freeze(coord, device.id, category=FREEZE_CATEGORY_UNAVAILABLE)
    coord._grace_until = 0.0
    # The real grace close sweeps held battery flags (rule BAT-03); a
    # test that shuts the window by hand sweeps the same way.
    coord._evaluate_all_batteries()
    coord._sync_problem_list()
    await hass.async_block_till_done()

    _clear_freeze(coord, device.id)
    hass.states.async_set(eids["pct"], "88")
    coord._sync_problem_list()
    await settle_parked(hass, coord)
    await hass.async_block_till_done()

    kinds = [payload["kind"] for payload in recovered]
    assert kinds == [TODO_KIND_UNAVAILABLE, TODO_KIND_LOW_BATTERY], kinds


async def test_a_lesser_kind_clearing_under_a_worse_one_is_silent(
    hass: HomeAssistant,
):
    """The recovery names the worst thing, so a battery clearing
    while the device is still unavailable says nothing. It fires
    later, once it is the worst thing left."""
    device, eids = _register_device(hass, "e8", "Attic Sensor", battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = 0.0
    recovered = _listen(hass, EVENT_RECOVERED)
    coord._grace_until = dt_util.utcnow().timestamp() + 300.0
    hass.states.async_set(eids["plain"], "21.5")
    hass.states.async_set(eids["pct"], "4")
    await hass.async_block_till_done()
    _freeze(coord, device.id, category=FREEZE_CATEGORY_UNAVAILABLE)
    coord._grace_until = 0.0
    # The real grace close sweeps held battery flags (rule BAT-03); a
    # test that shuts the window by hand sweeps the same way.
    coord._evaluate_all_batteries()
    coord._sync_problem_list()
    await hass.async_block_till_done()

    # The battery recovers first; the device is still unavailable.
    # Driven on the record rather than through a state, because the
    # reading itself would revive the device and clear the freeze
    # with it: a real unavailable device has stopped reporting its
    # cell, and its last known level is what stands.
    record = coord.data["devices"][device.id]
    record[DEV_BATTERY_VALUE] = 88.0
    record[DEV_BATTERY_LOW] = False
    coord._sync_problem_list()
    await hass.async_block_till_done()
    assert recovered == [], recovered

    # Then the device comes back, and only that fires.
    _clear_freeze(coord, device.id)
    coord._sync_problem_list()
    await settle_parked(hass, coord)
    await hass.async_block_till_done()
    assert [p["kind"] for p in recovered] == [TODO_KIND_UNAVAILABLE]


async def test_a_low_cell_then_the_device_vanishes(hass: HomeAssistant):
    """The real order: a cell reads low, then the device goes quiet.

    The low reading is the last thing it said, so the battery fault
    stands while the device is unavailable. Two faults on one line,
    arriving in two passes, so two events: the second carries both
    kinds with unavailable leading, because a new fault is news.
    """
    device, eids = _register_device(hass, "e9", "Attic Sensor", battery=True)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = 0.0
    faults = _listen(hass, EVENT_FAULT)
    recovered = _listen(hass, EVENT_RECOVERED)

    hass.states.async_set(eids["plain"], "21.5")
    hass.states.async_set(eids["pct"], "4")
    await hass.async_block_till_done()
    coord._sync_problem_list()
    await hass.async_block_till_done()
    assert [p["kinds"] for p in faults] == [[TODO_KIND_LOW_BATTERY]]

    # Now it stops reporting. The last cell reading stands.
    _freeze(coord, device.id, category=FREEZE_CATEGORY_UNAVAILABLE)
    coord._sync_problem_list()
    await hass.async_block_till_done()

    assert len(faults) == 2, faults
    assert faults[1]["kinds"] == [
        TODO_KIND_UNAVAILABLE,
        TODO_KIND_LOW_BATTERY,
    ]
    assert faults[1]["battery_level"] == 4.0
    assert recovered == [], "nothing recovered, it got worse"


# The sync survives hostile stored items.


@pytest.mark.parametrize("seed", range(40))
async def test_the_sync_survives_hostile_persisted_items(
    hass: HomeAssistant, seed
):
    rng = random.Random(seed)
    device, _ = register_device(hass, f"s{seed}")
    coord = await setup_coordinator(hass)
    coord._grace_until = 0.0
    coord._rebuild_registry_view()
    hostile_items = []
    for _ in range(rng.randint(1, 8)):
        item = {
            "uid": rng.choice(["a", None, 7, ""]),
            "device_id": rng.choice([device.id, "ghost", None, 7, ""]),
            "summary": rng.choice(["s", None, 7]),
            "description": rng.choice(["d", None]),
            "status": rng.choice(["needs_action", "completed", "junk", None, 7]),
            "acked_at": rng.choice([None, 1.0, "x"]),
            "sort_name": rng.choice(["n", None, 7]),
            "kinds": rng.choice(
                [{"never_reported": 1.0}, {}, None, "junk", 7,
                 {"frozen": None}, {7: 1.0}, {"never_reported": "x"}]
            ),
        }
        if rng.random() < 0.2:
            item = rng.choice(["not an item", 7, None, [1]])
        hostile_items.append(item)
    coord.data["todo_items"] = hostile_items
    hostile_incidents = []
    for _ in range(rng.randint(0, 10)):
        hostile_incidents.append(
            {
                "device_id": rng.choice([device.id, "ghost", None]),
                "name": rng.choice(["n", None, 7]),
                "kind": rng.choice(["never_reported", "frozen", None, 7]),
                "event": rng.choice(["opened", "resolved", "action", None, 7]),
                "when": rng.choice([1_788_000_000.0, None, "x", -1]),
                "cause": rng.choice([None, "set_aside", "readded", 7]),
                "duration": rng.choice([None, 30.0, "x"]),
            }
        )
    coord.data["incidents"] = hostile_incidents
    # The gate repairs a damaged table at the moment it is found
    # (rule STOR-09); hostile stored rows arrive only through a load,
    # so the load-style repair runs before any consumer.
    repair_tables(coord.data)
    try:
        coord._judge_all_devices()
        coord._sync_problem_list()
        await hass.async_block_till_done()
        # And once more with the device gone, which is the retire.
        coord._watched.pop(device.id, None)
        coord._sync_problem_list()
        await hass.async_block_till_done()
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        pytest.fail(f"sync raised on hostile persisted rows: {err!r}")
