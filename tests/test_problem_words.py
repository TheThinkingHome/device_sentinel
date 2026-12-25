# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_problem_words.py, Version: 0.32.10 (2026-12-24)

"""One set of words for each problem, the Daily Brief's (rules NOTE-01,
NOTE-10, LIST-02, LIST-10, UNAV-08).

The push, the card and the Problem List use the brief's word for each
problem, each in its own sentence shape: a frozen device "stopped
reporting" everywhere, never "was detected frozen" or "frozen", and the
push adds no "This is a battery device..." line. A never-reported device's time reads "discovered", as the
brief has it.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    CONF_HIGH_PRIORITY_TARGETS,
    CONF_PERSISTENT_ENABLED,
    DATA_DEVICES,
    DEV_DAILY_MAX,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    DEV_LAST_ACTIVITY,
    FREEZE_CATEGORY_FROZEN,
    FREEZE_CATEGORY_NEVER_REPORTED,
    FREEZE_CATEGORY_UNAVAILABLE,
    TODO_DESCRIPTION,
    TODO_KIND_RAILED_SIGNAL,
    TODO_KIND_UNAVAILABLE,
    TODO_SUMMARY,
)
from custom_components.device_sentinel.problem_list import ProblemListMixin

from tests.helpers import card_message, setup_entry


def _device(hass, uid, name, battery=False):
    source = MockConfigEntry(domain="test", title="Source")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("test", uid)}, name=name)
    reg = er.async_get(hass)
    ent = reg.async_get_or_create("sensor", "test", f"{uid}_0", device_id=device.id, config_entry=source)
    if battery:
        reg.async_get_or_create("sensor", "test", f"{uid}_pct", device_id=device.id,
                                config_entry=source, original_device_class="battery")
    return device, ent.entity_id


def _phone(hass):
    calls = []

    async def handler(call):
        calls.append(dict(call.data))

    hass.services.async_register("notify", "phone", handler)
    return calls


async def _house(hass):
    entry = await setup_entry(hass, {CONF_HIGH_PRIORITY_TARGETS: ["notify.phone"],
                                     CONF_PERSISTENT_ENABLED: True})
    coord = entry.runtime_data
    coord._grace_until = 0.0
    return coord, _phone(hass)


async def _judge(hass, coord, device, category, eid):
    hass.states.async_set(eid, "21.5")
    rec = coord.data[DATA_DEVICES][device.id]
    rec[DEV_DAILY_MAX] = []  # nothing learned: pushed at once
    rec[DEV_FROZEN_CATEGORY] = category
    rec[DEV_FROZEN_SINCE] = dt_util.utcnow().timestamp() - 600
    rec[DEV_LAST_ACTIVITY] = dt_util.utcnow().timestamp() - 4000
    coord._sync_problem_list()
    await hass.async_block_till_done()


async def test_every_surface_uses_the_brief_words(hass: HomeAssistant):
    frozen, e1 = _device(hass, "f1", "Frozen Sensor")
    never, e2 = _device(hass, "n1", "Never Sensor")
    coord, calls = await _house(hass)
    await _judge(hass, coord, frozen, FREEZE_CATEGORY_FROZEN, e1)
    await _judge(hass, coord, never, FREEZE_CATEGORY_NEVER_REPORTED, e2)
    await coord.async_update_card()
    await hass.async_block_till_done()

    pushed = " ".join(c["message"] for c in calls)
    assert "Frozen Sensor stopped reporting." in pushed
    assert "Never Sensor never reported." in pushed
    assert "detected" not in pushed
    # The push's Summary line, the card and the brief agree.
    assert "Summary: Frozen Sensor stopped reporting" in pushed
    assert "Frozen Sensor stopped reporting" in card_message(hass)
    # The list and the brief lead with the reason (rule LIST-15).
    brief = {row["name"]: row["reason"] for row in coord._brief_now_rows()}
    assert brief["Frozen Sensor"] == "Stopped reporting"
    assert brief["Never Sensor"] == "Never reported"

    items = {i[TODO_SUMMARY]: i[TODO_DESCRIPTION] for i in coord.todo_items}
    assert "Frozen Sensor: Stopped reporting" in items
    assert items["Frozen Sensor: Stopped reporting"].startswith("Stopped reporting on ")
    # A date written out with its year takes "on", never "at" twice (rule LIST-02).
    assert " at " in items["Frozen Sensor: Stopped reporting"] and items["Frozen Sensor: Stopped reporting"].count(" at ") == 1
    # Never reported is dated "discovered", as in the brief (rule LIST-10).
    assert items["Never Sensor: Never reported"].startswith("Never reported, discovered ")


async def test_unavailable_push_has_no_battery_sentence(hass: HomeAssistant):
    dev, eid = _device(hass, "b1", "Battery Door", battery=True)
    coord, calls = await _house(hass)
    assert dev.id in coord._battery_entity
    await _judge(hass, coord, dev, FREEZE_CATEGORY_UNAVAILABLE, eid)
    pushed = " ".join(c["message"] for c in calls)
    assert "Battery Door became unavailable." in pushed
    assert "battery device" not in pushed


async def test_a_hub_went_down(hass: HomeAssistant):
    dev, _eid = _device(hass, "h1", "Lutron Bridge")
    coord, _calls = await _house(hass)
    coord.unavailable_words = lambda device_id: ("went down", "down")
    coord._collect_event(TODO_KIND_UNAVAILABLE, "Lutron Bridge", False, dev.id)
    assert coord._pending_events[-1][1].endswith(", Lutron Bridge went down.")


def test_railed_words():
    assert ProblemListMixin._event_line(
        TODO_KIND_RAILED_SIGNAL, "Plug", "5:29 pm", False, None
    ) == "At 5:29 pm, Plug signal railed."


async def test_each_kind_of_outage_has_its_reason(hass: HomeAssistant, monkeypatch):
    """The row that stands in for its devices says what went down (rule
    LIST-15)."""
    from custom_components.device_sentinel.const import BROKER_LABEL, SHORT_DROPS_GROUP, WIFI_KEY

    coord, _calls = await _house(hass)
    kind = type(coord)
    monkeypatch.setattr(kind, "integration_stalled", lambda self, name: name == "tado")
    monkeypatch.setattr(kind, "upstream_recovering_at", lambda self, name: 1.0 if name == "zha" else None)
    coord._stacks = {"matter": object(), "zha": object()}
    monkeypatch.setattr(kind, "wifi_recovering_at", None)
    assert [coord._upstream_reason(name) for name in (
        WIFI_KEY, BROKER_LABEL, "matter", "zha", "tado", "shelly", SHORT_DROPS_GROUP
    )] == [
        "Network down", "Broker down", "Network down", "Recovering", "Stopped updating",
        "Integration down", "Short drop-outs",
    ]
    monkeypatch.setattr(kind, "wifi_recovering_at", 5.0)
    assert coord._upstream_reason(WIFI_KEY) == "Recovering"


async def test_a_dead_battery_is_one_reason_for_two_problems(hass: HomeAssistant, monkeypatch):
    dev, _eid = _device(hass, "d9", "Dead Door")
    coord, _calls = await _house(hass)
    monkeypatch.setattr(type(coord), "_battery_dead", lambda self, device_id, kinds: True)
    assert coord.problem_reasons(dev.id, {"low_battery": 1.0, "frozen": 2.0, "railed_signal": 3.0}) == [
        ("Dead battery", "frozen"), ("Signal railed", "railed_signal"),
    ]


async def test_the_details_never_repeat_the_reason(hass: HomeAssistant):
    """Beside a REASON column, a device with nothing more known about it
    has no details; one with a rhythm says the rhythm (rule LIST-15)."""
    quiet, e1 = _device(hass, "q1", "Quiet Sensor")
    known, e2 = _device(hass, "k1", "Known Sensor")
    coord, _calls = await _house(hass)
    for kind in ("frozen", "unavailable", "never_reported"):
        assert coord.problem_details(quiet.id, {kind: 2.0}, None) == "", kind
    # Alone, the to-do item's text still says it.
    assert coord.problem_details(quiet.id, {"unavailable": 1766500000.0}, None, dated=True).startswith("Unavailable since ")
    # The second problem of an item is not in the reason, so it is said.
    assert coord.problem_details(quiet.id, {"unavailable": 2.0, "railed_signal": 1.0}, None) != ""
    coord.data[DATA_DEVICES][known.id][DEV_DAILY_MAX] = [3600.0] * 14
    if coord._rhythm_in_use(coord.data[DATA_DEVICES][known.id]):
        assert coord.problem_details(known.id, {"frozen": 2.0}, None).startswith("It normally reports within ")
