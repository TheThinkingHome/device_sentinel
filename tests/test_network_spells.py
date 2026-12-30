# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_spells.py, Version: 0.33.9 (2026-12-30)

"""A Zigbee2MQTT network's bad spells, what else happened in them, and
this week against the last (rule STACK-30)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import DATA_NETWORK_HOURS, STACK_Z2M
from custom_components.device_sentinel.network_changes import around_changes, beside_changes
from custom_components.device_sentinel.network_spells import (
    BAD_LEAST,
    bad_from,
    bad_spells,
    by_luck,
    judged_hours,
)

from .test_network_health_study import _house

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
HALL = "0x00bb"
NOW = datetime(2026, 12, 20, 12, 30, tzinfo=dt_util.UTC)
START = int(datetime(2026, 12, 6, tzinfo=dt_util.UTC).timestamp())
LAST = int((NOW.timestamp() - START) // 3600)


def _hour(bad: int = 10, failed: int = 0) -> list[int]:
    return [1000 - bad, bad, failed, 0]


async def _network(hass: HomeAssistant, freezer, bad: dict[int, int] | None = None, seen=None, hours: int = LAST, first: int = 0):
    """Hours of 1,000 messages from START, 1% with no
    answer but for those given, by how many hours after it."""
    await hass.config.async_set_time_zone("UTC")
    house = await _house(hass, freezer)
    freezer.move_to(NOW)
    house.coord.data[DATA_NETWORK_HOURS] = {STACK_Z2M: {
        "hours": {str(START + 3600 * n): _hour((bad or {}).get(n, 10), 2 if n in (bad or {}) else 0) for n in range(first, hours)},
        "seen": {str(START + 3600 * n): row for n, row in (seen or {}).items()},
    }}
    return house


def _at(hours: int) -> str:
    return dt_util.utc_from_timestamp(START + 3600 * hours).isoformat()


# ------------------------------------------------------- what is bad


def test_bad_is_three_times_this_houses_own_middle_hour_and_never_under_five_percent():
    now = START + 3600 * 48.0
    quiet = {START + 3600 * n: 0.01 for n in range(48)}
    assert bad_from(quiet, now) == (0.01, BAD_LEAST)
    assert bad_from(dict.fromkeys(quiet, 0.04), now) == (0.04, pytest.approx(0.12))
    assert bad_from(dict(list(quiet.items())[:23]), now) is None, "a day of hours before anything is called bad"
    # A month ago says nothing about what is usual now.
    assert bad_from(quiet, now + 29 * 86400) is None


def test_an_hour_with_few_messages_says_nothing():
    assert judged_hours({1: [50, 49, 0, 0], 2: [50, 50, 0, 0], 3: [0, 0, 0, 0]}) == {2: 0.5}


def test_one_better_hour_does_not_end_a_spell_and_two_do():
    shares = {START + 3600 * n: 0.3 if n in (2, 4, 7) else 0.0 for n in range(10)}
    assert [((a - START) // 3600, (b - START) // 3600) for a, b in bad_spells(shares, 0.1)] == [(2, 5), (7, 8)]
    # An hour with no numbers between two bad ones is not a better one.
    del shares[START + 3600 * 3]
    assert len(bad_spells(shares, 0.1)) == 2


def test_luck():
    assert by_luck(10, 0, 0.3) == pytest.approx(1)
    assert by_luck(3, 3, 0.5) == pytest.approx(0.125)
    assert by_luck(26, 19, 0.33) < 0.001 < by_luck(29, 10, 0.33)
    # A year of hours is a number too large to count the ways of.
    assert 0.4 < by_luck(8640, 2880, 1 / 3) < 0.6
    assert by_luck(4, 0, 0.0) == by_luck(4, 4, 1.0) == 1.0


# ----------------------------------------------------- the network's page


async def test_a_spell_says_when_how_bad_and_what_else_happened(hass: HomeAssistant, mqtt_mock, freezer):
    seen = {200: {HALL: [4, 1]}, 201: {HALL: [2, 0], "0xgone": [9, 0]}, 202: {HALL: [50, 0]}}
    house = await _network(hass, freezer, {200: 200, 201: 400}, seen)
    page = house.coord.network_health(STACK_Z2M)["spells"]
    [spell] = page["spells"]
    assert (spell["start"], spell["end"], spell["hours"], spell["share"], spell["failed"]) == (_at(200), _at(202), 2, 0.3, 4)
    assert spell["offline"] == [{"device_id": house.hall.id, "name": "Hall Light", "times": 1}]
    assert spell["rejoined"] == [{"device_id": None, "name": "a device no longer here", "times": 9},
                                 {"device_id": house.hall.id, "name": "Hall Light", "times": 6}]
    assert page["open"] is False and page["middle"] == 0.01 and page["limit"] == BAD_LEAST
    assert page["from"] == _at(0) and page["latest"] == _at(LAST)
    assert page["turning"] == [], "one spell is no pattern"
    json.dumps(page, allow_nan=False)


async def test_a_network_in_trouble_now_says_so(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _network(hass, freezer, {LAST - 1: 300, LAST - 2: 300})
    assert house.coord.network_spells(STACK_Z2M)["open"] is True
    # Nothing counted since: it is not known to be in trouble now.
    freezer.tick(timedelta(hours=3))
    assert house.coord.network_spells(STACK_Z2M)["open"] is False


async def test_it_says_what_it_waits_for(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _network(hass, freezer, {LAST - 3: 900}, first=LAST - 10)
    page = house.coord.network_spells(STACK_Z2M)
    assert (page["judged"], page["needed"], page["limit"], page["spells"], page["busiest"]) == (10, 24, None, [], [])
    assert all(day["bad"] == 0 for day in page["days"])
    house.coord.data[DATA_NETWORK_HOURS] = {}
    assert house.coord.network_health(STACK_Z2M)["spells"] is None


async def test_what_turns_up_in_bad_spells_more_than_chance_gives(hass: HomeAssistant, mqtt_mock, freezer):
    bad = {n: 300 for n in range(10, 250, 24)}
    often = {n: {HALL: [1, 0]} for n in bad}
    house = await _network(hass, freezer, bad, often)
    [row] = house.coord.network_spells(STACK_Z2M)["turning"]
    assert (row["name"], row["what"], row["hours"], row["inside"], row["chance"]) == ("Hall Light", "rejoined", 10, 10, 0.3)
    # As often at any other time: nothing to tell.
    house = await _network(hass, freezer, bad, {n: {HALL: [1, 1]} for n in range(0, 300, 2)})
    assert house.coord.network_spells(STACK_Z2M)["turning"] == []


async def test_the_hours_of_the_day_that_are_bad_the_most(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _network(hass, freezer, {24 * day + at: 300 for day in range(12) for at in (9, 10, 11, 20)})
    assert house.coord.network_spells(STACK_Z2M)["busiest"] == [[9, 12]]
    # At any time of day, none is named.
    house = await _network(hass, freezer, {n: 300 for n in range(0, LAST, 7)})
    assert house.coord.network_spells(STACK_Z2M)["busiest"] == []


async def test_this_week_beside_the_last(hass: HomeAssistant, mqtt_mock, freezer):
    # The last seven days begin 192 hours after the first.
    bad = {n: 500 for n in range(200, 210)}
    seen = {30: {HALL: [2, 0]}, **{n: {HALL: [10, 0]} for n in range(200, 240)}}
    house = await _network(hass, freezer, bad, seen)
    page = house.coord.network_spells(STACK_Z2M)
    now, before = page["weeks"]
    assert (now["bad"], now["failed"], now["rejoined"], now["days"], now["enough"]) == (10, 20, 400, 7, True)
    assert (before["bad"], before["failed"], before["rejoined"], before["counted"], before["enough"]) == (0, 0, 2, 168, True)
    [row] = page["rejoins"]
    assert (row["name"], row["times"], row["change"]) == ("Hall Light", 400, "more")
    assert row["before"] == pytest.approx(2 / 6.75, abs=0.1) and row["a_day"] == pytest.approx(400 / (156 / 24), abs=0.1)


async def test_a_week_before_rejoins_were_counted_is_not_a_week_without_them(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _network(hass, freezer, seen={250: {HALL: [90, 0]}})
    page = house.coord.network_spells(STACK_Z2M)
    now, before = page["weeks"]
    assert (now["rejoined"], now["rejoin_hours"], now["counted"]) == (90, LAST - 250, LAST - 192) and before["rejoined"] is None
    # None ever seen may be none counted yet, so no number is given.
    house.coord.data[DATA_NETWORK_HOURS][STACK_Z2M]["seen"] = {}
    assert [week["rejoined"] for week in house.coord.network_spells(STACK_Z2M)["weeks"]] == [None, None]
    assert page["rejoins"][0]["before"] is None and page["rejoins"][0]["change"] is None


async def test_the_squares_are_the_houses_own_hours(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _network(hass, freezer, {230: 300})
    await hass.config.async_set_time_zone("America/Guayaquil")
    page = house.coord.network_spells(STACK_Z2M)
    days = {row["day"]: row["cells"] for row in page["hours"]}
    # 230 hours after midnight UTC is 14:00, and 09:00 in Ecuador.
    assert days["2026-12-15"][9] == 0.3 and days["2026-12-15"][8] == 0.01
    assert list(days)[0] == "2026-12-06" and list(days)[-1] == "2026-12-20" and all(len(row) == 24 for row in days.values())
    assert days["2026-12-06"][0] == 0.01 and days["2026-12-20"][8] is None
    daily = {row["day"]: row for row in page["days"]}
    assert (daily["2026-12-15"]["judged"], daily["2026-12-15"]["bad"]) == (24, 1)


async def test_an_hour_the_clocks_go_back_over_is_both(hass: HomeAssistant, mqtt_mock, freezer):
    await hass.config.async_set_time_zone("America/Chicago")
    house = await _house(hass, freezer)
    freezer.move_to("2026-11-02T12:00:00+00:00")
    twice = [int(datetime(2026, 11, 1, hour, tzinfo=dt_util.UTC).timestamp()) for hour in (6, 7)]
    house.coord.data[DATA_NETWORK_HOURS] = {STACK_Z2M: {"hours": {str(twice[0]): [100, 0, 0, 0], str(twice[1]): [0, 100, 0, 0]}, "seen": {}}}
    page = house.coord.network_spells(STACK_Z2M)
    assert page["hours"][0]["cells"][1] == 0.5 and page["hours"][0]["cells"][2] is None


async def test_bad_hours_stand_beside_a_change(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _network(hass, freezer, {n: 300 for n in range(0, 160, 3)})
    bad = house.coord.network_bad_hours(STACK_Z2M)
    assert bad["2026-12-06"] == {"commands": 24, "missed": 8, "slow": 0}
    commands = {day: {"commands": 50, "missed": 1, "slow": 0} for day in bad}
    changes = [{"day": "2026-12-13", "kind": None}]
    today = NOW.date()
    around = around_changes(commands, changes, today)
    beside_changes(around, bad, changes, today, "bad_hours")
    assert around[0]["bad_hours"]["result"] == "fewer" and "messages" not in around[0]
    assert house.coord.network_bad_hours("zha") == {}


async def test_a_page_that_cannot_work_it_out_shows_the_rest(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    house = await _network(hass, freezer)
    monkeypatch.setattr(house.coord, "network_hour_rows", lambda _key: 1 / 0)
    assert house.coord.network_health(STACK_Z2M)["spells"] is None
