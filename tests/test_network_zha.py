# Copyright (C) 2027 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_zha.py, Version: 0.33.15 (2027-01-01)

"""What happens on a ZHA network, why a device has no route, and the
network's signal by day (rules STACK-27, STACK-33)."""

from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel import stack_zha
from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_NETWORK_STUDY,
    REJOINED_OFTEN,
    STACK_Z2M,
    STACK_ZHA,
)
from custom_components.device_sentinel.network_zha import _signal_by_day
from custom_components.device_sentinel.normalise import check_storage

from .test_network_health_study import STUDY
from .test_network_health_study import _house as _study_house

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
PORCH = "00:11:22:33:44:55:66:77"


class Zha:
    """ZHA's gateway as Device Sentinel reads it: each device's own object."""

    def __init__(self, hass) -> None:
        self.devices = {}
        self.add(PORCH)
        hass.data["zha"] = self.data = SimpleNamespace(gateway_proxy=SimpleNamespace(
            device_proxies=self.devices, gateway=SimpleNamespace(application_controller=SimpleNamespace(state=None, devices={}, topology=None))))

    def add(self, ieee, **has):
        self.devices[ieee] = SimpleNamespace(device=SimpleNamespace(**{
            "available": True, "is_mains_powered": True, "is_coordinator": False, "last_seen": dt_util.utcnow().timestamp(), **has}))
        return self.devices[ieee].device


async def _house(hass: HomeAssistant, freezer, options=None):
    house = await _study_house(hass, freezer, options)
    house.zha = Zha(hass)
    house.observer = stack_zha.make_join_observer(hass, house.coord._record_device_handled, house.coord.zha_happened)
    house.minute = lambda: house.coord._netstudy_tick(dt_util.utcnow().timestamp())
    if options is None:
        house.minute()
    return house


def _joined(house, ieee=PORCH) -> None:
    house.observer._on_message({"type": "device_joined", "device_info": {"ieee": ieee, "nwk": "0x1234"}})


async def test_a_join_with_pairing_closed_is_a_rejoin(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    page = house.coord.network_zha(STACK_ZHA)
    assert page["latest"] == page["rejoins"] == page["offline"] == [] and page["since"]
    for _ in range(3):
        _joined(house)
    page = house.coord.network_zha(STACK_ZHA)
    (row,) = page["rejoins"]
    assert (row["device_id"], row["name"], row["times"], row["before"]) == (house.porch.id, "Porch Light", 3, None) and row["last"]
    (last,) = page["latest"]
    assert (last["what"], last["times"], last["name"]) == ("rejoined", 3, "Porch Light")
    _hours, seen = house.coord.network_hour_rows(STACK_ZHA)
    assert list(seen.values()) == [{PORCH: [3, 0]}]
    assert house.observer.handled == {}, "nobody handled it"


async def test_a_pairing_and_a_removal_are_told_and_are_no_rejoin(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    house.observer._on_message({"type": "log_output"})
    _joined(house)
    for status in ("CONFIGURED", "INITIALIZED"):
        house.observer._on_message({"type": "device_fully_initialized", "device_info": {
            "ieee": PORCH, "device_reg_id": house.porch.id, "pairing_status": status}})
    house.observer._on_message({"type": "device_removed", "device_info": {"ieee": "aa:bb", "user_given_name": "Old Plug"}})
    page = house.coord.network_zha(STACK_ZHA)
    assert page["rejoins"] == []
    assert [(row["what"], row["name"], row["times"]) for row in page["latest"]] == [
        ("device_removed", "Old Plug", 1), ("device_added", "Porch Light", 1)]


async def test_a_router_zha_stops_reaching_goes_offline_once(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    porch = house.zha.devices[PORCH].device
    porch.available = False
    for _ in range(3):
        house.minute()
    porch.available = True
    house.minute()
    porch.available = False
    house.minute()
    (row,) = house.coord.network_zha(STACK_ZHA)["offline"]
    assert (row["name"], row["times"]) == ("Porch Light", 2)


@pytest.mark.parametrize("has", [{"is_mains_powered": False}, {"is_mains_powered": None}, {"is_coordinator": True}])
async def test_a_battery_device_or_the_coordinator_is_no_router(hass: HomeAssistant, mqtt_mock, freezer, has):
    house = await _house(hass, freezer)
    device = house.zha.add(PORCH, **has)
    house.minute()
    device.available = False
    house.minute()
    assert house.coord.network_zha(STACK_ZHA)["offline"] == []


async def test_a_zha_that_loads_again_says_nothing_of_what_was_away(hass: HomeAssistant, mqtt_mock, freezer):
    """A reloaded ZHA makes new objects, and a device it has not heard yet
    can read as away."""
    house = await _house(hass, freezer)
    house.zha = Zha(hass)
    house.zha.devices[PORCH].device.available = False
    house.minute()
    hass.data["zha"] = None
    house.minute()
    assert house.coord.network_zha(STACK_ZHA)["offline"] == []


async def test_the_week_before_is_told_once_it_was_whole(hass: HomeAssistant, mqtt_mock, freezer):
    freezer.move_to("2027-01-01T12:00:00+00:00")
    house = await _house(hass, freezer)
    freezer.tick(timedelta(days=5))
    _joined(house)
    _joined(house)
    freezer.tick(timedelta(days=7))
    _joined(house)
    (row,) = house.coord.network_zha(STACK_ZHA)["rejoins"]
    assert (row["times"], row["before"]) == (1, None), "twelve days were counted"
    freezer.tick(timedelta(days=3))
    house.coord.netstudy_fold()
    (row,) = house.coord.network_zha(STACK_ZHA)["rejoins"]
    assert (row["times"], row["before"]) == (1, 2)


async def test_a_zha_device_that_keeps_rejoining_is_in_the_brief(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    for _ in range(REJOINED_OFTEN):
        _joined(house)
    (row,) = house.coord.rejoin_rows()
    assert (row["name"], row["network"], row["times"]) == ("Porch Light", "ZHA", REJOINED_OFTEN)


async def test_with_network_health_off_nothing_is_kept(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer, {**STUDY, "measure_network_health": False})
    _joined(house)
    assert house.coord.network_zha(STACK_ZHA) is None
    house.coord.netstudy_follow_setting(dt_util.utcnow().timestamp())
    assert STACK_ZHA not in (house.coord.data.get(DATA_NETWORK_STUDY) or {})


async def test_an_address_never_reaches_the_download_or_the_page(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    _joined(house)
    _joined(house, "de:ad:be:ef:00:00:00:01")
    text = json.dumps([house.coord.netstudy_download(), house.coord.dashboard_network(STACK_ZHA)])
    assert PORCH not in text and "de:ad" not in text and "a device no longer here" in text
    assert check_storage(house.coord.data) == []


async def test_what_breaks_in_the_count_never_reaches_zha(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    house = await _house(hass, freezer)

    def broken(*_args):
        raise RuntimeError("no")

    observer = stack_zha.make_join_observer(hass, None, broken)
    observer._on_message({"type": "device_joined", "device_info": {"ieee": PORCH}})
    observer._on_message({"type": "device_removed", "device_info": {"ieee": 7}})
    assert house.coord.network_zha(STACK_Z2M) is None


# ---------------------------------------------------- with no route


async def test_why_a_device_has_no_route(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    ids = [house.porch.id]
    assert house.coord.zha_unplaced(ids) == {"heard": 1, "battery": 0, "silent": 0, "deconz": False}
    house.zha.add(PORCH, is_mains_powered=False)
    assert house.coord.zha_unplaced(ids)["battery"] == 1
    house.zha.add(PORCH, last_seen=dt_util.utcnow().timestamp() - 90000)
    assert house.coord.zha_unplaced(ids) == {"heard": 0, "battery": 0, "silent": 1, "deconz": False}
    (entry,) = hass.config_entries.async_entries("zha")
    hass.config_entries.async_update_entry(entry, data={"radio_type": "deconz"})
    assert house.coord.zha_unplaced(ids)["deconz"] is True
    assert house.coord.zha_unplaced([]) is None
    hass.data["zha"] = None
    assert house.coord.zha_unplaced(ids) is None, "nothing can be read"


# ----------------------------------------------------- signal by day


def _history(values, last, skipped=(), scale="rssi") -> dict:
    return {"signal_scale": scale, "signal_daily_p50": values,
            "daily_dates": {"signal": {"last": last.isoformat(), "count": len(values), "skipped": [list(each) for each in skipped]}}}


async def test_the_middle_and_the_half_around_it(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    house = await _house(hass, freezer)
    yesterday = dt_util.now().date() - timedelta(days=1)
    data = house.coord.data[DATA_DEVICES]
    names = [f"d{i}" for i in range(6)]
    for i, name in enumerate(names):
        data[name] = _history([-60.0 - i * 2] * 4, yesterday)
    data["new"] = _history([-99.0], yesterday)
    data["lqi"] = _history([120.0] * 4, yesterday, scale="lqi")
    data["damaged"] = {"signal_scale": "rssi", "signal_daily_p50": [None, True, "x", -60.0], "daily_dates": "x"}
    monkeypatch.setattr(house.coord, "_network_members", lambda: {STACK_ZHA: [*names, "new", "lqi", "damaged", "gone"]})
    found = house.coord.network_signal_days(STACK_ZHA)
    assert found["first"] == (yesterday - timedelta(days=3)).isoformat() and found["devices"] == 6
    assert found["days"] == [[-65.0, -67.5, -62.5, 6]] * 4
    assert house.coord.network_signal_days(STACK_Z2M) is None
    del data["d1"], data["d2"]
    assert house.coord.network_signal_days(STACK_ZHA) is None, "four devices are too few"


def test_a_skipped_day_is_a_gap():
    last = dt_util.now().date() - timedelta(days=1)
    away = last - timedelta(days=1)
    found = _signal_by_day(_history([-70.0, -71.0], last, [(away.isoformat(), away.isoformat())]), last)
    assert found == {last: -71.0, last - timedelta(days=2): -70.0}
