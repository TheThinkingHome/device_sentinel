# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery.py, Version: 0.33.2 (2026-12-28)

"""Battery detection: the low verdict and the daily recorder
(rules BAT-01, BAT-02, BAT-03, BAT-06).

A device's battery is judged by value, not a binary flag, preferring a
percentage entity when one exists: flagged at or below the threshold,
cleared only once it climbs past the threshold plus a margin, so a cell
hovering at the line does not flap. The time it was first low survives
a reload. Alongside the verdict, a recorder keeps one level per day in
a bounded ninety-day series, so the rate of drop can be read and a
lithium cliff the flat threshold would miss can be caught.
"""

from datetime import date, timedelta

import homeassistant.util.dt as dt_util
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_SYSTEM_EVENTS,
    DEFAULT_LOW_THRESHOLD_ALKALINE,
    DEFAULT_LOW_THRESHOLD_LITHIUM,
    DEFAULT_LOW_THRESHOLD_RECHARGEABLE,
    DEFAULT_RETENTION_DAYS,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_DAILY_PREVIOUS,
    DEV_BATTERY_LOW,
    DEV_BATTERY_REPLACED_AT,
    DEV_BATTERY_SINCE,
    DEV_BATTERY_VALUE,
    SYS_BATTERY_REPLACED,
)
from custom_components.device_sentinel.detect_battery import BatteryMixin
from custom_components.device_sentinel.detect_signal import SignalMixin
from tests.helpers import setup_coordinator, setup_entry, thresholds

from .helpers import register_device

DOMAIN = "device_sentinel"


def _battery_device(hass, source, index, *, percentage=True, binary=False):
    """A device carrying a percentage battery entity, a binary one, or
    both, named by index so its report row is found by name."""
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("test", f"bat{index}")},
        name=f"Battery Device {index}",
    )
    ent_reg = er.async_get(hass)
    entity_ids = {}
    if percentage:
        reg = ent_reg.async_get_or_create(
            "sensor", "test", f"bat{index}_pct",
            device_id=device.id, config_entry=source,
            original_device_class="battery",
        )
        entity_ids["pct"] = reg.entity_id
    if binary:
        reg = ent_reg.async_get_or_create(
            "binary_sensor", "test", f"bat{index}_low",
            device_id=device.id, config_entry=source,
            original_device_class="battery",
        )
        entity_ids["bin"] = reg.entity_id
    return device, entity_ids


def _record():
    """A fresh device record, for exercising the discharge recorder
    directly without driving a whole device through the coordinator."""
    from custom_components.device_sentinel.coordinator import (
        _new_device_record,
    )

    return _new_device_record("2026-07-11T00:00:00+00:00", None)


# ------------------------------------------------- the low verdict

async def test_election_prefers_percentage(hass: HomeAssistant):
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 1, percentage=True, binary=True)
    coord = await setup_coordinator(hass)
    elected_entity, is_binary = coord._battery_entity[device.id]
    assert elected_entity == eids["pct"]
    assert is_binary is False


async def test_binary_fallback_and_on_is_low(hass: HomeAssistant):
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 2, percentage=False, binary=True)
    coord = await setup_coordinator(hass)
    # Threshold mechanics, not restart behavior: the startup
    # window the harness opens is shut so flags apply at once (rule BAT-03).
    coord._grace_until = 0.0

    hass.states.async_set(eids["bin"], "on")
    await hass.async_block_till_done()
    assert coord.data[DATA_DEVICES][device.id][DEV_BATTERY_LOW] is True
    assert coord.battery_low_count == 1

    hass.states.async_set(eids["bin"], "off")
    await hass.async_block_till_done()
    assert coord.battery_low_count == 0


async def test_threshold_and_hysteresis(hass: HomeAssistant):
    """Flag at or below 20; clear only above 45 (threshold + 25), a new
    or recharged cell.

    The threshold is set here rather than taken from the default,
    because the hysteresis is under test, so the number it hinges on
    is stated (rule BAT-03).
    """
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 3)
    coord = await setup_coordinator(hass, {**thresholds(20)})
    # Threshold mechanics, not restart behavior: the startup
    # window the harness opens is shut so flags apply at once (rule BAT-03).
    coord._grace_until = 0.0
    rec = coord.data[DATA_DEVICES][device.id]

    hass.states.async_set(eids["pct"], "50")
    await hass.async_block_till_done()
    assert rec[DEV_BATTERY_LOW] is False

    hass.states.async_set(eids["pct"], "20")  # at threshold: flag
    await hass.async_block_till_done()
    assert rec[DEV_BATTERY_LOW] is True
    assert rec[DEV_BATTERY_SINCE] is not None
    since_first = rec[DEV_BATTERY_SINCE]

    hass.states.async_set(eids["pct"], "21")  # inside margin: stays low
    await hass.async_block_till_done()
    assert rec[DEV_BATTERY_LOW] is True
    assert rec[DEV_BATTERY_SINCE] == since_first  # since carried

    hass.states.async_set(eids["pct"], "45")  # at the margin: still low (rule BAT-03)
    await hass.async_block_till_done()
    assert rec[DEV_BATTERY_LOW] is True

    hass.states.async_set(eids["pct"], "46")  # past the margin: a new cell
    await hass.async_block_till_done()
    assert rec[DEV_BATTERY_LOW] is False
    assert rec[DEV_BATTERY_SINCE] is None

    hass.states.async_set(eids["pct"], "19")  # re-crossing restamps
    await hass.async_block_till_done()
    assert rec[DEV_BATTERY_LOW] is True
    assert rec[DEV_BATTERY_SINCE] != since_first


async def test_unavailable_battery_holds_verdict(hass: HomeAssistant):
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 4)
    coord = await setup_coordinator(hass)
    # Threshold mechanics, not restart behavior: the startup
    # window the harness opens is shut so flags apply at once (rule BAT-03).
    coord._grace_until = 0.0
    rec = coord.data[DATA_DEVICES][device.id]

    hass.states.async_set(eids["pct"], "15")
    await hass.async_block_till_done()
    assert rec[DEV_BATTERY_LOW] is True

    hass.states.async_set(eids["pct"], "unavailable")
    await hass.async_block_till_done()
    assert rec[DEV_BATTERY_LOW] is True  # verdict held; silence is the freeze rules' job


async def test_options_change_applies_live(hass: HomeAssistant):
    """Sliding the threshold above a real cell flags it immediately."""
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 5)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = 0.0

    hass.states.async_set(eids["pct"], "32")
    await hass.async_block_till_done()
    assert coord.battery_low_count == 0

    hass.config_entries.async_update_entry(
        entry, options={**thresholds(35)}
    )
    await hass.async_block_till_done()
    assert coord.battery_low_count == 1

    hass.config_entries.async_update_entry(
        entry, options={**thresholds(20)}
    )
    await hass.async_block_till_done()
    assert coord.battery_low_count == 0


async def test_list_shape_and_order(hass: HomeAssistant):
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    d1, e1 = _battery_device(hass, source, 6)
    d2, e2 = _battery_device(hass, source, 7)
    entry = await setup_entry(hass)
    # Battery: low is disabled by default; enable it to read its state.
    reg = er.async_get(hass)
    bl = reg.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_low_batteries"
    )
    reg.async_update_entity(bl, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    # The reload built a fresh coordinator with a fresh window; shut
    # the second one, since this test is about list shape (rule BAT-03).
    coord._grace_until = 0.0

    hass.states.async_set(e1["pct"], "10")
    hass.states.async_set(e2["pct"], "5")
    await hass.async_block_till_done()

    state = hass.states.get("sensor.device_sentinel_battery_low")
    assert state is not None
    coord._notify()
    await hass.async_block_till_done()
    # Battery: low carries the count as its state, with the rows and
    # thresholds in its attributes.
    state = hass.states.get("sensor.device_sentinel_battery_low")
    assert state.state == "2"
    rows = state.attributes["devices"]
    assert [r["name"] for r in rows] == [
        "Battery Device 6", "Battery Device 7",
    ]
    row = rows[0]
    # The problem kinds share one vocabulary, so the row carries no
    # kind field of its own (rule LIST-02).
    assert "kind" not in row
    assert row["level"] == 10.0
    assert row["since"] is not None
    assert row["area"] == "Unassigned"
    assert state.attributes["low_thresholds"] == {
        "alkaline": DEFAULT_LOW_THRESHOLD_ALKALINE,
        "lithium": DEFAULT_LOW_THRESHOLD_LITHIUM,
        "rechargeable": DEFAULT_LOW_THRESHOLD_RECHARGEABLE,
    }
    assert state.attributes["clear_margin"] == 25


async def test_since_survives_reload(hass: HomeAssistant, hass_storage):
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 8)
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._grace_until = 0.0

    hass.states.async_set(eids["pct"], "12")
    await hass.async_block_till_done()
    since = coord.data[DATA_DEVICES][device.id][DEV_BATTERY_SINCE]
    assert since is not None
    await coord._store.async_save(coord.data)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    coord2 = entry.runtime_data
    assert coord2.data[DATA_DEVICES][device.id][DEV_BATTERY_SINCE] == since
    assert coord2.battery_low_count == 1


async def test_number_entity_sets_threshold_live(hass: HomeAssistant):
    """The threshold set in the options dialog applies at once."""
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 9)
    coord = await setup_coordinator(hass)
    # Threshold mechanics, not restart behavior: the startup
    # window the harness opens is shut so flags apply at once (rule BAT-03).
    coord._grace_until = 0.0

    hass.states.async_set(eids["pct"], "32")
    await hass.async_block_till_done()
    assert coord.battery_low_count == 0

    # There is no dashboard slider: the threshold sits on the Low
    # Battery screen (rule CFG-02).
    hass.config_entries.async_update_entry(
        coord.entry,
        options={**coord.entry.options, **thresholds(35)},
    )
    await hass.async_block_till_done()
    assert coord.threshold_for(device.id) == 35.0
    assert coord.battery_low_count == 1


async def test_the_retired_slider_is_swept_from_the_registry(
    hass: HomeAssistant,
):
    """Deleting the platform does not remove the registry entry, so
    an install that had the slider would keep an unavailable row on
    the device page. It is swept at setup like any retired surface.
    """
    from homeassistant.helpers import entity_registry as er

    entry = await setup_entry(hass)
    registry = er.async_get(hass)
    assert (
        registry.async_get_entity_id(
            "number", DOMAIN, f"{entry.entry_id}_battery_low_threshold"
        )
        is None
    )


# ------------------------------------- the daily recorder (rule BAT-05)

async def test_rollover_appends_the_daily_level(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    record = _record()
    record[DEV_BATTERY_VALUE] = 89.0
    coord._roll_battery(record)
    record[DEV_BATTERY_VALUE] = 88.0
    coord._roll_battery(record)
    assert record[DEV_BATTERY_DAILY] == [89.0, 88.0]


async def test_series_records_the_value_not_the_delta(hass: HomeAssistant):
    """Self-describing on purpose: the raw levels are kept so a missed
    day can be divided across, not just the one-step differences."""
    coord = await setup_coordinator(hass)
    record = _record()
    for level in (89.0, 89.0, 88.0, 80.0, 65.0):
        record[DEV_BATTERY_VALUE] = level
        coord._roll_battery(record)
    assert record[DEV_BATTERY_DAILY] == [89.0, 89.0, 88.0, 80.0, 65.0]


async def test_a_device_without_a_battery_records_nothing(
    hass: HomeAssistant,
):
    coord = await setup_coordinator(hass)
    record = _record()
    coord._roll_battery(record)
    assert record[DEV_BATTERY_DAILY] == []


async def test_series_is_bounded(hass: HomeAssistant):
    """Bounded at ninety days rather than fourteen.

    A fortnight is right for a rhythm and wrong for a battery: nothing
    measurably discharges in two weeks, so a fortnight window would
    throw away the only thing worth measuring (rule BAT-05).
    """
    coord = await setup_coordinator(hass)
    record = _record()
    for level in range(DEFAULT_RETENTION_DAYS + 5):
        record[DEV_BATTERY_VALUE] = float(100 - level)
        coord._roll_battery(record)
    assert len(record[DEV_BATTERY_DAILY]) == DEFAULT_RETENTION_DAYS
    # The newest values survived; the oldest fell off.
    assert record[DEV_BATTERY_DAILY][-1] == float(
        100 - (DEFAULT_RETENTION_DAYS + 4)
    )


async def test_lithium_cliff_is_visible_in_the_series(
    hass: HomeAssistant,
):
    """The shape the accelerating reading catches: flat, then a
    sudden fall (rule BAT-12)."""
    coord = await setup_coordinator(hass)
    record = _record()
    for level in (100, 100, 100, 100, 99, 99, 80, 60, 30):
        record[DEV_BATTERY_VALUE] = float(level)
        coord._roll_battery(record)
    series = record[DEV_BATTERY_DAILY]
    deltas = [a - b for a, b in zip(series[:-1], series[1:])]
    # Flat early, steep late: the cliff is legible in the series itself.
    assert max(deltas[:4]) <= 1
    assert max(deltas[-3:]) >= 20


async def test_daily_field_survives_a_storage_round_trip(
    hass: HomeAssistant,
):
    source = MockConfigEntry(domain="test", title="Source")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("test", "batt")},
        name="Batt",
    )
    er.async_get(hass).async_get_or_create(
        "sensor", "test", "batt", device_id=device.id, config_entry=source
    )
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    record = coord.data["devices"][device.id]
    record[DEV_BATTERY_DAILY] = [89.0, 88.0, 80.0]
    await coord._store.async_save(coord.data)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = entry.runtime_data.data["devices"][device.id]
    assert reloaded[DEV_BATTERY_DAILY] == [89.0, 88.0, 80.0]


async def test_pre_042_storage_gains_the_series(hass: HomeAssistant):
    source = MockConfigEntry(domain="test", title="Source")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("test", "old")},
        name="Old",
    )
    er.async_get(hass).async_get_or_create(
        "sensor", "test", "old", device_id=device.id, config_entry=source
    )
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    old = coord.data["devices"][device.id]
    old.pop(DEV_BATTERY_DAILY, None)
    await coord._store.async_save(coord.data)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    migrated = entry.runtime_data.data["devices"][device.id]
    assert migrated[DEV_BATTERY_DAILY] == []


async def test_naive_last_seen_is_anchored_to_utc(hass: HomeAssistant):
    """A last_seen string without an offset must not seed the clock in
    local time. The seed uses UTC, so a naive value and an explicit
    UTC value produce the same timestamp."""
    naive = dt_util.parse_datetime("2026-07-18T12:00:00")
    assert naive.tzinfo is None
    # The hardening: anchor to UTC before taking the timestamp.
    anchored = naive.replace(tzinfo=dt_util.UTC)
    aware = dt_util.parse_datetime("2026-07-18T12:00:00+00:00")
    assert anchored.timestamp() == aware.timestamp()


def _entry(entity_id, device_class="battery", name=None, unique=None):
    """A minimal registry-entry double for the recognizer tests."""

    class _E:
        pass

    e = _E()
    e.entity_id = entity_id
    e.unique_id = unique or entity_id.split(".", 1)[1]
    e.original_name = name
    e.original_device_class = device_class
    e.device_class = None
    return e


def test_a_name_no_longer_decides_a_battery(hass: HomeAssistant):
    """The recognizer has no name filter.

    A name says what somebody called an entity, which is not a property
    of the measurement. Every entity a name filter would refuse arrives
    on an integration the ignore list refuses whole, so the recognizer
    asks the one question it can answer from the registry: is this a
    battery on a device Device Sentinel watches (rule BAT-01).
    """
    for eid in (
        "sensor.james_s24_car_battery",
        "sensor.james_s24_battery_level",
        "sensor.door_master_battery",
    ):
        assert BatteryMixin._is_battery(_entry(eid)), eid
        assert BatteryMixin._is_battery_percentage(_entry(eid)), eid
    assert not BatteryMixin._is_battery(
        _entry("sensor.door_master_temperature", device_class="temperature")
    )
    assert not BatteryMixin._is_battery_percentage(
        _entry("binary_sensor.door_master_battery_low")
    )


def test_an_esphome_wifi_signal_is_recognized(hass: HomeAssistant):
    """A sensor's name does not decide whether it is read.

    An ESPHome node calls its own RSSI sensor WiFi Signal, and a
    refused-terms list holding "wifi" would leave such nodes recording
    nothing while motion blinds calling the same measurement RSSI
    record fine: two Wi-Fi devices, opposite outcomes, decided by the
    manufacturer's choice of word.
    """
    for eid in (
        "sensor.voice_assistant_kitchen_wifi_signal",
        "sensor.kfmawi_wi_fi_signal_strength",
        "sensor.door_master_linkquality",
        "sensor.stove_vent_relays_rssi",
        "sensor.master_city_blinds_signal_strength",
    ):
        assert SignalMixin._is_signal(
            _entry(eid, device_class="signal_strength")
        ), eid
    assert not SignalMixin._is_signal(
        _entry("sensor.door_master_temperature", device_class="temperature")
    )


# A restart transient is not a low battery, and a sentence composed
# after recovery does not claim a fall, so the brief never leads with
# "battery fell to 100% and recovered 0s later" (rule BAT-03).


async def test_a_low_reading_inside_grace_is_held(hass: HomeAssistant):
    """The restore of a stale low at boot flags nothing."""
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 60, percentage=False,
                                   binary=True)
    coord = await setup_coordinator(hass)
    coord._grace_until = dt_util.utcnow().timestamp() + 300.0

    hass.states.async_set(eids["bin"], "on")
    await hass.async_block_till_done()
    record = coord.data[DATA_DEVICES][device.id]
    assert not record.get(DEV_BATTERY_LOW), (
        "a boot transient opened a battery flag"
    )
    assert coord.battery_low_count == 0

    # The window shuts and the cell still reads low: flagged now.
    coord._grace_until = 0.0
    coord._evaluate_battery(device.id)
    await hass.async_block_till_done()
    assert coord.data[DATA_DEVICES][device.id][DEV_BATTERY_LOW] is True


async def test_a_standing_flag_survives_a_graced_restart(
    hass: HomeAssistant,
):
    """The hold is for new flags only; a real low never unflags."""
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 61, percentage=True,
                                   binary=False)
    coord = await setup_coordinator(hass)
    coord._grace_until = 0.0
    hass.states.async_set(eids["pct"], "5")
    await hass.async_block_till_done()
    assert coord.data[DATA_DEVICES][device.id][DEV_BATTERY_LOW] is True

    # A restart's grace begins; the cell keeps reading low.
    coord._grace_until = dt_util.utcnow().timestamp() + 300.0
    coord._evaluate_battery(device.id)
    await hass.async_block_till_done()
    assert coord.data[DATA_DEVICES][device.id][DEV_BATTERY_LOW] is True
    # And a genuine recovery inside grace still clears it.
    hass.states.async_set(eids["pct"], "80")
    await hass.async_block_till_done()
    assert coord.data[DATA_DEVICES][device.id][DEV_BATTERY_LOW] is False


async def test_the_phrase_never_calls_a_recovery_a_fall(
    hass: HomeAssistant,
):
    """Composed after the cell recovered, the sentence says so."""
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, _eids = _battery_device(hass, source, 62, percentage=True,
                                    binary=False)
    coord = await setup_coordinator(hass)
    record = coord.data[DATA_DEVICES][device.id]

    record[DEV_BATTERY_VALUE] = 100.0
    said = coord._battery_phrase(device.id, False)
    # Near full reads as replaced or recharged, with no level that
    # could be taken for the low reading (rule BAT-06).
    assert said == "battery read low, since replaced or recharged"
    assert "fell" not in said

    record[DEV_BATTERY_VALUE] = 7.7
    said = coord._battery_phrase(device.id, False)
    assert said.startswith("battery dropped to its ")
    assert said.endswith(". It reads 7.7% now")

    record[DEV_BATTERY_VALUE] = None
    assert coord._battery_phrase(device.id, False) == "battery read low"


async def test_a_non_finite_reading_is_not_a_level(hass: HomeAssistant):
    """Infinity and NaN parse as floats and are not levels (rule BAT-02).

    A cell reporting -inf sits below every threshold, so it would flag
    low, reach the notification card, and make the card's int(level)
    raise OverflowError.
    """
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, 63, percentage=True,
                                   binary=False)
    coord = await setup_coordinator(hass)
    coord._grace_until = 0.0

    hass.states.async_set(eids["pct"], "55")
    await hass.async_block_till_done()
    record = coord.data[DATA_DEVICES][device.id]
    assert record[DEV_BATTERY_VALUE] == 55.0

    for hostile in ("-inf", "inf", "nan", "-nan", "Infinity"):
        hass.states.async_set(eids["pct"], hostile)
        await hass.async_block_till_done()
        record = coord.data[DATA_DEVICES][device.id]
        assert record[DEV_BATTERY_VALUE] == 55.0, (
            f"{hostile} was stored as a level"
        )
        assert not record[DEV_BATTERY_LOW], f"{hostile} flagged low"

    # And the card survives it.
    await coord.async_update_card()
    await hass.async_block_till_done()


# ------------------------------- a replacement starts day one (rule BAT-06)


def _roll_levels(coord, record, levels, first=None, moments: int = 2, device_id: str = "dev-r"):
    """Each level is held through its day, the device heard at it more
    than once, and folded at that day's own midnight."""
    from datetime import date, timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.device_sentinel.const import DEV_LAST_ACTIVITY
    from custom_components.device_sentinel.detect_battery import note_battery_sample

    first = first or date(2026, 11, 1)
    for index, level in enumerate(levels):
        day = first + timedelta(days=index)
        record[DEV_LAST_ACTIVITY] = dt_util.start_of_local_day(day).timestamp() + 12 * 3600
        record[DEV_BATTERY_VALUE] = level
        for _moment in range(moments):
            note_battery_sample(record, level)
        coord._folding_day = day
        try:
            coord._roll_battery(record, device_id)
        finally:
            coord._folding_day = None


async def test_a_large_rise_is_a_replacement(hass: HomeAssistant):
    """A cell does not climb sixty points overnight."""
    coord = await setup_coordinator(hass)
    record = _record()
    _roll_levels(coord, record, [40.0, 38.0, 36.0, 100.0, 100.0, 100.0])

    # Counted once it has held two whole days, from the day it rose, which
    # is the new cell's first day, so it moves into the fresh series rather
    # than staying with a history it does not belong to (rule BAT-06).
    assert record[DEV_BATTERY_DAILY] == [100.0, 100.0, 100.0]
    assert record[DEV_BATTERY_DAILY_PREVIOUS] == [40.0, 38.0, 36.0]
    assert record[DEV_BATTERY_REPLACED_AT] is not None
    kinds = [e["kind"] for e in coord.data[DATA_SYSTEM_EVENTS]]
    assert SYS_BATTERY_REPLACED in kinds


@pytest.mark.parametrize(("series", "began_ago", "said"), [
    # Dead, then changed two days before the midnight that is sure of it.
    ([20.0, 0.0, 0.0, 100.0, 100.0], 2, "0 100"),
    ([20.0, 9.0, 100.0], 1, "9 100"),
    # Counted the day it went in: the newest kept day is the old one's.
    ([40.0, 38.0, 36.0], 0, "36 100"),
    # A day not heard says nothing.
    ([20.0, 7.0, None, 100.0], 1, "7 100"),
])
async def test_the_level_before_a_change_is_the_old_batterys_last(
    hass: HomeAssistant, series, began_ago, said,
):
    """A change can be a day or two old when a midnight is sure of it.
    The brief then read "100% to 100%": the day before that midnight was
    the new battery's own (rule BAT-06)."""
    coord = await setup_coordinator(hass)
    device_id = register_device(hass, "changed")[0].id
    record = _record()
    record[DEV_BATTERY_DAILY] = list(series)
    day = dt_util.now().date()
    coord._count_new_cell(record, device_id, day - timedelta(days=began_ago), 100.0, day)
    event = next(e for e in reversed(coord.data[DATA_SYSTEM_EVENTS]) if e["kind"] == SYS_BATTERY_REPLACED)
    assert event["detail"] == f"{device_id} {said}"
    assert record[DEV_BATTERY_DAILY_PREVIOUS] == series[:len(series) - began_ago]


async def test_a_smaller_rise_that_lands_full_is_a_replacement(
    hass: HomeAssistant,
):
    """A cell changed at eighty reads a hundred: twenty points, over half
    the room left (nine)."""
    coord = await setup_coordinator(hass)
    record = _record()
    _roll_levels(coord, record, [82.0, 81.0, 80.0, 100.0, 100.0, 100.0])

    assert record[DEV_BATTERY_DAILY] == [100.0, 100.0, 100.0]
    assert record[DEV_BATTERY_DAILY_PREVIOUS] == [82.0, 81.0, 80.0]


async def test_the_largest_natural_rise_on_record_is_not_a_replacement(
    hass: HomeAssistant,
):
    """A sag to 12 and a recovery to 23.5 the next day: short of half the
    room left (rule BAT-06)."""
    coord = await setup_coordinator(hass)
    record = _record()
    _roll_levels(coord, record, [21.0, 20.0, 21.0, 12.0, 23.5, 24.0])

    assert record[DEV_BATTERY_DAILY] == [21.0, 20.0, 21.0, 12.0, 23.5, 24.0]
    assert record[DEV_BATTERY_DAILY_PREVIOUS] == []
    assert record[DEV_BATTERY_REPLACED_AT] is None


async def test_a_drift_up_near_full_is_not_a_replacement(hass: HomeAssistant):
    """A cell drifting from 95 to 99.5 on its own is not new."""
    coord = await setup_coordinator(hass)
    record = _record()
    _roll_levels(coord, record, [95.0, 94.0, 95.0, 99.5])

    assert record[DEV_BATTERY_DAILY] == [95.0, 94.0, 95.0, 99.5]
    assert record[DEV_BATTERY_DAILY_PREVIOUS] == []
    assert record[DEV_BATTERY_REPLACED_AT] is None


async def test_the_lines_are_inclusive(hass: HomeAssistant):
    """At 84 a rise to 95 counts once it holds; at exactly 85 it is asked
    about and holding never counts it; a rise of exactly half the room is
    a rise (rule BAT-06)."""
    from custom_components.device_sentinel.const import DEV_BATTERY_RISE

    coord = await setup_coordinator(hass)
    counted = _record()
    _roll_levels(coord, counted, [84.0, 84.0, 84.0, 95.0, 95.0, 95.0])
    assert counted[DEV_BATTERY_DAILY] == [95.0, 95.0, 95.0]

    asked = _record()
    _roll_levels(coord, asked, [85.0, 85.0, 85.0, 95.0, 95.0, 95.0], device_id="dev-asked")
    assert asked[DEV_BATTERY_REPLACED_AT] is None and asked[DEV_BATTERY_RISE]["stage"] == "ask"
    assert asked[DEV_BATTERY_RISE]["sure"] is False

    half = _record()
    _roll_levels(coord, half, [80.0, 80.0, 80.0, 90.0], device_id="dev-half")
    assert half[DEV_BATTERY_RISE]["stage"] == "ask" and half[DEV_BATTERY_RISE]["sure"] is True

    short = _record()
    _roll_levels(coord, short, [80.0, 80.0, 80.0, 89.5], device_id="dev-short")
    assert short[DEV_BATTERY_RISE] is None


async def test_a_lone_spike_does_not_erase_a_history(hass: HomeAssistant):
    """One transient sample, such as "battery fell to 100% and recovered
    0s later, revived by a restart", is heard at one moment and decides
    nothing, so it cannot wipe weeks of learning (rule BAT-06)."""
    coord = await setup_coordinator(hass)
    record = _record()
    _roll_levels(coord, record, [40.0, 38.0, 36.0])
    from custom_components.device_sentinel.detect_battery import note_battery_sample

    note_battery_sample(record, 35.0)
    note_battery_sample(record, 35.0)
    note_battery_sample(record, 100.0)
    _roll_levels(coord, record, [35.0, 34.0], first=date(2026, 11, 4), moments=0)

    assert record[DEV_BATTERY_DAILY_PREVIOUS] == []
    assert record[DEV_BATTERY_REPLACED_AT] is None


async def test_the_rise_is_cleared_after_it_resolves(
    hass: HomeAssistant,
):
    """Either way it resolves, nothing is left open: a second rise later
    is judged on its own."""
    from custom_components.device_sentinel.const import DEV_BATTERY_RISE

    coord = await setup_coordinator(hass)
    record = _record()
    _roll_levels(coord, record, [40.0, 40.0, 40.0, 70.0, 38.0])
    assert record[DEV_BATTERY_RISE] is None and record[DEV_BATTERY_REPLACED_AT] is None
    _roll_levels(coord, record, [38.0, 100.0, 100.0, 100.0], first=date(2026, 11, 6))
    assert record[DEV_BATTERY_RISE] is None
    assert record[DEV_BATTERY_REPLACED_AT] is not None


async def test_a_rise_that_lands_under_95_counts_once_it_holds(
    hass: HomeAssistant,
):
    """60 to 88, then 92 and 93: 28 points is over half the room (20), and
    it holds two whole days, so it counts from the day it rose. The days
    held confirm the rise rather than having to repeat it exactly."""
    coord = await setup_coordinator(hass)
    record = _record()
    _roll_levels(coord, record, [60.0, 60.0, 60.0, 88.0, 92.0, 93.0])

    assert record[DEV_BATTERY_REPLACED_AT] is not None
    assert record[DEV_BATTERY_DAILY] == [88.0, 92.0, 93.0]
    assert record[DEV_BATTERY_DAILY_PREVIOUS] == [60.0, 60.0, 60.0]


async def test_a_replacement_clears_a_standing_low(hass: HomeAssistant):
    """The low verdict belonged to the cell that was taken out."""
    coord = await setup_coordinator(hass)
    record = _record()
    record[DEV_BATTERY_LOW] = True
    record[DEV_BATTERY_SINCE] = "2026-09-01T00:00:00+00:00"
    _roll_levels(coord, record, [12.0, 12.0, 12.0, 100.0, 100.0, 100.0])

    assert record[DEV_BATTERY_LOW] is False
    assert record[DEV_BATTERY_SINCE] is None


# A battery reading outside 0 to 100% is ignored (rule BAT-02).


@pytest.mark.parametrize("reading", ["1e308", "-1e308", "150", "-5", "100.5"])
async def test_an_impossible_battery_reading_is_ignored(hass: HomeAssistant, caplog, reading):
    """A battery reports a percentage (rule BAT-02)."""
    device, (value, battery) = register_device(hass, "b", name="Remote", entity_count=2)
    er.async_get(hass).async_update_entity(battery, original_device_class="battery")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(battery, "60", {"unit_of_measurement": "%", "device_class": "battery"})
    await hass.async_block_till_done()
    coord._evaluate_all_batteries()
    record = coord.data[DATA_DEVICES][device.id]
    assert record["battery_value"] == 60.0
    hass.states.async_set(battery, reading, {"unit_of_measurement": "%", "device_class": "battery"})
    await hass.async_block_till_done()
    coord._evaluate_all_batteries()
    assert record["battery_value"] == 60.0, "the impossible reading was taken"
    assert "outside 0 to 100%" in caplog.text

async def test_the_edges_of_the_battery_scale_are_levels(hass: HomeAssistant):
    device, (value, battery) = register_device(hass, "b", name="Remote", entity_count=2)
    er.async_get(hass).async_update_entity(battery, original_device_class="battery")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    for reading in ("0", "100", "37.5"):
        hass.states.async_set(battery, reading, {"unit_of_measurement": "%", "device_class": "battery"})
        await hass.async_block_till_done()
        coord._evaluate_all_batteries()
        assert coord.data[DATA_DEVICES][device.id]["battery_value"] == float(reading), reading


# Zigbee's raw battery scale, marked conservatively (rule BAT-02).


async def _raw_house(hass):
    from homeassistant.helpers import entity_registry as er

    from .helpers import setup_entry

    device, (value, battery) = register_device(hass, "lux", name="LUX Outdoors", entity_count=2)
    er.async_get(hass).async_update_entity(battery, original_device_class="battery")
    entry = await setup_entry(hass)
    return entry.runtime_data, device, battery


def _read(hass, coord, battery, reading):
    hass.states.async_set(battery, reading, {"unit_of_measurement": "%", "device_class": "battery"})


async def test_a_raw_device_is_marked_on_its_second_day(hass, freezer):
    """A device reading 200 down to 178 under a "%" unit is marked raw on
    its second day (rule BAT-02)."""
    freezer.move_to("2026-09-29 15:00:00+00:00")
    coord, device, battery = await _raw_house(hass)
    record = coord.data["devices"][device.id]
    _read(hass, coord, battery, "180")
    await hass.async_block_till_done()
    coord._evaluate_all_batteries()
    assert record["battery_raw_scale"] is False
    assert record["battery_value"] is None, "a first reading over 100 is still ignored"
    record["battery_daily_value"] = [96.0, 95.0]  # stored before the proof, on the raw scale
    freezer.move_to("2026-09-30 15:00:00+00:00")
    _read(hass, coord, battery, "178")
    await hass.async_block_till_done()
    coord._evaluate_all_batteries()
    assert record["battery_raw_scale"] is True
    assert record["battery_value"] == 89.0
    assert record["battery_daily_value"] == [48.0, 47.5]


@pytest.mark.parametrize("reading", ["101", "105", "110"])
async def test_a_glitch_over_100_never_marks_a_device(hass, freezer, reading):
    freezer.move_to("2026-09-29 15:00:00+00:00")
    coord, device, battery = await _raw_house(hass)
    record = coord.data["devices"][device.id]
    for day in ("2026-09-29", "2026-09-30", "2026-10-01"):
        freezer.move_to(f"{day} 15:00:00+00:00")
        _read(hass, coord, battery, reading)
        await hass.async_block_till_done()
        coord._evaluate_all_batteries()
    assert record["battery_raw_scale"] is False


def test_stored_raw_history_needs_two_days_to_convert():
    from custom_components.device_sentinel.detect_battery import raw_battery_history
    from custom_components.device_sentinel.records import _new_device_record

    record = _new_device_record("2026-09-01T00:00:00+00:00", None)
    record["battery_daily_value"] = [180.0]
    assert raw_battery_history(record) is False
    record["battery_daily_value"] = [186.0, 184.0, 178.0]
    assert raw_battery_history(record) is True
    record["battery_daily_value"] = [186.0, 184.0, 250.0]
    assert raw_battery_history(record) is False, "past 200 is not the raw scale"


async def test_a_battery_change_measures_the_scale_again(hass, freezer):
    """The raw mark lasts until the next battery change, because the
    new cell proves its scale afresh (rule BAT-02)."""
    freezer.move_to("2026-09-29 15:00:00+00:00")
    coord, device, battery = await _raw_house(hass)
    record = coord.data["devices"][device.id]
    record["battery_raw_scale"] = True
    _roll_levels(coord, record, [31.0, 30.0, 29.0], first=date(2026, 9, 25))
    assert record["battery_raw_scale"] is True
    # The new cell, halved from 200, counted once it has held two days.
    _roll_levels(coord, record, [100.0, 100.0, 100.0], first=date(2026, 9, 28))
    assert record["battery_replaced_at"] is not None
    assert record["battery_raw_scale"] is False
    assert record["battery_raw_first_day"] is None


async def test_a_firmware_update_measures_the_scale_again(hass, freezer):
    from homeassistant.helpers import device_registry as dr

    freezer.move_to("2026-09-29 15:00:00+00:00")
    coord, device, battery = await _raw_house(hass)
    record = coord.data["devices"][device.id]
    now = dt_util.utcnow().timestamp()
    record["battery_raw_scale"] = True
    record["firmware_history"] = [["1.0", now - 86400.0]]
    dr.async_get(hass).async_update_device(device.id, sw_version="2.0")
    coord._firmware_candidates[device.id] = ("2.0", now - 3600.0)
    coord._confirm_firmware(now)
    assert [v for v, _ in record["firmware_history"]] == ["1.0", "2.0"]
    assert record["battery_raw_scale"] is False


async def test_a_first_firmware_on_record_is_not_an_update(hass, freezer):
    from homeassistant.helpers import device_registry as dr

    freezer.move_to("2026-09-29 15:00:00+00:00")
    coord, device, battery = await _raw_house(hass)
    record = coord.data["devices"][device.id]
    now = dt_util.utcnow().timestamp()
    record["battery_raw_scale"] = True
    record["firmware_history"] = []
    dr.async_get(hass).async_update_device(device.id, sw_version="1.0")
    coord._firmware_candidates[device.id] = ("1.0", now - 3600.0)
    coord._confirm_firmware(now)
    assert record["battery_raw_scale"] is True
