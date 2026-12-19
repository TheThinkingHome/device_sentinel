# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_carried_level.py, Version: 0.32.3 (2026-12-19)

"""The level carried in at midnight stands in for the day until the
battery reports a new level or voltage; the first such report sets it
aside (rule BAT-06)."""

from __future__ import annotations

import time

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DEV_BATTERY_DAY_COUNTS,
    DEV_BATTERY_DAY_LEVELS,
    DEV_BATTERY_DAY_RANGES,
    DEV_BATTERY_DAY_SPOKEN,
    DEV_BATTERY_VOLTS_LAST,
    DEV_LAST_ACTIVITY,
)
from custom_components.device_sentinel.detect_battery import (
    battery_day_high,
    battery_day_range,
    battery_spoke,
    battery_spoken,
    battery_today,
    close_battery_day,
    note_battery_sample,
    note_battery_volts,
)
from custom_components.device_sentinel.normalise import check_records

from .test_battery_day_ranges import DAY, _battery_device, _noon, _record
from tests.helpers import registry_settled, setup_coordinator


def _carried(level: float, heard_times: int = 3) -> dict:
    """A record just past midnight holding `level`, then heard at that
    level `heard_times` more times in the device's other messages."""
    record = _record(level=level, heard=_noon(DAY))
    close_battery_day(record, DAY, 90)
    for _ in range(heard_times):
        note_battery_sample(record, level)
    return record


def test_the_first_new_level_sets_the_carried_level_aside():
    """Door 2nd Bedroom: 0% carried in and repeated in
    every check-in overnight, then 8% reported at 03:57."""
    record = _carried(0.0, heard_times=26)
    assert not battery_spoken(record)
    battery_spoke(record, 8.0)
    note_battery_sample(record, 8.0)
    assert battery_spoken(record)
    assert record[DEV_BATTERY_DAY_LEVELS] == [8.0]
    assert battery_today(record) == {"high": 8.0, "low": 8.0}
    assert battery_day_high(record) == 8.0


def test_a_steady_battery_keeps_its_carried_level():
    record = _carried(87.0)
    assert battery_today(record) == {"high": 87.0, "low": 87.0}
    assert battery_day_high(record) == 87.0
    assert battery_day_range(record) == (87.0, 87.0)


def test_a_device_not_heard_today_has_no_level_for_it():
    record = _carried(87.0, heard_times=0)
    assert battery_day_high(record) is None


def test_a_new_voltage_is_the_battery_speaking():
    """Its percentage stayed at 60.5 but the voltage moved: a fresh report,
    so the day starts from it, and the carried tallies are set aside."""
    record = _carried(60.5)
    note_battery_volts(record, 2.6)
    assert not battery_spoken(record)
    note_battery_volts(record, 2.6)
    assert not battery_spoken(record), "the same voltage repeated says nothing new"
    note_battery_volts(record, 2.7)
    assert battery_spoken(record)
    # Whole numbers, as every level of the day is kept.
    assert record[DEV_BATTERY_DAY_LEVELS] == [float(round(60.5))]
    assert record[DEV_BATTERY_DAY_COUNTS] == [1]


def test_the_first_voltage_after_an_upgrade_is_not_a_report():
    record = _carried(60.0)
    record[DEV_BATTERY_VOLTS_LAST] = None
    note_battery_volts(record, 2.9)
    assert not battery_spoken(record)
    assert record[DEV_BATTERY_VOLTS_LAST] == 2.9


def test_a_sag_after_the_first_report_still_decides_nothing():
    record = _carried(10.0)
    battery_spoke(record, 2.0)
    battery_spoke(record, 8.0)
    for _ in range(3):
        note_battery_sample(record, 8.0)
    assert battery_today(record) == {"high": 8.0, "low": 8.0}


def test_one_report_alone_decides_the_day():
    """Motion Master Shower: 60.5% carried, one report of
    57.5% at 15:33 and nothing after it. The day's high is 57.5, not
    nothing, and not the carried 60.5."""
    record = _carried(60.5)
    battery_spoke(record, 57.5)
    assert battery_day_high(record) == 58.0
    assert battery_day_range(record) == (58.0, 58.0)


def test_midnight_starts_the_next_day_unspoken_and_keeps_the_last_voltage():
    record = _carried(50.0)
    note_battery_volts(record, 2.8)
    note_battery_volts(record, 2.7)
    assert battery_spoken(record)
    record[DEV_LAST_ACTIVITY] = _noon(DAY)
    close_battery_day(record, DAY, 90)
    assert record[DEV_BATTERY_DAY_SPOKEN] is False
    assert record[DEV_BATTERY_VOLTS_LAST] == 2.7
    assert record[DEV_BATTERY_DAY_RANGES][-1][0] == DAY.isoformat()


def test_a_record_from_before_the_flag_reads_it_from_its_levels():
    record = _record(level=8.0)
    record.pop(DEV_BATTERY_DAY_SPOKEN, None)
    record[DEV_BATTERY_DAY_LEVELS] = [0.0, 8.0]
    record[DEV_BATTERY_DAY_COUNTS] = [26, 28]
    assert battery_spoken(record)
    record[DEV_BATTERY_DAY_LEVELS] = [5.0]
    record[DEV_BATTERY_DAY_COUNTS] = [4]
    assert not battery_spoken(record)
    # A hand-edited flag that is not a flag is read the same way.
    record[DEV_BATTERY_DAY_SPOKEN] = "yes"
    assert not battery_spoken(record)
    assert check_records({"a": {**_record(), DEV_BATTERY_DAY_SPOKEN: None, DEV_BATTERY_VOLTS_LAST: 2.9}}) == []


async def test_door_2nd_bedroom_through_home_assistant(hass: HomeAssistant):
    """Carried 0% repeated by every check-in and by a restart's re-send,
    then 8% and 2.2 V in one report: today reads 8 to 8."""
    device, ids = await _battery_device(hass, "door", "2100")
    coord = await setup_coordinator(hass)
    coord._grace_until = 0.0
    await registry_settled(hass)
    record = coord.data[DATA_DEVICES][device.id]
    hass.states.async_set(ids["battery"], "0", {"device_class": "battery", "unit_of_measurement": "%"})
    await hass.async_block_till_done()
    coord._battery_sampled_at.pop(device.id, None)
    coord._sample_battery_held(device.id)
    record[DEV_LAST_ACTIVITY] = time.time()
    coord._fold_day_override = dt_util.now().date()
    await coord._on_midnight(None)
    assert not battery_spoken(record)
    for _ in range(5):
        hass.states.async_set(ids["voltage"], "2100", {"device_class": "voltage", "unit_of_measurement": "mV"})
        coord._battery_sampled_at.pop(device.id, None)
        coord._sample_battery_held(device.id)
    assert not battery_spoken(record)
    assert battery_today(record) == {"high": 0.0, "low": 0.0}
    hass.states.async_set(ids["battery"], "8", {"device_class": "battery", "unit_of_measurement": "%"})
    hass.states.async_set(ids["voltage"], "2200", {"device_class": "voltage", "unit_of_measurement": "mV"})
    await hass.async_block_till_done()
    coord._battery_sampled_at.pop(device.id, None)
    coord._sample_battery_held(device.id)
    assert battery_spoken(record)
    assert battery_today(record) == {"high": 8.0, "low": 8.0}
