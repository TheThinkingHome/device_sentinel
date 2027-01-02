# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_wifi_page.py, Version: 0.33.18 (2027-01-01)

"""Network Health for Wi-Fi, and which devices are counted under Wi-Fi
(rules STACK-36, DASH-17, UP-14)."""

from __future__ import annotations

import json
from datetime import timedelta
from time import CLOCK_MONOTONIC, clock_gettime

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    ADDRESS_ROWS_PER_DEVICE,
    DATA_ADDRESS_CHANGES,
    DATA_DEVICES,
    DATA_SHORT_DROP_DAYS,
    DATA_SHORT_DROPS,
    DATA_SYSTEM_EVENTS,
    DEV_FIRST_OBSERVED,
    DEV_SIGNAL_SCALE,
    STACK_ZHA,
    SYS_DURATION,
    SYS_KIND,
    SYS_RESTART,
    SYS_WHEN,
    WIFI_KEY,
)
from tests.test_wifi_addresses import _give
from tests.test_wifi_outage import _house
from tests.test_wifi_row import _judge

KITCHEN, GARAGE, PORCH = "aa:bb:cc:11:22:31", "aa:bb:cc:11:22:32", "aa:bb:cc:11:22:33"


@pytest.fixture
async def house(hass: HomeAssistant, freezer):
    await hass.config.async_set_time_zone("America/Guayaquil")
    freezer.move_to("2026-12-20T23:30:00+00:00")  # 6:30 PM at the house
    coord, trackers, devices, untied = await _house(hass, 6)
    for device in devices:
        coord.data[DATA_DEVICES][device.id][DEV_FIRST_OBSERVED] = "2026-11-20T12:00:00+00:00"
    coord.trackers, coord.them, coord.untied = trackers, devices, untied
    return coord


def _ago(**span) -> float:
    return (dt_util.utcnow() - timedelta(**span)).timestamp()


def _drop(coord, at: int, went: float, length: float = 600.0, signal=None, usual=None) -> None:
    coord.data.setdefault(DATA_SHORT_DROPS, []).append({
        "device_id": coord.them[at].id, "went": went, "length": length, "window": 1200.0,
        "signal_went": signal, "signal_back": None, "signal_usual": usual})


def _day(coord, at: int, day: str, drops: int, total: float) -> None:
    coord.data.setdefault(DATA_SHORT_DROP_DAYS, []).append({
        "device_id": coord.them[at].id, "day": day, "drops": drops, "short": drops, "total": total, "longest": total})


def _row(coord, at: int, when: float, ap: str | None) -> None:
    coord.data.setdefault(DATA_ADDRESS_CHANGES, []).append({"device_id": coord.them[at].id, "when": when, "ip": f"192.168.1.{at}", "ap": ap})


async def test_a_quiet_house(house):
    page = house.network_wifi_health(WIFI_KEY)
    assert page["devices"] == 6 and page["lost"] == [] and page["drops"]["rows"] == [] and page["points"] is None and page["recent"] == []
    assert [row["day"] for row in page["squares"]] == [f"2026-12-{day}" for day in range(14, 21)]
    assert page["squares"][0]["cells"] == [0] * 24
    # The hours to come are not filled.
    assert page["squares"][-1]["cells"] == [0] * 19 + [None] * 5
    assert page["days"][0] == {"day": "2026-11-20", "devices": 0} and len(page["days"]) == 31
    assert all(week["enough"] and week["drops"] == 0 and week["moves"] is None for week in page["weeks"])
    assert house.network_wifi_health(STACK_ZHA) is None
    json.dumps(page)


async def test_the_page_has_it(house):
    assert house.dashboard_network(WIFI_KEY)["wifi_health"]["devices"] == 6


async def test_several_that_went_together(house):
    went = _ago(days=2)
    for at in range(4):
        _drop(house, at, went + at * 100, 600.0 + at * 60, signal=-80, usual=-60.4)
    _drop(house, 4, went + 900)
    _drop(house, 4, _ago(minutes=30), 300.0)
    page = house.network_wifi_health(WIFI_KEY)
    (group,) = page["lost"]
    assert (group["count"], group["more"], group["shortest"], group["longest"], group["now"], group["point"]) == (4, 0, 600.0, 780.0, 0, None)
    key = "2026-12-18 18"
    assert page["names"][key]["names"] == [f"WiFi Device {at}" for at in range(5)]
    assert page["squares"][4]["cells"][18] == 5
    assert [one["name"] for one in page["recent"]] == ["WiFi Device 4"]
    rows = page["drops"]["rows"]
    assert (rows[0]["name"], rows[0]["times"], rows[0]["before"], rows[0]["signal"]) == ("WiFi Device 4", 2, 0, None)
    assert rows[1]["signal"] == [-80, -60]
    assert page["weeks"][0]["drops"] == 6 and page["weeks"][0]["dropped"] == 5


async def test_two_are_no_group(house):
    for at in range(2):
        _drop(house, at, _ago(days=1))
    # Nor is one device three times.
    for at in range(3):
        _drop(house, 3, _ago(days=3) + at * 60, 30.0)
    assert house.network_wifi_health(WIFI_KEY)["lost"] == []


async def test_this_week_beside_the_week_before(house):
    _drop(house, 0, _ago(days=1), 600.0)
    # Folded into its day at midnight, and one not folded yet.
    _day(house, 0, "2026-12-14", 2, 1000.0)
    _day(house, 0, "2026-12-13", 3, 2000.0)
    _day(house, 1, "2026-12-07", 1, 200.0)
    _day(house, 1, "2026-12-06", 9, 200.0)
    page = house.network_wifi_health(WIFI_KEY)
    (row,) = page["drops"]["rows"]
    assert (row["times"], row["before"], row["away"], row["longest"]) == (3, 3, 1600, 1000)
    assert [(week["drops"], week["dropped"], week["away"]) for week in page["weeks"]] == [(3, 1, 1600), (4, 2, 2200)]
    assert {day["day"]: day["devices"] for day in page["days"]}["2026-12-06"] == 1


async def test_a_new_house_has_no_week_before(house):
    for device in house.them:
        house.data[DATA_DEVICES][device.id][DEV_FIRST_OBSERVED] = "2026-12-18T12:00:00+00:00"
    _drop(house, 0, _ago(days=1))
    page = house.network_wifi_health(WIFI_KEY)
    assert not page["weeks"][1]["enough"] and page["drops"]["rows"][0]["before"] is None
    assert page["squares"][3]["cells"] == [None] * 24 and page["squares"][4]["cells"][:7] == [None] * 7 and page["squares"][4]["cells"][7] == 0


async def test_one_away_now(house):
    _judge(house, [house.them[2]], _ago(minutes=40))
    page = house.network_wifi_health(WIFI_KEY)
    (row,) = page["drops"]["rows"]
    assert row["now"] and row["times"] == 1 and abs(row["away"] - 2400) < 2 and page["away"] == 1 and len(page["recent"]) == 1
    # Gone for a month: it is not this week's.
    _judge(house, [house.them[2]], _ago(days=29))
    page = house.network_wifi_health(WIFI_KEY)
    assert page["drops"]["rows"] == [] and page["away"] == 1 and page["weeks"][0]["drops"] == 0


async def test_a_stopped_home_assistant_is_not_a_quiet_hour(house):
    house.data.setdefault(DATA_SYSTEM_EVENTS, []).append({SYS_KIND: SYS_RESTART, SYS_WHEN: _ago(days=1, hours=1), SYS_DURATION: 3 * 3600.0})
    cells = house.network_wifi_health(WIFI_KEY)["squares"][5]["cells"]
    # Back at 5:30 PM after three hours: 3 and 4 PM passed unseen.
    assert cells[14] == 0 and cells[15:17] == [None, None] and cells[17] == 0


async def test_a_wifi_outage_is_marked(house, monkeypatch):
    monkeypatch.setattr(house, "network_outages", lambda key, days=None: [
        {"went_down": dt_util.utc_from_timestamp(_ago(days=1)).isoformat(), "duration": 4000.0, "open": False},
        {"went_down": dt_util.utc_from_timestamp(_ago(hours=1)).isoformat(), "duration": None, "open": True}])
    page = house.network_wifi_health(WIFI_KEY)
    assert page["down"] == ["2026-12-19 18", "2026-12-19 19", "2026-12-20 17", "2026-12-20 18"]
    assert page["weeks"][0]["outages"] == 2
    # One the person expects, as a nightly restart, is no trouble.
    monkeypatch.setattr(house, "outage_is_expected", lambda key, outage: not outage["open"])
    page = house.network_wifi_health(WIFI_KEY)
    assert page["down"] == ["2026-12-20 17", "2026-12-20 18"] and page["weeks"][0]["outages"] == 1


async def test_a_muted_device_is_left_out(house, monkeypatch):
    _drop(house, 0, _ago(days=1))
    house._muted_devices = {house.them[0].id}
    page = house.network_wifi_health(WIFI_KEY)
    assert page["devices"] == 5 and page["drops"]["rows"] == []


# ------------------------------------------------------- access points


async def test_an_access_point_that_lost_its_devices(house):
    for at in range(6):
        _row(house, at, _ago(days=10), KITCHEN if at < 4 else GARAGE)
    for at in range(3):
        _row(house, at, _ago(days=2) + at * 60, GARAGE)
    # Two of Garage's five leave: devices moving, and no access point.
    for at in (4, 5):
        _row(house, at, _ago(days=1), KITCHEN)
    _drop(house, 0, _ago(days=3))
    _drop(house, 1, _ago(days=3))
    _drop(house, 4, _ago(days=3))
    page = house.network_wifi_health(WIFI_KEY)
    points = page["points"]
    (lost,) = points["emptied"]
    assert (lost["point"], lost["devices"], lost["of"]) == (KITCHEN, 3, 4)
    assert {one["name"]: (one["devices"], one["left"]) for one in points["points"]} == {KITCHEN: (3, 3), GARAGE: (3, 2)}
    assert points["movers"] == [] and points["more"] == 5
    assert (page["lost"][0]["point"], page["lost"][0]["on_point"]) == (KITCHEN, 2)
    assert page["weeks"][0]["moves"] == 5 and page["weeks"][1]["moves"] == 0


async def test_a_device_that_moves_all_day(house):
    # Away from home the router names no access point: no move.
    for at in range(ADDRESS_ROWS_PER_DEVICE):
        _row(house, 0, _ago(days=2) + at * 300, None if at % 10 == 5 else KITCHEN if at % 2 else GARAGE)
    for at in range(12):
        _row(house, 1, _ago(days=12 - at), KITCHEN if at % 2 else PORCH)
    points = house.network_wifi_health(WIFI_KEY)["points"]
    first, second = points["movers"]
    assert first["least"] and first["before"] is None and first["between"] == [KITCHEN, GARAGE] and first["times"] > 150
    assert (second["times"], second["before"], second["least"], second["between"]) == (6, 5, False, [KITCHEN, PORCH])
    week = house.network_wifi_health(WIFI_KEY)["weeks"]
    assert week[0]["moves_least"] and week[1]["moves"] is None


async def test_a_big_house_is_quick(house, monkeypatch):
    ids = [f"device{at}" for at in range(300)]
    monkeypatch.setattr(house, "_network_members", lambda: {WIFI_KEY: ids})
    start = _ago(days=6)
    house.data[DATA_ADDRESS_CHANGES] = [
        {"device_id": one, "when": start + row * 2500, "ip": "1", "ap": (KITCHEN, GARAGE, PORCH)[(row + at) % 3]}
        for at, one in enumerate(ids) for row in range(ADDRESS_ROWS_PER_DEVICE)]
    began = clock_gettime(CLOCK_MONOTONIC)
    page = house.network_wifi_health(WIFI_KEY)
    took = clock_gettime(CLOCK_MONOTONIC) - began
    assert took < 2.0 and len(page["points"]["movers"]) == 15 and len(page["points"]["emptied"]) <= 15


async def test_damaged_rows_cost_nothing(house):
    _drop(house, 0, _ago(days=1))
    nan = float("nan")
    house.data[DATA_SHORT_DROPS] += [None, {}, {"device_id": house.them[1].id, "went": "x", "length": 3}, {"device_id": house.them[1].id, "went": nan, "length": nan},
                                     {"device_id": house.them[1].id, "went": _ago(days=-3), "length": 3}]
    house.data[DATA_SHORT_DROP_DAYS] = [None, {"device_id": house.them[1].id, "day": 4}, {"device_id": house.them[1].id, "day": "2026-12-19", "drops": "many"}]
    house.data[DATA_ADDRESS_CHANGES] = [None, {"device_id": house.them[1].id, "when": None, "ap": KITCHEN}, {"device_id": house.them[1].id, "when": _ago(days=1), "ap": 7},
                                        {"device_id": house.them[1].id, "when": 10 ** 30, "ap": KITCHEN}]
    house.data.setdefault(DATA_SYSTEM_EVENTS, []).extend([{SYS_KIND: SYS_RESTART, SYS_WHEN: _ago(hours=2), SYS_DURATION: "x"}])
    for device in house.them:
        house.data[DATA_DEVICES][device.id][DEV_FIRST_OBSERVED] = "nonsense"
    page = house.network_wifi_health(WIFI_KEY)
    assert page["weeks"][0]["drops"] == 1 and page["points"] is None and len(page["days"]) == 1


# ------------------------------------------- who is counted under Wi-Fi


async def test_a_cabled_device_of_an_unifi_house_is_not_on_wifi(hass: HomeAssistant, house):
    """UniFi names the access point of each wireless client and says
    nothing of a cabled one."""
    for at, tracker in enumerate(house.trackers):
        _give(hass, tracker, f"192.168.1.{at}", None if at == 5 else KITCHEN)
    house._rebuild_registry_view()
    cabled = house.them[5].id
    assert cabled in house._network_members()[WIFI_KEY]
    house._sample_addresses(_ago())
    assert cabled not in house._network_members()[WIFI_KEY] and len(house._network_members()[WIFI_KEY]) == 5
    # Its tie, and so the watch for an outage, is as it was.
    assert cabled in house._wifi_ties
    assert house.wifi_diagnostics["on_cable"] == {"wired": 0, "no_access_point": 1}
    # It stays so while it is away.
    _give(hass, house.trackers[5], None, None, "not_home")
    house._sample_addresses(_ago())
    assert cabled not in house._network_members()[WIFI_KEY]


async def test_a_wireless_device_away_is_not_taken_for_a_cabled_one(hass: HomeAssistant, house):
    for at, tracker in enumerate(house.trackers):
        _give(hass, tracker, None, None if at == 5 else KITCHEN, "not_home" if at == 5 else "home")
    house._sample_addresses(_ago())
    assert house.them[5].id in house._network_members()[WIFI_KEY]


async def test_a_router_that_names_no_access_point_says_nothing(hass: HomeAssistant, house):
    for at, tracker in enumerate(house.trackers):
        _give(hass, tracker, f"192.168.1.{at}")
    house._sample_addresses(_ago())
    assert len(house._network_members()[WIFI_KEY]) == 6


async def test_its_own_wifi_signal_counts_without_a_router(hass: HomeAssistant, house):
    untied = house.untied.id
    house.data[DATA_DEVICES][untied][DEV_SIGNAL_SCALE] = "rssi"
    assert untied not in house._network_members()[WIFI_KEY]
    house._watched[untied] = "shelly"
    assert untied in house._network_members()[WIFI_KEY]
    # Not where its router has it on a cable.
    house._wifi_wired_devices = {untied}
    assert untied not in house._network_members()[WIFI_KEY]


async def test_a_wired_device_with_a_signal_is_not_on_wifi(hass: HomeAssistant, house):
    state = hass.states.get(house.trackers[0])
    hass.states.async_set(house.trackers[0], "home", {**state.attributes, "connection": "wired"})
    house._rebuild_registry_view()
    one = house.them[0].id
    house._watched[one] = "esphome"
    house.data[DATA_DEVICES][one][DEV_SIGNAL_SCALE] = "rssi"
    assert one in house._wifi_wired_devices and one not in house._network_members()[WIFI_KEY]


async def test_a_house_that_cannot_see_an_outage_says_so(hass: HomeAssistant, house, monkeypatch):
    house._wifi_ties = {}
    house._watched[house.untied.id] = "shelly"
    house.data[DATA_DEVICES][house.untied.id][DEV_SIGNAL_SCALE] = "rssi"
    (row,) = [row for row in house.dashboard_networks() if row["key"] == WIFI_KEY]
    assert row["watched"] == 1 and row["status"] == {"state": "unknown", "words": "Outages not watched", "since": None}
    page = house.dashboard_network(WIFI_KEY)
    assert page["wifi_health"]["devices"] == 1 and page["wifi_health"]["points"] is None and page["watched"] == 1
