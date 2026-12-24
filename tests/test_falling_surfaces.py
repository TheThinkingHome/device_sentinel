# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_falling_surfaces.py, Version: 0.32.8 (2026-12-23)

"""The falling battery on the phone and the card, and the crossing
(rules LIST-02, NOTE-03, NOTE-10).

Five tables turn a kind into words, and the notifier owns three more:
the family map, the push line, and the card, which is not a table at
all and reads list properties. A kind absent from a list property is
invisible with nothing to assert against, so the card guard here drives
every kind through the summary rather than checking a table for its key.

The crossing: a cell already low is absent from the falling source
(rule BAT-14), so at the threshold the item swaps one kind for the other
in a single pass, both are battery, and one push per family survives.
"""

from __future__ import annotations

import time
from unittest.mock import PropertyMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
)

from custom_components.device_sentinel.const import (
    EVENT_FAULT,
    DATA_DEVICES,
    DEV_BATTERY_DAILY,
    DEV_EVENT_COUNT,
    DEV_FIRST_OBSERVED,
    DEV_LAST_ACTIVITY,
    NOTIFY_KIND_FAMILY,
    FREEZE_CATEGORY_NEVER_REPORTED,
    TODO_KINDS_ALL,
    TODO_KIND_FLAPPING,
    TODO_KIND_FROZEN,
    TODO_KIND_FALLING_BATTERY,
    TODO_KIND_LOW_BATTERY,
    TODO_KIND_NEVER_REPORTED,
    TODO_KIND_RAILED_SIGNAL,
    TODO_KIND_UNAVAILABLE,
    TODO_KIND_UNKNOWN,
)
from tests.helpers import card_message, record_events, setup_coordinator, thresholds

# Every kind, and the list row that puts it on the card. Iterated
# against TODO_KINDS_ALL below, so a kind added without a route to the
# card fails here rather than showing a person an all-clear while the
# list says otherwise (rule NOTE-10).
from tests.battery_histories import SPEEDING_UP

CARD_SOURCE = {
    TODO_KIND_FLAPPING: ("flapping_list", {"since": 1790000000.0, "drops": 3}),
    TODO_KIND_FROZEN: ("frozen_devices_list", {"category": "frozen"}),
    TODO_KIND_UNAVAILABLE: (
        "frozen_devices_list",
        {"category": "unavailable"},
    ),
    TODO_KIND_UNKNOWN: ("frozen_devices_list", {"category": "unknown"}),
    TODO_KIND_NEVER_REPORTED: (
        "frozen_devices_list",
        {"category": FREEZE_CATEGORY_NEVER_REPORTED},
    ),
    TODO_KIND_RAILED_SIGNAL: (
        "signal_problem_list",
        {"kind": TODO_KIND_RAILED_SIGNAL},
    ),
    TODO_KIND_LOW_BATTERY: ("battery_low_list", {"level": 4.0}),
    TODO_KIND_FALLING_BATTERY: (
        "battery_falling_list",
        {"level": 24.0, "left": "about 2 weeks"},
    ),
}


def _battery_device(hass: HomeAssistant, name: str, level: float):
    """Register a device carrying a real battery entity.

    The low list is read from the battery entity's state rather than
    the stored record, so a fixture that writes only the record can
    never cross the threshold.
    """
    source = MockConfigEntry(domain="test", title="Source")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("test", "faller")},
        name=name,
    )
    entry = er.async_get(hass).async_get_or_create(
        "sensor",
        "test",
        "faller_battery",
        device_id=device.id,
        config_entry=source,
        original_device_class="battery",
        suggested_object_id="faller_battery",
    )
    hass.states.async_set(
        entry.entity_id, str(level), {"device_class": "battery"}
    )
    return device, entry.entity_id


# A real cell: steady, then speeding up. Only a cell speeding up
# reaches the Problem List and the phone (rule BAT-14).
S63 = [73.5, 74.0, 74.0, 74.0, 74.5, 74.5, 75.0, 74.5, 74.5, 74.5, 74.5, 74.5,
       74.0, 74.0, 74.0, 74.0, 72.5, 73.0, 72.5, 72.5, 72.5, 72.0, 70.5, 70.0,
       68.5, 67.0, 67.5, 67.5, 65.0, 65.5, 65.0, 64.5, 63.0, 61.5, 60.5, 59.5,
       58.0, 57.5, 57.5]


def _seed(coord, device_id: str, level: float):
    """Give a device S63's six weeks, carried down to end at level."""
    now = time.time()
    record = coord.data[DATA_DEVICES].setdefault(device_id, {})
    record[DEV_EVENT_COUNT] = 500
    record[DEV_FIRST_OBSERVED] = now - 86400 * 40
    record[DEV_LAST_ACTIVITY] = now - 60
    record[DEV_BATTERY_DAILY] = [round(value - SPEEDING_UP[-1] + level, 1) for value in SPEEDING_UP]


def _events(coord, later=False) -> list[tuple[str, str, bool]]:
    """Run one sync and return what the dispatch would have sent;
    `later`, a minute on, when a cleared item leaves (rule LIST-06)."""
    seen: list[list[tuple[str, str, bool]]] = []
    original = coord._dispatch_notifications

    def spy() -> None:
        seen.append(list(coord._pending_events))
        original()

    coord._dispatch_notifications = spy
    if later:
        from datetime import timedelta
        from unittest.mock import patch

        from homeassistant.util import dt as dt_util

        with patch.object(dt_util, "utcnow", return_value=dt_util.utcnow() + timedelta(seconds=61)):
            coord._sync_problem_list()
    else:
        coord._sync_problem_list()
    coord._dispatch_notifications = original
    return seen[-1] if seen else []


async def test_the_falling_push_reads_as_a_sentence(hass: HomeAssistant):
    """The line a person gets, with the projection in it."""
    device, _ = _battery_device(hass, "Door 2nd Bedroom", 24.0)
    coord = await setup_coordinator(hass, {**thresholds(18.0)})
    _seed(coord, device.id, 24.0)

    events = _events(coord)
    assert len(events) == 1
    family, line, recovery = events[0]
    assert family == "battery"
    assert recovery is False
    assert "_" not in line
    assert line.endswith(
        "Door 2nd Bedroom battery falling and speeding up, reaches 18% in under a week to about 3 weeks."
    )


async def test_the_falling_recovery_names_the_kind_that_lifted(
    hass: HomeAssistant,
):
    """Not "recovered", which would not say which of two ended."""
    device, _ = _battery_device(hass, "Door 2nd Bedroom", 24.0)
    coord = await setup_coordinator(hass, {**thresholds(18.0)})
    _seed(coord, device.id, 24.0)
    _events(coord)

    # The fall flattens: still 24 percent, no longer heading for empty.
    coord.data[DATA_DEVICES][device.id][DEV_BATTERY_DAILY] = [24.0] * 14
    events = _events(coord)
    assert [
        line for _, line, recovery in events if recovery
    ] == [
        events[0][1]
    ]
    assert events[0][1].endswith(
        "Door 2nd Bedroom battery is no longer speeding up."
    )


async def test_the_crossing_announces_the_level_and_not_a_recovery(
    hass: HomeAssistant,
):
    """The case that only exists once both kinds are one family.

    At the threshold the item loses the forecast and gains the level
    in one pass. Both are battery, one push per family survives, and
    the recovery is collected second, so without the crossing rule
    the phone would read "no longer running down" at the moment the
    cell went low (rule LIST-06).
    """
    device, entity_id = _battery_device(hass, "Door 2nd Bedroom", 24.0)
    coord = await setup_coordinator(hass, {**thresholds(18.0)})
    # Battery mechanics, not restart behavior: the startup window the
    # harness opens is shut so flags apply at once.
    coord._grace_until = 0.0
    _seed(coord, device.id, 24.0)
    opened = _events(coord)
    assert opened and opened[0][2] is False

    # The battery entity's own state change drives the detector, which
    # syncs the list itself. Watching an explicit sync afterwards sees
    # nothing, because the crossing has already happened by then.
    collected: list[tuple] = []
    faults = record_events(hass, EVENT_FAULT)
    original = coord._dispatch_notifications

    def spy() -> None:
        collected.extend(coord._pending_events)
        original()

    coord._dispatch_notifications = spy
    hass.states.async_set(entity_id, "16", {"device_class": "battery"})
    await hass.async_block_till_done()
    coord._dispatch_notifications = original

    kinds = {
        record["device_id"]: set(record["kinds"])
        for record in coord.data["todo_items"]
    }
    assert kinds[device.id] == {TODO_KIND_LOW_BATTERY}

    assert [recovery for _, _, recovery in collected] == [False]
    # And the bus hears the crossing too (rule NOTE-12).
    assert [f["kinds"] for f in faults] == [[TODO_KIND_LOW_BATTERY]]
    assert "no longer" not in collected[0][1]
    # The brief's words for a low battery (rules NOTE-10, BAT-03).
    assert "Door 2nd Bedroom battery crossed the threshold on " in collected[0][1]
    assert collected[0][1].endswith(". Its current level is 16%.")


async def test_the_card_names_a_falling_cell(hass: HomeAssistant):
    """The card names a falling cell, never an all-clear while the list
    says otherwise (rule NOTE-10)."""
    device, _ = _battery_device(hass, "Door 2nd Bedroom", 24.0)
    coord = await setup_coordinator(hass, {**thresholds(18.0), "persistent_enabled": True})
    _seed(coord, device.id, 24.0)
    coord._sync_problem_list()

    await coord.async_update_card()
    message = card_message(hass)
    # A card that lists anything ends with a link to the Problem List
    # (rule NOTE-11).
    assert message == (
        "Battery: Door 2nd Bedroom battery falling and speeding up, reaches 18% in under a week to about 3 weeks."
        "\n\n[Open the Daily Brief](/device-sentinel?open=today)"
    )


async def test_a_device_with_both_kinds_reads_as_one_clause(
    hass: HomeAssistant,
):
    """Level then direction, in one entry rather than two (rule BAT-14)."""
    coord = await setup_coordinator(hass)
    row_low = [{"device_id": "d1", "name": "Door 2nd Bedroom", "level": 16.0}]
    row_fall = [
        {
            "device_id": "d1",
            "name": "Door 2nd Bedroom",
            "left": "about 2 weeks",
            "words": "falling and speeding up, empty in about 2 weeks",
        }
    ]
    with patch.object(
        type(coord), "battery_low_list", new_callable=PropertyMock
    ) as low, patch.object(
        type(coord), "battery_falling_list", new_callable=PropertyMock
    ) as falling:
        low.return_value = row_low
        falling.return_value = row_fall
        assert coord._family_summary("battery") == (
            "Door 2nd Bedroom 16%, falling and speeding up, empty in about 2 weeks."
        )


async def test_every_kind_has_a_family_and_a_sentence(hass: HomeAssistant):
    """The two tables the notifier owns: every kind has a family and a
    sentence (rule LIST-02).

    Read from TODO_KINDS_ALL rather than a list here, so a kind added
    without a family or without a line fails on this test instead of
    arriving on a phone titled Device with an underscore in it.
    """
    coord = await setup_coordinator(hass)
    for kind in TODO_KINDS_ALL:
        assert kind in NOTIFY_KIND_FAMILY, kind
        assert NOTIFY_KIND_FAMILY[kind] in ("battery", "signal", "freeze")
        for recovery in (False, True):
            line = coord._event_line(
                kind, "Probe", "5:29 pm", recovery, "about 2 weeks"
            )
            assert "_" not in line, (kind, recovery)
            assert line.startswith("At 5:29 pm, Probe")
            assert line.endswith(".")


async def test_every_kind_reaches_the_card(hass: HomeAssistant):
    """The guard the card could not have, being no table.

    Each kind is driven through the summary on the list that carries
    it, since a kind with no route to the card leaves no missing key
    to compare against (rule NOTE-10).
    """
    coord = await setup_coordinator(hass)
    assert set(CARD_SOURCE) == set(TODO_KINDS_ALL), (
        set(CARD_SOURCE) ^ set(TODO_KINDS_ALL)
    )
    for kind, (prop, extra) in CARD_SOURCE.items():
        row = {"device_id": "d1", "name": "Probe"}
        row.update(extra)
        with patch.object(
            type(coord), prop, new_callable=PropertyMock
        ) as source:
            source.return_value = [row]
            family = NOTIFY_KIND_FAMILY[kind]
            summary = coord._family_summary(family)
        assert "Probe" in summary, (kind, summary)
        assert "_" not in summary, (kind, summary)


async def test_an_acknowledged_falling_cell_leaves_the_card(
    hass: HomeAssistant,
):
    """Acknowledgment silences the phone for the new kind too (rule NOTE-08)."""
    device, _ = _battery_device(hass, "Door 2nd Bedroom", 24.0)
    coord = await setup_coordinator(hass, {**thresholds(18.0), "persistent_enabled": True})
    _seed(coord, device.id, 24.0)
    coord._sync_problem_list()
    assert TODO_KIND_FALLING_BATTERY in coord.data["todo_items"][0]["kinds"]

    for item in coord.data["todo_items"]:
        item["status"] = "completed"
        item["acked_at"] = "2026-08-05T00:00:00+00:00"

    await coord.async_update_card()
    # Not named, and counted rather than called all well (rule NOTE-11).
    assert card_message(hass).startswith("No new problems. 1 acknowledged on the Problem List.")


async def test_the_falling_sensor_works_its_list_out_once_a_write(hass: HomeAssistant):
    """Home Assistant asks a sensor for its state and then its attributes
    at each write: the count and the list come from one reading, so the
    list is worked out once and the two always agree (rule BAT-14)."""
    from homeassistant.helpers.entity_component import DATA_INSTANCES

    coord = await setup_coordinator(hass)
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("sensor", "device_sentinel", f"{coord.entry.entry_id}_falling_batteries")
    registry.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(coord.entry.entry_id)
    await hass.async_block_till_done()
    coord = coord.entry.runtime_data
    sensor = hass.data[DATA_INSTANCES]["sensor"].get_entity(entity_id)
    rows = [{"device_id": "d1", "name": "Garage Door"}]
    with patch.object(type(coord), "battery_falling_list", new_callable=PropertyMock) as falling:
        falling.return_value = rows
        for write in (1, 2):
            sensor.async_write_ha_state()
            state = hass.states.get(entity_id)
            assert state.state == "1" and state.attributes["devices"] == rows
            assert falling.call_count == write
        # Attributes read with no state before them are worked out anew,
        # never the list of an earlier write.
        falling.return_value = []
        assert sensor.extra_state_attributes["devices"] == []
