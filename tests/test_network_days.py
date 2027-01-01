# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_days.py, Version: 0.33.14 (2026-12-31)

"""The network's counts kept by the day, the coordinator's messages beside
the commands of a change, and why a device's commands failed (rules
STACK-28, SIG-31, DEV-22)."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import DATA_NETWORK_DAYS, DATA_NETWORK_STUDY, STACK_Z2M
from custom_components.device_sentinel.network_changes import around_changes, beside_changes
from custom_components.device_sentinel.network_days import add_up, clean_network_days
from custom_components.device_sentinel.normalise import check_storage
from custom_components.device_sentinel.study_network import FIELDS

from .test_network_health_study import FAILED, NCP, PING, ROUTE, _house, _log

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
ANSWERED, UNANSWERED = (str(FIELDS.index(name)) for name in ("radio_delivered", "radio_not_acknowledged"))


async def test_a_finished_day_is_kept_after_its_hours_are_gone(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    coord = house.coord
    freezer.move_to("2026-12-20T20:00:00+00:00")
    _log(hass, NCP, "info")
    await hass.async_block_till_done()
    day = coord.network_health(STACK_Z2M)["days"][0]
    coord.netstudy_fold()
    # Today is not finished, so it is not kept yet.
    assert coord.data[DATA_NETWORK_DAYS] == {}
    for _night in range(20):
        freezer.tick(timedelta(days=1))
        coord.netstudy_fold()
    assert coord.data[DATA_NETWORK_STUDY][STACK_Z2M]["hours"] == {}
    health = coord.network_health(STACK_Z2M)
    assert health["days"][0] == day and day["answered"] == 683 and day["sent_again"] > 0
    assert len(health["days"]) == 21 and not health["days"][1]["heard"]
    assert check_storage({DATA_NETWORK_DAYS: coord.data[DATA_NETWORK_DAYS]}) == []
    download = coord.netstudy_download()["networks"][STACK_Z2M]["days"]
    assert [row["radio_delivered"] for row in download.values()] == [683]


async def test_the_days_are_kept_as_long_as_the_history(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    coord = house.coord
    freezer.move_to("2026-12-20T20:00:00+00:00")
    keep, today = int(coord.retention_days), date(2026, 12, 20)
    days = {(today - timedelta(days=back)).isoformat(): {ANSWERED: 5} for back in (-3, 0, 1, keep, keep + 1)}
    coord.data[DATA_NETWORK_DAYS] = {STACK_Z2M: days, "gone": {"2020-01-01": {ANSWERED: 1}}}
    coord.netstudy_fold()
    assert set(coord.data[DATA_NETWORK_DAYS][STACK_Z2M]) == {(today - timedelta(days=back)).isoformat() for back in (1, keep)}
    assert "gone" not in coord.data[DATA_NETWORK_DAYS]


async def test_a_day_kept_is_not_added_up_again(hass: HomeAssistant, mqtt_mock, freezer):
    """Fourteen days later the first of its hours are gone, and what is
    left of it is not the day."""
    house = await _house(hass, freezer)
    coord = house.coord
    freezer.move_to("2026-12-20T20:00:00+00:00")
    _log(hass, NCP, "info")
    await hass.async_block_till_done()
    for _night in range(3):
        freezer.tick(timedelta(days=1))
        coord.netstudy_fold()
    for row in coord.data[DATA_NETWORK_STUDY][STACK_Z2M]["hours"].values():
        row[ANSWERED] = 1
    coord.netstudy_fold()
    assert coord.network_health(STACK_Z2M)["days"][0]["answered"] == 683


async def test_the_last_counters_of_a_day_are_in_it(hass: HomeAssistant, mqtt_mock, freezer):
    """They come after midnight, when the day has been kept."""
    await hass.config.async_set_time_zone("UTC")
    house = await _house(hass, freezer)
    coord = house.coord
    freezer.move_to("2026-12-20T23:05:00+00:00")
    _log(hass, NCP, "info")
    await hass.async_block_till_done()
    freezer.move_to("2026-12-21T00:00:10+00:00")
    coord.netstudy_fold()
    freezer.move_to("2026-12-21T00:05:00+00:00")
    _log(hass, NCP, "info")
    await hass.async_block_till_done()
    for _night in range(16):
        assert coord.network_health(STACK_Z2M)["days"][0]["answered"] == 2 * 683
        freezer.tick(timedelta(days=1))
        coord.netstudy_fold()
    assert coord.network_health(STACK_Z2M)["days"][1]["answered"] == 0


async def test_switched_off_the_days_are_dropped(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer, {"measure_network_health": False})
    coord = house.coord
    coord.data[DATA_NETWORK_DAYS] = {STACK_Z2M: {"2026-12-19": {ANSWERED: 5, UNANSWERED: 5}}}
    assert coord.network_messages(STACK_Z2M) == {} and coord.device_failures(house.hall.id) is None
    coord.netstudy_fold()
    assert DATA_NETWORK_DAYS not in coord.data


@pytest.mark.parametrize("damaged", [
    None, 5, "x", [], {3: {}}, {"z2m": []}, {"z2m": {"2026-13-40": {"1": 2}, "x": {"1": 2}, "2026-12-01": 7, "2026-12-02": {"1": -4, "2": True, "999": 1, "a": 3, "3": 1e9}}},
])
async def test_damaged_days_are_read_with_care(hass: HomeAssistant, mqtt_mock, freezer, damaged):
    assert all(rows == {} for rows in clean_network_days(damaged).values())
    house = await _house(hass, freezer)
    house.coord.data[DATA_NETWORK_DAYS] = damaged
    house.coord.netstudy_fold()
    assert house.coord.network_health(STACK_Z2M)["days"] == []


def test_a_highest_is_kept_and_not_added():
    waiting = str(FIELDS.index("mqtt_waiting_max"))
    assert list(add_up({"1797796800": {waiting: 4, "0": 1}, "1797800400": {waiting: 3, "0": 2}}).values()) == [{waiting: 4, "0": 3}]


def _days(first: date, rows: list[tuple[int, int]]) -> dict[str, dict[str, int]]:
    return {(first + timedelta(days=i)).isoformat(): {"commands": sent, "missed": bad, "slow": 0} for i, (sent, bad) in enumerate(rows)}


def test_the_messages_stand_beside_the_commands_of_a_change():
    first, change = date(2026, 12, 1), {"day": "2026-12-06"}
    today = date(2026, 12, 11)
    commands = _days(first, [(200, 10)] * 11)
    around = around_changes(commands, [change], today)
    beside_changes(around, _days(first, [(20000, 1000)] * 5 + [(20000, 900)] + [(20000, 100)] * 5), [change], today)
    [row] = around
    assert row["result"] == "same" and row["messages"]["result"] == "fewer"
    assert row["messages"]["before"] == {"days": 5, "commands": 100000, "failed": 5000}
    assert row["messages"]["after"] == {"days": 5, "commands": 100000, "failed": 500}


@pytest.mark.parametrize("counted_from", [6, 7, 12])
def test_messages_counted_on_one_side_only_are_left_out(counted_from):
    first, change, today = date(2026, 12, 1), {"day": "2026-12-06"}, date(2026, 12, 11)
    around = around_changes(_days(first, [(200, 10)] * 11), [change], today)
    beside_changes(around, _days(date(2026, 12, counted_from), [(20000, 100)] * (12 - counted_from)), [change], today)
    assert "messages" not in around[0]


async def test_why_a_devices_commands_failed(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    coord = house.coord
    freezer.move_to("2026-12-20T20:00:00+00:00")
    _log(hass, FAILED)
    freezer.tick(timedelta(hours=1))
    _log(hass, FAILED + " again")
    _log(hass, FAILED.replace("timed out after 10000ms", "MAC no ack"))
    # A failed ping and a lost path are not commands.
    _log(hass, PING.replace("attempt N", "attempt 2"), "warning")
    _log(hass, ROUTE, "info")
    await hass.async_block_till_done()
    found = coord.device_failures(house.hall.id)
    assert (found["failed"], found["days"], found["network_name"]) == (3, 14, "Zigbee2MQTT")
    assert sum(row["times"] for row in found["reasons"]) == 3
    assert found["reasons"][0]["times"] == 2 and found["reasons"][0]["last"] == "2026-12-20T21:00:00+00:00"
    assert coord.dashboard_device(house.hall.id)["failures"] == found
    json.dumps(found, allow_nan=False)
    coord.device_networks = lambda _device: 1 / 0
    assert coord._device_failures_safe(house.hall.id) is None


async def test_a_device_zigbee2mqtt_could_not_set_up_says_so(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    freezer.move_to("2026-12-20T20:00:00+00:00")
    page = lambda: house.coord.dashboard_device(house.hall.id)["setup"]  # noqa: E731
    assert page() is None
    failed = "z2m: Failed to configure 'Hall Light', attempt 1 (Error: Bind 0x00bb/1 genPowerCfg failed"
    _log(hass, failed)
    freezer.tick(timedelta(minutes=5))
    _log(hass, failed.replace("attempt 1", "attempt 2"))
    await hass.async_block_till_done()
    assert page() == {"network_name": "Zigbee2MQTT", "at": dt_util.utcnow().replace(microsecond=0).isoformat()}
    _log(hass, "z2m: Successfully configured 'Hall Light' (definition v0.0.0)", "info")
    await hass.async_block_till_done()
    assert page() is None


async def test_a_device_with_no_failed_command_has_no_such_section(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    _log(hass, ROUTE, "info")
    await hass.async_block_till_done()
    assert house.coord.device_failures(house.hall.id) is None
    assert house.coord.device_failures("nobody") is None
