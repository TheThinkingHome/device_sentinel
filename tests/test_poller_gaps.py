# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_poller_gaps.py, Version: 0.30.15 (2026-11-30)

"""The gap a poller's stop is judged against, counted by day (rule UP-20).

A tester's Tado asks its cloud every 5 minutes while a room heats and
every 30 while none does. Judged on its devices' recent longest gaps,
days of heating taught a 5-minute gap, and the first quiet night read as
Tado stopped updating. Each day now keeps the steps of gap it saw; a step
seen on 10 of the last 180 days, or on 3 of the last 14, is regular, and
the longer regular step of the two is the gap. Tado's is never under its
known 30 minutes.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_POLLER_GAP_DAYS,
    DATA_POLLERS,
    DATA_SYSTEM_EVENTS,
    DEV_DAILY_MAX,
    DEV_LAST_ACTIVITY,
    STARTUP_GRACE_SECONDS,
    SYS_INTEGRATION_DOWN,
    SYS_KIND,
)
from custom_components.device_sentinel.poller_gaps import (
    gap_step,
    gap_words,
    step_words,
    steps_up_to,
    steps_words,
    window_reading,
)
from tests.helpers import register_fleet, setup_coordinator

TODAY = date(2026, 11, 30)


@pytest.mark.parametrize(
    ("seconds", "step"),
    [
        (10, 0), (29, 0), (38, 1), (60, 1), (150, 3), (269, 4),
        (270, 5), (300, 5), (28 * 60, 30), (32 * 60, 30), (33 * 60, 35),
        (62 * 60, 60), (63 * 60, 60), (100 * 60, 105), (187 * 60, 180),
        (11.3 * 3600, 660), (24 * 3600, 1440), (30 * 3600, 1500),
    ],
)
def test_each_gap_is_rounded_to_a_step_of_its_band(seconds, step):
    """1-minute steps under 5 minutes, 5-minute steps to 1 hour, 15-minute
    steps to 3 hours, then hours."""
    assert gap_step(seconds) == step


@pytest.mark.parametrize("value", [None, -1, float("nan"), float("inf"), True, "30"])
def test_a_gap_that_cannot_be_read_is_not_counted(value):
    assert gap_step(value) is None


def test_the_steps_read_as_the_page_says_them():
    assert [step_words(m) for m in (0, 4, 30, 60, 75, 180, 660, 1500)] == [
        "Under 1 min", "4 min", "30 min", "1 h", "1 h 15", "3 h", "11 h", "Over 24 h"]
    assert gap_words(30) == "30 minutes" and gap_words(0) == "under 1 minute" and gap_words(105) == "1 hour 45 minutes"
    assert steps_up_to(65)[:7] == [0, 1, 2, 3, 4, 5, 10] and steps_up_to(65)[-2:] == [55, 60]
    assert steps_up_to(240)[-4:] == [150, 165, 180, 240]


def test_each_page_names_the_steps_its_own_chart_uses():
    assert steps_words([5, 10, 30, 60]) == "in 5-minute steps"
    assert steps_words([0, 1, 2]) == "in 1-minute steps"
    assert steps_words([5, 30, 75, 90]) == "in 5-minute steps up to an hour, and 15-minute steps up to 3 hours"
    assert steps_words([0, 5, 240, 1500]) == (
        "in 1-minute steps under 5 minutes, 5-minute steps up to an hour, and 1-hour steps beyond 3 hours")
    assert steps_words([]) is None


def _days(pattern: dict[int, list[int]]) -> dict[str, list[int]]:
    """Days ago to the steps that day saw."""
    return {(TODAY - timedelta(days=ago)).isoformat(): steps for ago, steps in pattern.items()}


def test_two_days_of_an_outage_are_never_regular():
    stored = _days({ago: [5, 30] for ago in range(40)} | {3: [5, 30, 90], 20: [5, 30, 90]})
    reading = window_reading(stored, TODAY, 180, 10)
    assert reading["regular"] == 30 and reading["recorded"] == 40
    assert dict(reading["counts"])[90] == 2


def test_a_cold_spell_keeps_the_quiet_nights_gap():
    """Fourteen days of heating show only 5 minutes; the 180 days still
    hold the 30-minute nights, and the longer is used."""
    stored = _days({ago: [5] for ago in range(14)} | {ago: [5, 30] for ago in range(14, 60)})
    assert window_reading(stored, TODAY, 14, 3)["regular"] == 5
    assert window_reading(stored, TODAY, 180, 10)["regular"] == 30


def test_a_new_slower_speed_counts_on_its_third_day():
    stored = _days({ago: [5, 30] for ago in range(3, 60)} | {0: [5, 60], 1: [5, 60], 2: [5, 60]})
    assert window_reading(stored, TODAY, 14, 3)["regular"] == 60
    stored.pop(TODAY.isoformat())
    assert window_reading(stored, TODAY, 14, 3)["regular"] == 30


def test_days_older_than_the_window_are_not_read():
    stored = _days({ago: [5, 30] for ago in range(180, 200)})
    assert window_reading(stored, TODAY, 180, 10) == {
        "days": 180, "need": 10, "recorded": 0, "counts": [], "regular": None}


def test_a_stored_record_that_cannot_be_read_is_left_out():
    stored = {"not a day": [5], "2026-11-29": "5", "2026-11-28": [5, "x", True, -3, 99999], 7: [5]}
    assert window_reading(stored, TODAY, 180, 1)["counts"] == [(5, 1)]
    assert window_reading(["2026-11-29"], TODAY, 180, 1)["recorded"] == 0


async def _alarm(hass: HomeAssistant, freezer, domain: str = "alarm", devices: int = 4, gap: float = 360.0):
    source = MockConfigEntry(domain=domain, title="Alarm.com" if domain == "alarm" else "Tado")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    fleet = register_fleet(hass, source, devices)
    coord = await setup_coordinator(hass)
    for device, _entity in fleet:
        coord.data[DATA_DEVICES].setdefault(device.id, {})[DEV_DAILY_MAX] = [gap] * 5
    coord._fold_pollers((dt_util.now().date() - timedelta(days=1)).isoformat())
    assert coord.is_known_poller(domain)
    # Home Assistant's own name for each, as a loaded integration gives it.
    coord._integration_title = lambda name: {"tado": "Tado", "alarm": "Alarm.com"}.get(name, name)
    freezer.tick(timedelta(seconds=STARTUP_GRACE_SECONDS + 5 + 3 * 3600))
    return source, fleet, coord


def _silent_since(coord, fleet, seconds_ago: float) -> float:
    last = dt_util.utcnow().timestamp() - seconds_ago
    for device, _entity in fleet:
        coord.data[DATA_DEVICES][device.id][DEV_LAST_ACTIVITY] = last
        coord._heard_at[device.id] = last
    return last


def _stopped(coord) -> bool:
    return any(row.get(SYS_KIND) == SYS_INTEGRATION_DOWN for row in coord.data.get(DATA_SYSTEM_EVENTS) or [])


async def test_with_nothing_counted_the_earlier_gap_is_used(hass: HomeAssistant, freezer):
    """An Alarm.com that has just been updated has no days counted,
    so the gap found before is used and it is never left unwatched."""
    _source, _fleet, coord = await _alarm(hass, freezer)
    reading = coord.poller_gap_reading("alarm")
    assert reading["source"] == "earlier" and reading["gap"] == pytest.approx(360.0)
    assert reading["stop_after"] == 720.0


async def test_a_counted_gap_replaces_the_earlier_one(hass: HomeAssistant, freezer):
    _source, fleet, coord = await _alarm(hass, freezer)
    today = dt_util.as_local(dt_util.utcnow()).date()
    coord.data[DATA_POLLER_GAP_DAYS] = {"alarm": {
        (today - timedelta(days=ago)).isoformat(): [0, 1] for ago in range(12)}}
    reading = coord.poller_gap_reading("alarm")
    assert reading["source"] == "measured" and reading["gap"] == 60.0
    assert reading["stop_after"] == 600.0, "never under 10 minutes"
    _silent_since(coord, fleet, 9 * 60)
    coord._sample_integrations(dt_util.utcnow().timestamp())
    assert not _stopped(coord)
    _silent_since(coord, fleet, 11 * 60)
    coord._sample_integrations(dt_util.utcnow().timestamp())
    assert _stopped(coord)


async def test_tado_is_never_judged_under_its_30_minutes(hass: HomeAssistant, freezer):
    """A Tado after a cold spell, whose days show only its 5-minute
    updates: judged against its known 30 minutes, so 59 minutes of quiet
    is not a stop, and 61 minutes is."""
    _source, fleet, coord = await _alarm(hass, freezer, domain="tado", gap=300.0)
    today = dt_util.as_local(dt_util.utcnow()).date()
    coord.data[DATA_POLLER_GAP_DAYS] = {"tado": {
        (today - timedelta(days=ago)).isoformat(): [0, 5] for ago in range(20)}}
    reading = coord.poller_gap_reading("tado")
    assert reading["source"] == "floor" and reading["gap"] == 1800.0 and reading["stop_after"] == 3600.0
    _silent_since(coord, fleet, 59 * 60)
    coord._sample_integrations(dt_util.utcnow().timestamp())
    assert not _stopped(coord), "a quiet night after a cold spell is not a stop"
    _silent_since(coord, fleet, 61 * 60)
    coord._sample_integrations(dt_util.utcnow().timestamp())
    assert _stopped(coord)


async def test_tado_with_nothing_counted_uses_its_known_gap(hass: HomeAssistant, freezer):
    _source, _fleet, coord = await _alarm(hass, freezer, domain="tado", gap=300.0)
    reading = coord.poller_gap_reading("tado")
    assert reading["source"] == "known" and reading["gap"] == 1800.0


async def test_a_longer_measured_gap_beats_the_known_one(hass: HomeAssistant, freezer):
    _source, _fleet, coord = await _alarm(hass, freezer, domain="tado", gap=300.0)
    today = dt_util.as_local(dt_util.utcnow()).date()
    coord.data[DATA_POLLER_GAP_DAYS] = {"tado": {
        (today - timedelta(days=ago)).isoformat(): [5, 45] for ago in range(4)}}
    reading = coord.poller_gap_reading("tado")
    assert reading["source"] == "measured" and reading["gap"] == 45 * 60.0
    assert reading["short"]["regular"] == 45 and reading["long"]["regular"] is None


async def test_reports_are_counted_by_day_for_their_integration(hass: HomeAssistant, freezer):
    """Each update ends a gap of its integration: the steps a day saw are
    kept once each, the devices of one update seconds apart are one update,
    a gap across the start of the run is not counted, and a gap while the
    integration's stop is told is not counted either."""
    _source, fleet, coord = await _alarm(hass, freezer)
    devices = [device.id for device, _entity in fleet]
    coord._domain_heard = {}
    now = dt_util.utcnow().timestamp()
    coord._note_poller_gap(devices[0], now - 3 * 3600 - 10 * 3600)  # before the run: only a start
    coord._note_poller_gap(devices[1], now - 2 * 3600)  # across the run's start: not counted
    coord._note_poller_gap(devices[2], now - 2 * 3600 + 30 * 60)
    coord._note_poller_gap(devices[3], now - 2 * 3600 + 60 * 60)
    coord._note_poller_gap(devices[0], now - 2 * 3600 + 60 * 60 + 2)  # the same update
    coord._note_poller_gap(devices[1], now - 2 * 3600 + 60 * 60 + 40)  # 38 seconds on, as Alarm.com
    day = dt_util.as_local(dt_util.utcnow()).date().isoformat()
    assert coord.data[DATA_POLLER_GAP_DAYS]["alarm"] == {day: [1, 30]}
    entry_id = coord._entry_of_device[devices[0]]
    coord._integration_told.add(entry_id)
    coord._note_poller_gap(devices[1], now)
    assert coord.data[DATA_POLLER_GAP_DAYS]["alarm"] == {day: [1, 30]}, "a stop's silence is not a gap"
    coord._integration_told.discard(entry_id)
    coord._note_poller_gap(devices[2], now + 19)
    assert coord.data[DATA_POLLER_GAP_DAYS]["alarm"] == {day: [1, 30]}, "19 seconds apart is one update"
    coord._note_poller_gap(devices[3], now + 19 + 150)
    assert coord.data[DATA_POLLER_GAP_DAYS]["alarm"] == {day: [1, 3, 30]}


async def test_a_device_off_the_beat_does_not_split_the_gaps(hass: HomeAssistant, freezer):
    """Alarm.com's cameras report on a timer of their own; only the devices
    a poller is judged on count (rule UP-17)."""
    from custom_components.device_sentinel.const import POLLER_DEVICES

    _source, fleet, coord = await _alarm(hass, freezer)
    devices = [device.id for device, _entity in fleet]
    coord.data[DATA_POLLERS]["alarm"][POLLER_DEVICES] = devices[:3]
    coord._domain_heard = {}
    now = dt_util.utcnow().timestamp()
    coord._note_poller_gap(devices[0], now - 600)
    coord._note_poller_gap(devices[3], now - 300)
    coord._note_poller_gap(devices[1], now)
    day = dt_util.as_local(dt_util.utcnow()).date().isoformat()
    assert coord.data[DATA_POLLER_GAP_DAYS]["alarm"] == {day: [10]}


async def test_an_integration_that_is_not_a_poller_is_not_counted(hass: HomeAssistant, freezer):
    source = MockConfigEntry(domain="hue")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    fleet = register_fleet(hass, source, 2)
    coord = await setup_coordinator(hass)
    now = dt_util.utcnow().timestamp()
    coord._note_poller_gap(fleet[0][0].id, now - 60)
    coord._note_poller_gap(fleet[1][0].id, now)
    assert not coord.data.get(DATA_POLLER_GAP_DAYS)


async def test_midnight_keeps_180_days(hass: HomeAssistant, freezer):
    _source, _fleet, coord = await _alarm(hass, freezer)
    coord.data[DATA_POLLER_GAP_DAYS] = {
        "alarm": {(TODAY - timedelta(days=ago)).isoformat(): [5] for ago in (0, 179, 180, 300)} | {"bad": [5]},
        "gone": {(TODAY - timedelta(days=200)).isoformat(): [5]},
        "broken": "x",
    }
    coord._trim_poller_gaps(TODAY.isoformat())
    assert coord.data[DATA_POLLER_GAP_DAYS] == {
        "alarm": {TODAY.isoformat(): [5], (TODAY - timedelta(days=179)).isoformat(): [5]}}


async def test_a_store_that_is_not_a_mapping_is_replaced(hass: HomeAssistant, freezer):
    _source, _fleet, coord = await _alarm(hass, freezer)
    coord.data[DATA_POLLER_GAP_DAYS] = ["not", "a", "mapping"]
    assert coord.poller_gap_reading("alarm")["source"] == "earlier"
    assert coord.data[DATA_POLLER_GAP_DAYS] == {}


def _counted(coord, domain: str, pattern: dict[int, list[int]]) -> None:
    today = dt_util.as_local(dt_util.utcnow()).date()
    coord.data[DATA_POLLER_GAP_DAYS] = {domain: {
        (today - timedelta(days=ago)).isoformat(): steps for ago, steps in pattern.items()}}


async def test_the_tado_page_says_what_was_measured_and_used(hass: HomeAssistant, freezer):
    """The words on the Tado page after a cold spell."""
    _source, _fleet, coord = await _alarm(hass, freezer, domain="tado", gap=300.0)
    _counted(coord, "tado", {ago: [5, 20] for ago in range(14)} | {ago: [5, 30] for ago in range(14, 47)}
             | {3: [5, 20, 90], 30: [5, 30, 90]})
    page = coord.dashboard_integration("tado")
    section = page["gaps"]
    assert section["intro"][0] == (
        "These charts are for Tado's integration, not its devices. Tado's cloud sends updates on a schedule, "
        "so Device Sentinel learns Tado's normal reporting interval. When no Tado device has updated for twice "
        "that learned interval (gap), Tado is listed as Stopped Updating.")
    long, short = section["charts"]
    assert (long["title"], long["detail"]) == ("Last 180 Days", "47 days recorded · regular at 10 days")
    assert (short["title"], short["detail"]) == ("Last 14 Days", "14 days recorded · regular at 3 days")
    assert long["regular"] == 30 and short["regular"] == 20
    assert [bar["label"] for bar in long["bars"]][:2] == ["5 min", "10 min"] and long["bars"][-1]["label"] == "1 h 30"
    assert {bar["step"]: bar["days"] for bar in long["bars"]}[90] == 2
    assert section["floor"] == 30 and section["floor_words"] == "Tado's known gap"
    assert section["lines"] == [
        "Tado's gap measured 30 minutes from the last 180 days and 20 minutes from the last 14 days. "
        "In order to eliminate false detection, the larger of the two measurements will be used.",
        "Tado is listed as Stopped Updating after 60 minutes with no update from any Tado device.",
    ]
    assert section["intro"][1] == (
        "Each bar is a gap between updates, in 5-minute steps up to an hour, and 15-minute steps up to 3 hours. "
        "Its height is the number of days that gap was seen. A gap is regular when its bar reaches the dashed line.")
    assert page["devices_words"].startswith("Each Tado device is judged by its own Connection State sensor.")


async def test_the_tado_page_while_learning_names_the_known_gap(hass: HomeAssistant, freezer):
    _source, _fleet, coord = await _alarm(hass, freezer, domain="tado", gap=300.0)
    _counted(coord, "tado", {0: [5], 1: [5]})
    section = coord.dashboard_integration("tado")["gaps"]
    assert section["intro"][1].startswith("Each bar is a gap between updates, in 5-minute steps. Its height")
    assert section["charts"][0]["detail"] == "Learning: 2 of 10 days recorded"
    assert section["charts"][1]["detail"] == "Learning: 2 of 3 days recorded"
    assert section["lines"] == [
        "Tado's gap has not been measured yet. Tado's known polling gap of 30 minutes is used until it is.",
        "Tado is listed as Stopped Updating after 60 minutes with no update from any Tado device.",
    ]
    _counted(coord, "tado", {ago: [5] for ago in range(20)})
    assert coord.dashboard_integration("tado")["gaps"]["lines"][:2] == [
        "Tado's gap measured 5 minutes from the last 180 days and 5 minutes from the last 14 days. "
        "In order to eliminate false detection, the larger of the two measurements will be used.",
        "Tado's known polling gap is 30 minutes, so a shorter measurement is not used.",
    ]


async def test_an_alarm_com_page_says_the_10_minute_minimum(hass: HomeAssistant, freezer):
    _source, _fleet, coord = await _alarm(hass, freezer)
    _counted(coord, "alarm", {ago: [0, 1] for ago in range(12)})
    page = coord.dashboard_integration("alarm")
    section = page["gaps"]
    assert section["intro"][0].startswith("These charts are for Alarm.com's integration, not its devices. Alarm.com sends")
    assert section["floor"] is None and section["floor_words"] is None
    assert section["intro"][1].startswith("Each bar is a gap between updates, in 1-minute steps. Its height")
    assert section["lines"] == [
        "Alarm.com's gap measured 1 minute from the last 180 days and 1 minute from the last 14 days. "
        "In order to eliminate false detection, the larger of the two measurements will be used.",
        "Stopped Updating is never checked sooner than 10 minutes, so Alarm.com is listed as Stopped Updating "
        "after 10 minutes with no update from any Alarm.com device.",
    ]
    assert page["devices_words"] is None
    _counted(coord, "alarm", {})
    assert coord.dashboard_integration("alarm")["gaps"]["lines"][0] == (
        "Alarm.com's gap has not been measured yet, so the gap Device Sentinel found earlier, 5 minutes, "
        "is used until it is.")


async def test_an_integration_that_does_not_report_on_a_schedule_has_no_charts(hass: HomeAssistant, freezer):
    source = MockConfigEntry(domain="hue", title="Hue")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    register_fleet(hass, source, 2)
    coord = await setup_coordinator(hass)
    assert coord.dashboard_integration("hue")["gaps"] is None


async def test_the_download_holds_each_pollers_counted_days(hass: HomeAssistant, freezer):
    from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

    _source, _fleet, coord = await _alarm(hass, freezer, domain="tado", gap=300.0)
    _counted(coord, "tado", {ago: [5, 30] for ago in range(12)})
    data = await async_get_config_entry_diagnostics(hass, coord.entry)
    found = data["classification"]["poller_gaps"]["tado"]
    assert len(found["days"]) == 12
    assert found["reading"] == {"gap": 1800.0, "source": "measured", "stop_after": 3600.0, "floor": 1800.0,
                                "long_regular": 30, "short_regular": 30}
