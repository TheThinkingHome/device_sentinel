# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_internet.py, Version: 0.33.11 (2026-12-30)

"""Whether the internet is up, and what is said when it is not
(rule UP-22)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    CONF_HIGH_PRIORITY_TARGETS,
    CONF_INTERNET_SENSORS,
    CONF_INTERNET_WHEN,
    CONF_SHARE_NAMES,
    DATA_INTERNET,
    DATA_SYSTEM_EVENTS,
    INTERNET_WHEN_ANY,
    SYS_INTERNET_DOWN,
    SYS_INTERNET_UP,
)
from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics
from custom_components.device_sentinel.internet import OS_SOURCE, reading_of

from tests.helpers import record_events, register_device, setup_entry

ROUTER = "sensor.router_internet_status"
STICK = "binary_sensor.slzb_internet"
START = datetime(2026, 9, 27, 7, 0, tzinfo=dt_util.UTC)


def _router(hass, value):
    hass.states.async_set(ROUTER, value, {"friendly_name": "TP-Link Router Internet status"})


def _stick(hass, value):
    hass.states.async_set(STICK, value, {"friendly_name": "SLZB Internet", "device_class": "connectivity"})


def _os(hass, up, **more):
    async_dispatcher_send(hass, "supervisor_event", {
        "event": "supervisor_update", "update_key": "network", "data": {"host_internet": up}, **more})


async def _house(hass: HomeAssistant, monkeypatch, options=None, supervisor=True, stored=None, been_up=True):
    """A house whose every source has said the internet is up before,
    unless the test is about one that has not."""
    monkeypatch.setattr("custom_components.device_sentinel.internet.has_supervisor", lambda _hass: supervisor)
    sent = []

    async def handler(call):
        sent.append(dict(call.data))

    hass.services.async_register("notify", "phone", handler)
    entry = await setup_entry(hass, {CONF_HIGH_PRIORITY_TARGETS: ["notify.phone"], **(options or {})})
    coord = entry.runtime_data
    coord._grace_until = 0.0
    if been_up:
        coord._internet_store()["been_up"] = [OS_SOURCE, *hass.states.async_entity_ids(("sensor", "binary_sensor")), ROUTER, STICK]
    return coord, sent


async def _pass(hass, freezer, coord, minutes=1):
    for _ in range(minutes):
        freezer.tick(timedelta(seconds=60))
        coord.internet_tick()
        await hass.async_block_till_done(wait_background_tasks=True)


def _kinds(coord):
    return [(row["kind"], row["when"], row["duration"]) for row in coord.data[DATA_SYSTEM_EVENTS]
            if row["kind"] in (SYS_INTERNET_DOWN, SYS_INTERNET_UP)]


# ------------------------------------------------------------ the hold


async def test_two_minutes_down_then_two_minutes_back(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    _router(hass, "online")
    downs, ups = record_events(hass, "device_sentinel_upstream_down"), record_events(hass, "device_sentinel_upstream_restored")
    coord, sent = await _house(hass, monkeypatch, {CONF_INTERNET_SENSORS: [ROUTER]})
    await _pass(hass, freezer, coord, 2)
    assert coord.internet_status()["words"] == "Connected"
    _router(hass, "offline")
    await hass.async_block_till_done()
    went = dt_util.utcnow().timestamp()
    await _pass(hass, freezer, coord)
    assert coord.internet_down_at is None and not sent
    await _pass(hass, freezer, coord)
    assert coord.internet_down_at == went
    assert coord.internet_status()["state"] == "down"
    assert [m["message"] for m in sent] == ["The internet went down at 12:02 AM."]
    assert sent[0]["title"].endswith(": Internet")
    await _pass(hass, freezer, coord, 10)
    assert len(sent) == 1
    _router(hass, "online")
    await hass.async_block_till_done()
    back = dt_util.utcnow().timestamp()
    await _pass(hass, freezer, coord)
    assert coord.internet_down_at == went
    await _pass(hass, freezer, coord)
    assert coord.internet_down_at is None
    assert sent[1]["message"] == "The internet came back at 12:14 AM after 12m."
    assert sent[1]["data"]["tag"] == sent[0]["data"]["tag"]
    assert "importance" in sent[1]["data"] and "importance" not in sent[0]["data"]
    assert _kinds(coord) == [(SYS_INTERNET_DOWN, went, None), (SYS_INTERNET_UP, back, back - went)]
    assert [(e["kind"], e["name"], e["devices"], e["device_ids"]) for e in (downs[0], ups[0])] == [("internet", "internet", 0, [])] * 2
    assert ups[0]["for_seconds"] == back - went


@pytest.mark.parametrize("seconds", [1, 31, 63, 100])
async def test_a_router_restarting_is_not_an_outage(hass: HomeAssistant, monkeypatch, freezer, seconds):
    """A router that restarts each night cuts it for about a minute."""
    freezer.move_to(START)
    coord, sent = await _house(hass, monkeypatch)
    _os(hass, True)
    await _pass(hass, freezer, coord, 2)
    freezer.tick(timedelta(seconds=47))
    _os(hass, False)
    freezer.tick(timedelta(seconds=min(seconds, 13)))
    coord.internet_tick()
    if seconds > 13:
        freezer.tick(timedelta(seconds=min(seconds - 13, 60)))
        coord.internet_tick()
        freezer.tick(timedelta(seconds=max(0, seconds - 73)))
    _os(hass, True)
    await _pass(hass, freezer, coord, 5)
    assert not sent and not _kinds(coord) and coord.internet_down_at is None
    # It is in the record, so a house's short cuts can be counted.
    assert [row[2] for row in coord.data[DATA_INTERNET]["log"]] == ["up", "down", "up"]


async def test_a_short_return_does_not_end_the_outage(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    coord, sent = await _house(hass, monkeypatch)
    _os(hass, False)
    went = dt_util.utcnow().timestamp()
    await _pass(hass, freezer, coord, 4)
    _os(hass, True)
    await _pass(hass, freezer, coord, 1)
    _os(hass, False)
    await _pass(hass, freezer, coord, 3)
    assert coord.internet_down_at == went and len(sent) == 1
    _os(hass, True)
    await _pass(hass, freezer, coord, 3)
    assert coord.internet_down_at is None and len(sent) == 2 and len(_kinds(coord)) == 2


async def test_a_host_that_slept_declares_nothing_on_waking(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    coord, sent = await _house(hass, monkeypatch)
    _os(hass, False)
    freezer.tick(timedelta(hours=3))
    coord.internet_tick()
    assert coord.internet_down_at is None
    _os(hass, True)
    await _pass(hass, freezer, coord, 3)
    assert not sent


# ------------------------------------------------------- who decides


async def test_the_chosen_sensor_decides_and_the_system_does_not(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    _router(hass, "online")
    coord, sent = await _house(hass, monkeypatch, {CONF_INTERNET_SENSORS: [ROUTER]})
    _os(hass, False)
    await _pass(hass, freezer, coord, 5)
    assert coord.internet_deciding() == [ROUTER] and not sent
    # With no reading from it, the system decides.
    _router(hass, "unavailable")
    await hass.async_block_till_done()
    await _pass(hass, freezer, coord, 3)
    assert coord.internet_deciding() == [OS_SOURCE] and len(sent) == 1


async def test_down_only_when_all_the_chosen_say_so(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    _router(hass, "online")
    _stick(hass, "on")
    coord, sent = await _house(hass, monkeypatch, {CONF_INTERNET_SENSORS: [ROUTER, STICK]})
    _router(hass, "offline")
    await hass.async_block_till_done()
    await _pass(hass, freezer, coord, 6)
    assert not sent
    _stick(hass, "off")
    await hass.async_block_till_done()
    both = dt_util.utcnow().timestamp()
    await _pass(hass, freezer, coord, 3)
    assert coord.internet_down_at == both


ANY = {CONF_INTERNET_SENSORS: [ROUTER, STICK], CONF_INTERNET_WHEN: INTERNET_WHEN_ANY}


async def test_any_one_of_the_chosen_can_be_enough(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    _router(hass, "online")
    _stick(hass, "on")
    coord, sent = await _house(hass, monkeypatch, ANY)
    await _pass(hass, freezer, coord, 2)
    _stick(hass, "off")
    await hass.async_block_till_done()
    went = dt_util.utcnow().timestamp()
    await _pass(hass, freezer, coord)
    assert coord.internet_down_at is None, "the two minutes stay"
    await _pass(hass, freezer, coord)
    assert coord.internet_down_at == went and len(sent) == 1
    assert coord.internet_page()["any"] is True
    # The other goes too, and the first comes back: down until none says so.
    _router(hass, "offline")
    _stick(hass, "on")
    await _pass(hass, freezer, coord, 5)
    assert coord.internet_down_at == went
    _router(hass, "online")
    await _pass(hass, freezer, coord, 3)
    assert coord.internet_down_at is None and len(sent) == 2


@pytest.mark.parametrize("state", ["unavailable", "unknown"])
async def test_any_one_ignores_a_sensor_with_no_reading(hass: HomeAssistant, monkeypatch, freezer, state):
    freezer.move_to(START)
    _router(hass, "online")
    _stick(hass, "on")
    coord, sent = await _house(hass, monkeypatch, ANY)
    await _pass(hass, freezer, coord, 2)
    _stick(hass, state)
    await _pass(hass, freezer, coord, 10)
    assert coord.internet_down_at is None and not sent
    # Neither has a reading, and Home Assistant OS has never said it is down.
    _router(hass, state)
    _os(hass, True)
    await _pass(hass, freezer, coord, 10)
    assert coord.internet_down_at is None and not sent


async def test_any_one_waits_for_the_sensor_that_said_so(hass: HomeAssistant, monkeypatch, freezer):
    """A router that restarts takes its sensor with it: losing its reading
    is not the internet coming back. After half an hour it is ignored."""
    freezer.move_to(START)
    _router(hass, "online")
    _stick(hass, "on")
    coord, sent = await _house(hass, monkeypatch, ANY)
    await _pass(hass, freezer, coord, 2)
    _router(hass, "offline")
    await _pass(hass, freezer, coord, 3)
    assert coord.internet_down_at is not None
    _router(hass, "unavailable")
    await _pass(hass, freezer, coord, 28)
    assert coord.internet_down_at is not None and len(sent) == 1
    await _pass(hass, freezer, coord, 5)
    assert coord.internet_down_at is None and len(sent) == 2


async def test_a_word_that_is_not_a_choice_means_all(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    _router(hass, "online")
    _stick(hass, "off")
    coord, _sent = await _house(hass, monkeypatch, {**ANY, CONF_INTERNET_WHEN: "sometimes"})
    await _pass(hass, freezer, coord, 5)
    assert coord.internet_down_at is None and coord.internet_page()["any"] is False


async def test_the_router_going_with_it_does_not_end_the_outage(hass: HomeAssistant, monkeypatch, freezer):
    """The router's sensor goes with the router, and the system's last
    word, from before the outage, still says up."""
    freezer.move_to(START)
    _router(hass, "online")
    coord, sent = await _house(hass, monkeypatch, {CONF_INTERNET_SENSORS: [ROUTER]})
    _os(hass, True)
    await _pass(hass, freezer, coord, 2)
    _router(hass, "offline")
    await hass.async_block_till_done()
    went = dt_util.utcnow().timestamp()
    await _pass(hass, freezer, coord, 3)
    _router(hass, "unavailable")
    await hass.async_block_till_done()
    await _pass(hass, freezer, coord, 6)
    assert coord.internet_down_at == went and len(sent) == 1
    # The system finds out, then finds it back.
    _os(hass, False)
    await _pass(hass, freezer, coord, 2)
    _os(hass, True)
    await _pass(hass, freezer, coord, 3)
    assert coord.internet_down_at is None and len(sent) == 2


async def test_no_way_to_know_says_nothing(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    coord, sent = await _house(hass, monkeypatch, supervisor=False)
    await _pass(hass, freezer, coord, 5)
    assert not sent and "internet" not in coord.network_keys()
    # A sensor in the house gives it a row, to be chosen.
    _router(hass, "offline")
    await _pass(hass, freezer, coord, 11)
    assert "internet" in coord.network_keys() and not sent
    assert coord.internet_status()["words"] == "No sensor chosen"


async def test_an_outage_nothing_can_end_is_closed_without_an_alert(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    _router(hass, "offline")
    coord, sent = await _house(hass, monkeypatch, {CONF_INTERNET_SENSORS: [ROUTER]}, supervisor=False)
    await _pass(hass, freezer, coord, 4)
    assert len(sent) == 1
    hass.config_entries.async_update_entry(coord.entry, options={**coord.entry.options, CONF_INTERNET_SENSORS: []})
    await _pass(hass, freezer, coord, 2)
    assert coord.internet_down_at is None and len(sent) == 1


@pytest.mark.parametrize("news", [
    None, {}, {"event": "job"}, {"event": "supervisor_update", "update_key": "network"},
    {"event": "supervisor_update", "update_key": "network", "data": {"interfaces": []}},
    {"event": "supervisor_update", "update_key": "supervisor", "data": {"host_internet": False}},
    {"event": "supervisor_update", "update_key": "network", "data": {"host_internet": None}},
    {"event": "supervisor_update", "update_key": "network", "data": {"host_internet": "no"}},
])
async def test_other_news_from_the_supervisor_says_nothing(hass: HomeAssistant, monkeypatch, freezer, news):
    freezer.move_to(START)
    coord, sent = await _house(hass, monkeypatch)
    async_dispatcher_send(hass, "supervisor_event", news)
    await _pass(hass, freezer, coord, 5)
    assert not sent and coord.internet_reading() is None


# ------------------------------------------------------- the readings


@pytest.mark.parametrize("value, more, said", [
    ("on", {}, True), ("off", {}, False), ("Online", {}, True), ("offline", {}, False), ("up", {}, True), ("Down", {}, False),
    ("Connected", {}, True), ("Disconnected", {}, False), ("going_up", {}, None), ("unknown", {}, None),
    ("unavailable", {}, None), ("12.4", {}, None), ("on", {"device_class": "problem"}, False),
    ("off", {"device_class": "problem"}, True),
])
def test_what_a_sensor_says(value, more, said):
    assert reading_of(State("sensor.x", value, more)) is said


async def test_the_sensors_the_house_has_are_found(hass: HomeAssistant, monkeypatch, freezer):
    registry = er.async_get(hass)

    def add(domain, platform, key, name, value="on", translation=None, entry=None, **attributes):
        made = registry.async_get_or_create(domain, platform, key, suggested_object_id=key,
                                            translation_key=translation, config_entry=entry)
        hass.states.async_set(made.entity_id, value, {"friendly_name": name, **attributes})
        return made.entity_id

    out, home = (MockConfigEntry(domain="ping", options={"host": host}) for host in ("1.1.1.1", "192.168.1.20"))
    for entry in (out, home):
        entry.add_to_hass(hass)
        entry.mock_state(hass, ConfigEntryState.LOADED)
    wanted = {
        add("binary_sensor", "smlight", "slzb_internet", "SLZB-06M Internet", translation="internet", device_class="connectivity"),
        add("binary_sensor", "fritz", "fritz_connection", "FRITZ!Box Connection", translation="is_connected", device_class="connectivity"),
        add("sensor", "tplink_router", "router_internet_status", "TP-Link Router Internet status", "online"),
        add("binary_sensor", "ping", "cloudflare", "1.1.1.1", entry=out, device_class="connectivity"),
        add("binary_sensor", "template", "wan_ok", "WAN OK", device_class="connectivity"),
    }
    add("binary_sensor", "ping", "nas", "NAS", entry=home, device_class="connectivity")
    add("sensor", "tplink_router", "wan_ip", "Router WAN IP", "up")
    add("sensor", "speedtest", "internet_speed", "Internet speed", "up")
    add("switch", "esphome", "background_internet", "Allow Background Internet Access")
    add("binary_sensor", "mqtt", "swan_lamp", "Swan Lamp", device_class="connectivity")
    add("binary_sensor", "test", "internet_radio", "Internet Radio playing")
    coord, _sent = await _house(hass, monkeypatch)
    assert set(coord.internet_candidates()) == wanted


async def test_the_setting_offers_them_and_keeps_what_is_chosen(hass: HomeAssistant, monkeypatch, freezer):
    _router(hass, "online")
    coord, _sent = await _house(hass, monkeypatch, {CONF_INTERNET_SENSORS: ["binary_sensor.gone"]})
    flow = await hass.config_entries.options.async_init(coord.entry.entry_id)
    form = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "internet"})
    assert form["type"] is FlowResultType.FORM
    field = next(iter(form["data_schema"].schema.values()))
    assert [row["value"] for row in field.config["options"]] == ["binary_sensor.gone", ROUTER]
    assert field.config["options"][1]["label"] == f"TP-Link Router Internet status ({ROUTER})"
    [when] = [key for key in form["data_schema"].schema if key == CONF_INTERNET_WHEN]
    assert when.default() == "all"
    await hass.config_entries.options.async_configure(flow["flow_id"], {
        CONF_INTERNET_SENSORS: [f" {ROUTER} ", ROUTER, "not an entity"], CONF_INTERNET_WHEN: INTERNET_WHEN_ANY})
    assert coord.entry.options[CONF_INTERNET_SENSORS] == [ROUTER]
    assert coord.entry.options[CONF_INTERNET_WHEN] == INTERNET_WHEN_ANY


# -------------------------------------------- restarts and storage


async def test_an_outage_open_across_a_restart_ends_once(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    coord, sent = await _house(hass, monkeypatch)
    _os(hass, False)
    went = dt_util.utcnow().timestamp()
    await _pass(hass, freezer, coord, 3)
    assert len(sent) == 1
    # The next run: the same data, every reading heard anew.
    coord.internet_start()
    await _pass(hass, freezer, coord, 3)
    assert coord.internet_down_at == went and len(sent) == 1
    _os(hass, False)
    await _pass(hass, freezer, coord, 3)
    assert len(sent) == 1
    _os(hass, True)
    await _pass(hass, freezer, coord, 3)
    assert coord.internet_down_at is None and len(sent) == 2
    assert sent[1]["message"].startswith("The internet came back at ")


@pytest.mark.parametrize("damaged", [
    "text", [], 7, {"down_at": "x"}, {"log": 5, "outages": "no"}, {"log": [None, [1], ["a", "b", "up"], [2e9, 3, "up"]]},
    {"outages": [None, {}, {"start": "x"}, {"start": 1.8e9, "end": "x"}, {"start": 1.8e9, "integrations": 4},
                 {"start": 1.8e9, "end": None, "integrations": {"met": None, "x": {"went": "y"}}}]},
    {"been_up": 4}, {"been_up": [None, ["x"], 3]},
])
async def test_a_damaged_record_is_read_with_care(hass: HomeAssistant, monkeypatch, freezer, damaged):
    freezer.move_to(START)
    coord, sent = await _house(hass, monkeypatch)
    coord.data[DATA_INTERNET] = damaged
    coord.internet_start()
    _os(hass, True)
    await _pass(hass, freezer, coord, 2)
    _os(hass, False)
    await _pass(hass, freezer, coord, 3)
    _os(hass, True)
    await _pass(hass, freezer, coord, 3)
    assert len(sent) == 2
    assert coord.internet_page() and coord.internet_diagnostics()


# ---------------------------------------------- the brief and the tab


async def test_the_brief_tells_it_and_the_tab_lists_it(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    coord, _sent = await _house(hass, monkeypatch)
    _os(hass, False)
    await _pass(hass, freezer, coord, 52)
    row = next(r for r in coord.dashboard_networks() if r["key"] == "internet")
    assert row["name"] == "Internet" and row["status"]["words"] == "Down" and row["last_outage"]["open"] is True
    _os(hass, True)
    await _pass(hass, freezer, coord, 3)
    down, up = (next(r for r in coord.data[DATA_SYSTEM_EVENTS] if r["kind"] == kind) for kind in (SYS_INTERNET_DOWN, SYS_INTERNET_UP))
    assert any(said.startswith("The internet was down for 52m, from ") for said in coord._quiet_run_sentences([down, up]))
    # A short one is in the log and not in the summary (rule BRIEF-03).
    assert coord._quiet_run_sentences([down, {**up, "duration": 240.0}]) == []
    page = coord.dashboard_network("internet")
    assert page["status"]["words"] == "Connected" and len(page["outages"]) == 1
    assert page["outages"][0]["what"] == "Internet" and page["outages"][0]["duration"] == 52 * 60
    assert page["internet"]["sources"] == [{
        "source": OS_SOURCE, "entity_id": None, "name": "Home Assistant OS", "says": "up",
        "since": dt_util.utc_from_timestamp(up["when"]).isoformat(), "chosen": False, "decides": True, "been_up": True}]
    # Never on the Problem List.
    assert not coord.todo_items and "internet" not in coord.suppressed_down_counts


async def test_none_is_said_only_for_the_time_it_was_watched(hass: HomeAssistant, monkeypatch, freezer):
    """A house a day into watching read "None in the last 30 days", the
    day after an outage nobody watched (rule UP-22)."""
    freezer.move_to(START)
    coord, _sent = await _house(hass, monkeypatch)
    _os(hass, True)
    await _pass(hass, freezer, coord, 1)
    began = coord.data[DATA_INTERNET]["log"][0][0]

    def said():
        row = next(r for r in coord.dashboard_networks() if r["key"] == "internet")
        page = coord.dashboard_network("internet")
        assert row["watched_from"] == page["watched_from"]
        return row["watched_from"]

    assert dt_util.parse_datetime(said()).timestamp() == began
    assert all(r["watched_from"] is None for r in coord.dashboard_networks() if r["key"] != "internet")
    # A record without the moment: its first news.
    coord.data[DATA_INTERNET] = {"log": [[began + 5, OS_SOURCE, "up"], [began, "sensor.x", "up"]], "been_up": [OS_SOURCE], "outages": []}
    assert dt_util.parse_datetime(said()).timestamp() == began
    # Its log keeps 30 days; the moment stays.
    freezer.tick(29 * 86400)
    assert said() is not None
    freezer.tick(2 * 86400)
    assert said() is None
    coord.data[DATA_INTERNET] = {"watched": "x", "log": []}
    assert said() is None


# ------------------------------------------------- what went with it


async def test_what_became_unavailable_during_it_is_kept(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    registry = er.async_get(hass)
    entities = {
        name: registry.async_get_or_create("sensor", platform, name, suggested_object_id=name).entity_id
        for platform, name in (("met", "sky"), ("tuya", "plug_a"), ("tuya", "plug_b"), ("mqtt", "door"), ("mqtt", "old"))
    }
    for name, eid in entities.items():
        hass.states.async_set(eid, "unavailable" if name == "old" else "1")
    coord, _sent = await _house(hass, monkeypatch)
    await _pass(hass, freezer, coord, 30)
    _os(hass, False)
    await _pass(hass, freezer, coord, 5)
    hass.states.async_set(entities["sky"], "unavailable")
    sky = dt_util.utcnow().timestamp()
    await _pass(hass, freezer, coord, 2)
    hass.states.async_set(entities["plug_a"], "unavailable")
    await _pass(hass, freezer, coord, 2)
    _os(hass, True)
    await _pass(hass, freezer, coord, 3)
    hass.states.async_set(entities["sky"], "2")
    await _pass(hass, freezer, coord, 1)
    back = dt_util.utcnow().timestamp()
    outage = coord.internet_diagnostics()["outages"][0]
    kept = {row["integration"]: row for row in outage["integrations"]}
    assert set(kept) == {"met", "tuya"}
    assert kept["met"]["went"] == sky and kept["met"]["back"] == back and kept["met"]["entities"] == kept["met"]["of"] == 1
    assert kept["tuya"]["entities"] == 1 and kept["tuya"]["of"] == 2 and kept["tuya"]["back"] is None
    # Later failures are not the outage's.
    hass.states.async_set(entities["door"], "unavailable")
    await _pass(hass, freezer, coord, 2)
    assert set(coord.data[DATA_INTERNET]["outages"][0]["integrations"]) == {"met", "tuya"}


async def test_the_night_of_27_december(hass: HomeAssistant, monkeypatch, freezer):
    """A real night: the router knew 8 minutes before the coordinators and
    the system, then restarted."""
    night = datetime(2026, 12, 27, 2, 0, tzinfo=dt_util.get_time_zone("America/Guayaquil"))
    await hass.config.async_set_time_zone("America/Guayaquil")
    freezer.move_to(night)
    _router(hass, "online")
    _stick(hass, "on")
    coord, sent = await _house(hass, monkeypatch, {CONF_INTERNET_SENSORS: [ROUTER]})
    _os(hass, True)
    steps = [
        ("02:22:43", lambda: _router(hass, "offline")), ("02:30:42", lambda: _stick(hass, "off")),
        ("02:31:08", lambda: _os(hass, False)), ("02:31:55", lambda: _router(hass, "unavailable")),
        ("02:33:08", lambda: _router(hass, "offline")), ("03:15:09", lambda: _router(hass, "online")),
        ("03:15:21", lambda: _stick(hass, "on")), ("03:18:12", lambda: _os(hass, True)),
    ]
    at = night
    for clock, act in steps:
        hour, minute, second = map(int, clock.split(":"))
        when = night.replace(hour=hour, minute=minute, second=second)
        while at + timedelta(seconds=60) <= when:
            at += timedelta(seconds=60)
            freezer.move_to(at)
            coord.internet_tick()
        freezer.move_to(when)
        act()
        await hass.async_block_till_done()
    for _ in range(5):
        at += timedelta(seconds=60)
        freezer.move_to(at)
        coord.internet_tick()
        await hass.async_block_till_done(wait_background_tasks=True)
    assert [m["message"] for m in sent] == [
        "The internet went down at 2:22 AM.", "The internet came back at 3:15 AM after 52m."]
    log = coord.internet_diagnostics()["log"]
    first = {row["entity_id"]: row["at"] for row in reversed(log) if row["said"] == "down"}
    assert first[OS_SOURCE] - first[ROUTER] == 505 and first[STICK] - first[ROUTER] == 479


async def test_the_download_hides_whose_sensor_it_is(hass: HomeAssistant, monkeypatch, freezer):
    """With Share Names in Diagnostics off, a source goes out under its
    device's stand-in, in the sources and in the log alike (STOR-21)."""
    freezer.move_to(START)
    device, (entity,) = register_device(hass, "aunt_marthas_router", "Aunt Marthas Router")
    renamed = "sensor.aunt_marthas_router_internet_status"
    er.async_get(hass).async_update_entity(entity, new_entity_id=renamed)
    hass.states.async_set(renamed, "online", {"friendly_name": "Aunt Marthas Router Internet status"})
    entry_options = {CONF_INTERNET_SENSORS: [renamed], CONF_SHARE_NAMES: False}
    coord, _ = await _house(hass, monkeypatch, entry_options)
    hass.states.async_set(renamed, "offline")
    await hass.async_block_till_done()
    assert coord.internet_diagnostics()["sources"], "the test proves nothing without a source"

    download = await async_get_config_entry_diagnostics(hass, coord.entry)

    text = json.dumps(download, default=str).lower()
    assert "martha" not in text
    record = download["classification"]["internet"]
    assert record["sources"][0]["entity_id"].startswith("sensor.device_")
    assert {row["entity_id"] for row in record["log"]} == {record["sources"][0]["entity_id"]}


async def test_a_source_that_was_never_up_decides_nothing(hass: HomeAssistant, monkeypatch, freezer):
    """A network that blocks the page Home Assistant OS tests has it say
    "no internet" for good, on a house whose internet is fine."""
    freezer.move_to(START)
    coord, sent = await _house(hass, monkeypatch, been_up=False)
    _os(hass, False)
    await _pass(hass, freezer, coord, 30)

    assert _kinds(coord) == [] and sent == []
    assert coord.internet_status()["words"] == "Not heard from yet"
    row = coord.internet_page()["sources"][0]
    assert (row["says"], row["decides"], row["been_up"]) == ("down", False, False)

    # Up once, its next word counts.
    _os(hass, True)
    await _pass(hass, freezer, coord, 3)
    _os(hass, False)
    await _pass(hass, freezer, coord, 4)
    assert [row[0] for row in _kinds(coord)] == [SYS_INTERNET_DOWN]


async def test_a_house_starting_after_a_power_cut_waits_for_its_router(hass: HomeAssistant, monkeypatch, freezer):
    """The router is up minutes after Home Assistant: that is no outage.
    One that lasts past the startup is told, from when it was first said."""
    freezer.move_to(START)
    coord, sent = await _house(hass, monkeypatch)
    _os(hass, True)
    coord._grace_until = START.timestamp() + 300
    _os(hass, False)
    await _pass(hass, freezer, coord, 4)
    _os(hass, True)
    await _pass(hass, freezer, coord, 6)
    assert _kinds(coord) == [] and sent == []

    began = dt_util.utcnow().timestamp()
    coord._grace_until = began + 300
    _os(hass, False)
    await _pass(hass, freezer, coord, 4)
    assert _kinds(coord) == []
    await _pass(hass, freezer, coord, 3)
    assert [row[0] for row in _kinds(coord)] == [SYS_INTERNET_DOWN] and len(sent) == 1
    assert coord.internet_down_at == began


# ------------------------------------------- nothing that could say so


def _said(coord):
    return [row["text"] for row in coord._recommendation_entries() if row["key"] == "internet_source"]


async def test_a_house_with_nothing_to_ask_is_told_what_to_add(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    coord, _sent = await _house(hass, monkeypatch, supervisor=False)
    [line] = _said(coord)
    assert line.startswith("Internet Outages Can't Be Detected: nothing tells Device Sentinel whether your internet is up.")
    assert "add the Ping integration with 1.1.1.1 as its host" in line and line.endswith("choose the new sensor under Internet Sensors.")
    # Once the house has one, it is the one to choose.
    _router(hass, "online")
    coord._internet_listen()
    assert _said(coord)[0].endswith("In Device Sentinel's settings, open Internet and choose TP-Link Router Internet status under Internet Sensors.")
    _stick(hass, "on")
    coord._internet_listen()
    assert "choose SLZB Internet or TP-Link Router Internet status under" in _said(coord)[0]


async def test_nothing_is_said_in_a_startup_nor_where_something_decides(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    _router(hass, "online")
    coord, _sent = await _house(hass, monkeypatch, {CONF_INTERNET_SENSORS: [ROUTER]}, supervisor=False)
    assert not _said(coord)
    # A chosen sensor that is quiet for now has said so before.
    _router(hass, "unavailable")
    await hass.async_block_till_done()
    await _pass(hass, freezer, coord, 65)
    assert not _said(coord)
    # Gone from Home Assistant, it never will.
    hass.states.async_remove(ROUTER)
    await hass.async_block_till_done()
    assert _said(coord)[0].startswith("Internet Outages Can't Be Detected: the sensor you chose is no longer in Home Assistant.")
    monkeypatch.setattr(coord, "_in_startup_grace", lambda: True)
    assert not _said(coord)


async def test_home_assistant_os_decides_so_nothing_is_said(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    coord, _sent = await _house(hass, monkeypatch, been_up=False)
    await _pass(hass, freezer, coord, 70)
    # Its check has not been read: nothing is known, so nothing is said.
    assert not _said(coord)
    _os(hass, True)
    await hass.async_block_till_done()
    assert not _said(coord)


async def test_a_check_the_network_blocks_is_said_after_an_hour(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    coord, _sent = await _house(hass, monkeypatch, been_up=False)
    _os(hass, False)
    await hass.async_block_till_done()
    await _pass(hass, freezer, coord, 50)
    assert not _said(coord)
    await _pass(hass, freezer, coord, 11)
    assert _said(coord)[0].startswith("Internet Outages Can't Be Detected: Home Assistant OS tests your internet connection, and the test has failed")
    _os(hass, True)
    await hass.async_block_till_done()
    assert not _said(coord)


async def test_chosen_sensors_that_never_say_up_are_said_after_an_hour(hass: HomeAssistant, monkeypatch, freezer):
    freezer.move_to(START)
    _router(hass, "17.2")
    _stick(hass, "off")
    coord, _sent = await _house(hass, monkeypatch, {CONF_INTERNET_SENSORS: [ROUTER, STICK]}, supervisor=False, been_up=False)
    assert not _said(coord)
    await _pass(hass, freezer, coord, 61)
    assert _said(coord)[0].startswith("Internet Outages Can't Be Detected: the sensors you chose have not said that your internet is up")
