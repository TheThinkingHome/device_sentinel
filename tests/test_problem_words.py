# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_problem_words.py, Version: 0.33.0 (2026-12-27)

"""One set of words for each problem, the Daily Brief's (rules NOTE-01,
NOTE-10, LIST-02, LIST-10, UNAV-08).

The push, the card and the Problem List use the brief's word for each
problem, each in its own sentence shape: a frozen device "stopped
reporting" everywhere, never "was detected frozen" or "frozen", and the
push adds no "This is a battery device..." line. A never-reported device's time reads "discovered", as the
brief has it.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.battery_level import level_text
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


async def _low_and_silent(hass, coord, device, category, level, crossed=3):
    """A device whose battery was low and that then went silent, with the
    level it last reported."""
    from custom_components.device_sentinel.const import (
        DEV_BATTERY_LOW,
        DEV_BATTERY_SINCE,
        DEV_BATTERY_VALUE,
    )

    now = dt_util.utcnow()
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_BATTERY_VALUE] = level
    record[DEV_BATTERY_LOW] = True
    record[DEV_BATTERY_SINCE] = (now - timedelta(days=crossed)).isoformat()
    kind = "unavailable" if category == FREEZE_CATEGORY_UNAVAILABLE else "frozen"
    return {"low_battery": (now - timedelta(days=crossed)).timestamp(), kind: now.timestamp() - 600}


@pytest.mark.parametrize("level", [0.0, 3.0, 7.0, 9.5, 20.0])
async def test_a_possible_dead_battery_names_the_level_it_had(hass: HomeAssistant, level):
    """A low battery and then silence: the reason joins the two, with the
    level the device last reported (rule LIST-15)."""
    dev, _eid = _device(hass, "p1", "Hall Motion", battery=True)
    coord, _calls = await _house(hass)
    shown = level_text(level)
    kinds = await _low_and_silent(hass, coord, dev, FREEZE_CATEGORY_FROZEN, level)
    assert coord.problem_reasons(dev.id, kinds) == [("Possible dead battery", "frozen")]
    assert coord.problem_details(dev.id, kinds, level) == (
        f"Its battery was at {shown} when it stopped reporting. Check its battery, and replace or recharge it.")
    kinds = await _low_and_silent(hass, coord, dev, FREEZE_CATEGORY_UNAVAILABLE, level)
    assert coord.problem_reasons(dev.id, kinds) == [("Possible dead battery", "unavailable")]
    coord._battery_buy = lambda _device_id: "3× AA"
    assert coord.problem_details(dev.id, kinds, level) == (
        f"Its battery was at {shown} when it became unavailable. Check and replace 3× AA.")
    said = coord.problem_details(dev.id, kinds, level, dated=True)
    assert said.startswith("Unavailable since ") and said.endswith(
        f" Its battery was at {shown}. Check and replace 3× AA.")


async def test_a_low_battery_that_read_above_its_threshold(hass: HomeAssistant):
    dev, _eid = _device(hass, "p2", "Hall Motion", battery=True)
    coord, _calls = await _house(hass)
    coord.threshold_for = lambda _device_id: 10.0
    kinds = await _low_and_silent(hass, coord, dev, FREEZE_CATEGORY_FROZEN, 20.0)
    said = coord.problem_details(dev.id, kinds, 20.0)
    assert said.startswith("Its battery dropped to its 10% threshold on ")
    assert ", and was at 20% when it stopped reporting. Check " in said


async def test_not_a_battery_that_was_never_low_nor_one_under_a_hub_that_is_down(hass: HomeAssistant, monkeypatch):
    dev, _eid = _device(hass, "p3", "Hall Motion", battery=True)
    coord, _calls = await _house(hass)
    kinds = await _low_and_silent(hass, coord, dev, FREEZE_CATEGORY_UNAVAILABLE, 4.0)
    assert coord.problem_reasons(dev.id, {"unavailable": 1.0}) == [("Unavailable", "unavailable")]
    assert coord.problem_reasons(dev.id, {"low_battery": 1.0}) == [("Low battery", "low_battery")]
    assert coord.problem_reasons(dev.id, {"never_reported": 1.0, "low_battery": 1.0})[0][0] == "Never reported"
    # Its hub is back and its devices are reconnecting.
    monkeypatch.setattr(coord, "hub_return_words", lambda _device_id, now=None: "unavailable, its hub came back")
    assert coord.problem_reasons(dev.id, kinds) == [("Unavailable", "unavailable"), ("Low battery", "low_battery")]


async def test_after_two_days_it_reads_dead_battery(hass: HomeAssistant, monkeypatch):
    dev, _eid = _device(hass, "p4", "Hall Motion", battery=True)
    coord, _calls = await _house(hass)
    kinds = await _low_and_silent(hass, coord, dev, FREEZE_CATEGORY_FROZEN, 4.0)
    monkeypatch.setattr(coord, "_battery_dead", lambda _device_id, _kinds: True)
    assert coord.problem_reasons(dev.id, kinds) == [("Dead battery", "frozen")]


async def test_the_possible_reason_is_ordered_and_red():
    from custom_components.device_sentinel.problem_text import REASON_ORDER, reason_tone

    at = REASON_ORDER.index("Possible dead battery")
    assert REASON_ORDER[at - 1] == "Dead battery" and REASON_ORDER[at + 1] == "Stopped reporting"
    assert reason_tone("Possible dead battery") == "bad"


@pytest.mark.parametrize("category, went", [
    (FREEZE_CATEGORY_UNAVAILABLE, "became unavailable"), (FREEZE_CATEGORY_FROZEN, "stopped reporting"),
])
async def test_the_phone_says_which_battery_to_check(hass: HomeAssistant, category, went):
    from custom_components.device_sentinel.const import DEV_BATTERY_LOW, DEV_BATTERY_SINCE, DEV_BATTERY_VALUE

    dev, eid = _device(hass, "p5", "Hall Motion", battery=True)
    coord, calls = await _house(hass)
    record = coord.data[DATA_DEVICES][dev.id]
    record[DEV_BATTERY_VALUE] = 7.0
    record[DEV_BATTERY_LOW] = True
    record[DEV_BATTERY_SINCE] = (dt_util.utcnow() - timedelta(days=3)).isoformat()
    coord._sync_problem_list()
    await hass.async_block_till_done()
    calls.clear()
    await _judge(hass, coord, dev, category, eid)
    pushed = " ".join(c["message"] for c in calls)
    assert f"Hall Motion {went}. Its battery was at 7%: check its battery, and replace or recharge it." in pushed
    item = next(i for i in coord.todo_items if i[TODO_SUMMARY].startswith("Hall Motion"))
    assert item[TODO_SUMMARY] == "Hall Motion: Possible dead battery"


async def test_a_low_battery_under_a_broker_that_is_down_stays_low(hass: HomeAssistant):
    """The broker is why the device is unavailable, not its battery."""
    from custom_components.device_sentinel.const import DEV_BATTERY_LOW, DEV_BATTERY_SINCE, DEV_BATTERY_VALUE

    dev, eid = _device(hass, "p7", "Hall Motion", battery=True)
    coord, calls = await _house(hass)
    coord._watched[dev.id] = "mqtt"
    coord._broker_down_at = dt_util.utcnow().timestamp() - 1200
    record = coord.data[DATA_DEVICES][dev.id]
    record[DEV_BATTERY_VALUE] = 7.0
    record[DEV_BATTERY_LOW] = True
    record[DEV_BATTERY_SINCE] = (dt_util.utcnow() - timedelta(days=3)).isoformat()
    await _judge(hass, coord, dev, FREEZE_CATEGORY_UNAVAILABLE, eid)
    assert "Possible dead battery" not in " ".join(i[TODO_SUMMARY] for i in coord.todo_items)
    assert "Check" not in " ".join(c["message"] for c in calls)


def test_devices_told_together_leave_the_battery_out():
    from custom_components.device_sentinel.push_lines import PushLine, headline

    lines = [PushLine("1:12 PM", "Hall", "stopped reporting", "Its battery was at 7%: check and replace 2× AAA."),
             PushLine("1:12 PM", "Porch", "stopped reporting")]
    assert headline(lines) == "At 1:12 PM, 2 devices stopped reporting: Hall and Porch."
    assert headline(lines[:1]) == "At 1:12 PM, Hall stopped reporting. Its battery was at 7%: check and replace 2× AAA."


@pytest.mark.parametrize("level, renewed", [(35.0, False), (35.1, True), (100.0, True)])
async def test_a_battery_just_replaced_is_not_called_weak(hass: HomeAssistant, level, renewed):
    """In the minute before its item goes, a new battery's 100% is not a
    weak battery's swing (rules BAT-03, LIST-06)."""
    dev, _eid = _device(hass, "p6", "Hall Motion", battery=True)
    coord, _calls = await _house(hass)
    coord.threshold_for = lambda _device_id: 10.0
    said = coord.problem_details(dev.id, {"low_battery": dt_util.utcnow().timestamp()}, level)
    if renewed:
        assert said.endswith(f"It reads {level_text(level)} now, so its battery looks replaced or recharged.")
        assert "weak battery" not in said and "Replace or recharge" not in said
    else:
        assert "but a weak battery can swing wildly under load" in said
