"""A device's signal comparison starts again when it is re-paired or its
Zigbee network moves channel (rule SIG-21).

# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
# File: test_signal_restart.py, Version: 0.32.12 (2026-12-26)
# Copyright (C) 2026 James Lander
# SPDX-License-Identifier: GPL-3.0-or-later

A device on a new channel, or re-paired to a new parent, hears its
routers differently, so the days before say nothing of its link now.
Its history stays for the chart; its normal, normal low, bad-day line
and Signal Trends row count only the days since. Without this, a house
whose Zigbee network moved to another channel, every device re-paired,
went on comparing each link with its old channel's days.
"""

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_ZIGBEE_CHANNELS,
    DEV_DAILY_DATES,
    DEV_DAILY_MAX,
    DEV_LAST_ACTIVITY,
    DEV_LOGNORMAL_DAYS,
    DEV_LOGNORMAL_REASON,
    DEV_SIGNAL_DAILY_P5,
    DEV_SIGNAL_DAILY_P50,
    DEV_SIGNAL_FROM,
    DEV_SIGNAL_FROM_REASON,
    DEV_SIGNAL_SCALE,
    DEV_SIGNAL_VALUE,
)
from custom_components.device_sentinel.const import STORAGE_KEY
from custom_components.device_sentinel.detect_signal import signal_start

from .helpers import register_device, setup_coordinator


def _day(back: int) -> str:
    return (dt_util.now().date() - timedelta(days=back)).isoformat()


async def _linked(hass, key="s1", days=40, level=150.0, options=None):
    """A device with a steady link-quality history ending yesterday."""
    device, _ = register_device(hass, key, name=f"Plug {key}")
    coord = await setup_coordinator(hass, options)
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_SIGNAL_DAILY_P5] = [level - 20.0 + (i % 3) for i in range(days)]
    record[DEV_SIGNAL_DAILY_P50] = [level + (i % 3) for i in range(days)]
    record[DEV_SIGNAL_SCALE] = "lqi"
    record[DEV_SIGNAL_VALUE] = level
    return coord, device, record


async def test_a_re_pair_starts_the_comparison_again(hass: HomeAssistant):
    """A Zigbee2MQTT re-pair, named by its address, starts the device's
    signal comparison from today, beside its rhythm count."""
    coord, device, record = await _linked(hass)
    coord._stack_keys[device.id] = ("z2m", "0x00aa")
    coord._stack_for_device = lambda device_id: "z2m"
    coord._record_repaired("z2m", "0x00aa")
    assert record[DEV_SIGNAL_FROM] == _day(0)
    assert record[DEV_SIGNAL_FROM_REASON] == "repair"
    assert coord.signal_restart_view(record) == {"since": _day(0), "reason": "repair"}


async def test_a_channel_move_starts_its_devices_again(hass: HomeAssistant):
    """The first channel read is kept and starts nothing; a move starts
    every watched device on that network, and no other."""
    coord, device, record = await _linked(hass, "c1")
    other, _ = register_device(hass, "c2", name="ZHA Plug")
    coord._rebuild_registry_view()
    coord._radio_stack[device.id] = "z2m"
    coord._radio_stack[other.id] = "zha"
    channel = {"value": 11}
    coord.zigbee_networks = lambda: [
        {"key": "z2m", "name": "Zigbee2MQTT", "channel": channel["value"]},
        {"key": "zha", "name": "ZHA", "channel": 25},
    ]
    assert coord.note_zigbee_channels() == 0
    assert coord.data[DATA_ZIGBEE_CHANNELS] == {"z2m": 11, "zha": 25}
    assert record.get(DEV_SIGNAL_FROM) is None
    channel["value"] = 20
    assert coord.note_zigbee_channels() == 1
    assert record[DEV_SIGNAL_FROM] == _day(0)
    assert coord.signal_restart_view(record) == {
        "since": _day(0), "reason": "channel", "before": 11, "after": 20,
    }
    assert coord.data[DATA_DEVICES][other.id].get(DEV_SIGNAL_FROM) is None
    # Read again on the same channel: nothing more.
    assert coord.note_zigbee_channels() == 0


async def test_a_network_read_without_a_channel_starts_nothing(hass: HomeAssistant):
    """A bridge restarting reads no channel for a moment; that is no
    move, and the channel kept stands."""
    coord, device, record = await _linked(hass, "c3")
    coord._radio_stack[device.id] = "z2m"
    coord.data[DATA_ZIGBEE_CHANNELS] = {"z2m": 11}
    coord.zigbee_networks = lambda: []
    assert coord.note_zigbee_channels() == 0
    assert coord.data[DATA_ZIGBEE_CHANNELS] == {"z2m": 11}
    assert record.get(DEV_SIGNAL_FROM) is None


async def test_bad_days_are_judged_only_against_the_days_since(hass: HomeAssistant):
    """Before the start the day keeps its old baseline; after it the
    baseline is the days since, and with under four of them the day is
    not judged at all."""
    coord, _device, record = await _linked(hass, "b1")
    assert coord.signal_badday(record, -1) is not None
    record[DEV_SIGNAL_FROM] = _day(3)
    record[DEV_SIGNAL_FROM_REASON] = "repair"
    series = record[DEV_SIGNAL_DAILY_P5]
    assert signal_start(record, len(series)) == len(series) - 3
    assert coord.signal_badday(record, -1) is None
    # A day before the start is judged as it always was.
    assert coord.signal_badday(record, len(series) - 10) is not None
    record[DEV_SIGNAL_FROM] = _day(10)
    found = coord.signal_badday(record, -1)
    assert found is not None
    assert found["baseline"] == sorted(series[-10:-1])[4]


async def test_a_far_lower_old_history_no_longer_sets_the_normal(hass: HomeAssistant):
    """The author's case: a link far weaker on the old channel. Started
    again, its normal low is the new channel's, not the old one's."""
    # A fortnight's baseline, so the old days would still be counted.
    coord, _device, record = await _linked(hass, "b2", days=40, options={"badday_baseline_days": 14})
    record[DEV_SIGNAL_DAILY_P5] = [95.0] * 34 + [170.0] * 6
    # Without the start its fortnight's middle is the old channel's 95.
    assert coord.signal_badday(record, -1)["baseline"] == 95.0
    record[DEV_SIGNAL_FROM] = _day(6)
    record[DEV_SIGNAL_FROM_REASON] = "channel:11:20"
    found = coord.signal_badday(record, -1)
    assert found["baseline"] == 170.0


async def test_signal_trends_lists_it_as_learning_with_why(hass: HomeAssistant):
    """Until 21 days have passed since the start, the device is under
    Still Learning, its days counted from the start, saying why."""
    coord, device, record = await _linked(hass, "t1")
    page = coord.signal_trends()
    assert [row["device_id"] for row in page["devices"]] == [device.id]
    record[DEV_SIGNAL_FROM] = _day(5)
    record[DEV_SIGNAL_FROM_REASON] = "channel:11:20"
    page = coord.signal_trends()
    assert page["devices"] == []
    row = page["learning"][0]
    assert row["device_id"] == device.id
    assert row["days"] == 5
    assert row["restarted"]["after"] == 20


async def test_the_device_page_carries_the_start(hass: HomeAssistant):
    coord, device, record = await _linked(hass, "p1")
    assert coord.dashboard_device(device.id)["signal"]["restarted"] is None
    record[DEV_SIGNAL_FROM] = _day(2)
    record[DEV_SIGNAL_FROM_REASON] = "repair"
    assert coord.dashboard_device(device.id)["signal"]["restarted"] == {"since": _day(2), "reason": "repair"}


async def test_an_upgrade_starts_a_past_re_pair_from_its_day(hass: HomeAssistant):
    """A device re-paired before the upgrade is started from the day of its
    re-pair, found from its rhythm count as its page finds it; a device
    never re-paired, or already started, is left alone."""
    coord, _device, record = await _linked(hass, "u1")
    record[DEV_DAILY_MAX] = [600.0] * 30
    record[DEV_LOGNORMAL_DAYS] = 3
    record[DEV_LOGNORMAL_REASON] = "repair"
    other_coord_record = dict(record)
    other_coord_record[DEV_LOGNORMAL_REASON] = "firmware"
    coord.data[DATA_DEVICES]["other"] = other_coord_record
    started = coord.data[DATA_DEVICES]["kept"] = dict(record, **{DEV_SIGNAL_FROM: _day(9)})
    assert coord.signal_from_past_repairs() == 1
    assert record[DEV_SIGNAL_FROM] == _day(3)
    assert record[DEV_SIGNAL_FROM_REASON] == "repair"
    assert other_coord_record.get(DEV_SIGNAL_FROM) is None
    assert started[DEV_SIGNAL_FROM] == _day(9)


async def test_a_bad_start_day_is_ignored(hass: HomeAssistant):
    """A start that cannot be read changes nothing rather than failing
    the judgment."""
    coord, _device, record = await _linked(hass, "x1")
    record[DEV_SIGNAL_FROM] = "not a day"
    assert signal_start(record, 40) == 0
    assert coord.signal_badday(record, -1) is not None


async def test_the_channel_kept_survives_a_restart(hass: HomeAssistant, hass_storage):
    """The channel is stored, so a move made while Home Assistant was
    down is still seen at the first read after it starts."""
    coord, device, record = await _linked(hass, "r1")
    coord._radio_stack[device.id] = "z2m"
    coord.zigbee_networks = lambda: [{"key": "z2m", "name": "Zigbee2MQTT", "channel": 11}]
    assert coord.note_zigbee_channels() == 0
    await coord._save_now()
    assert hass_storage[STORAGE_KEY]["data"][DATA_ZIGBEE_CHANNELS] == {"z2m": 11}
    entry = hass.config_entries.async_entries("device_sentinel")[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    after = entry.runtime_data
    assert after.data[DATA_ZIGBEE_CHANNELS] == {"z2m": 11}
    after._radio_stack[device.id] = "z2m"
    after.zigbee_networks = lambda: [{"key": "z2m", "name": "Zigbee2MQTT", "channel": 20}]
    assert after.note_zigbee_channels() == 1
    assert after.data[DATA_DEVICES][device.id][DEV_SIGNAL_FROM] == _day(0)


async def test_a_move_on_one_of_two_bridges_starts_only_its_devices(hass: HomeAssistant):
    """Two Zigbee2MQTT bridges, each its own network: a move on one
    starts every device on it and none on the other."""
    coord, first, first_record = await _linked(hass, "b1")
    second, _ = register_device(hass, "b2", name="Plug b2")
    coord._rebuild_registry_view()
    second_record = coord.data[DATA_DEVICES][second.id]
    coord._radio_stack[first.id] = "z2m"
    coord._radio_stack[second.id] = "z2m"
    owner = {first.id: "z2m", second.id: "z2m:upstairs"}
    coord._stack_for_device = lambda device_id: owner.get(device_id)
    channels = {"z2m": 11, "z2m:upstairs": 15}
    coord.zigbee_networks = lambda: [
        {"key": key, "name": key, "channel": channel} for key, channel in channels.items()
    ]
    assert coord.note_zigbee_channels() == 0
    channels["z2m:upstairs"] = 25
    assert coord.note_zigbee_channels() == 1
    assert second_record[DEV_SIGNAL_FROM] == _day(0)
    assert second_record[DEV_SIGNAL_FROM_REASON] == "channel:15:25"
    assert first_record.get(DEV_SIGNAL_FROM) is None


async def test_a_device_silent_for_a_week_has_no_this_week(hass: HomeAssistant):
    """A watering kit silent since September read "188 this week" at the
    end of December: its last seven recorded days were taken as this week's (rule
    SIG-12). It is named and left out; its old bad days stay counted."""
    from custom_components.device_sentinel.daily_dates import FAMILY_SIGNAL, dates_for

    coord, device, record = await _linked(hass, "w1", days=30)
    today = dt_util.now().date()

    def ending(back: int) -> None:
        record[DEV_DAILY_DATES] = {FAMILY_SIGNAL: {
            "last": (today - timedelta(days=back)).isoformat(), "count": 30, "skipped": []}}
        assert dates_for(record, FAMILY_SIGNAL, 30, today)[-1] == today - timedelta(days=back)

    for back, compared in ((1, True), (7, True), (8, False), (95, False)):
        ending(back)
        page = coord.signal_trends()
        assert [row["device_id"] for row in page["devices"]] == ([device.id] if compared else []), back
        assert [row["name"] for row in page["silent"]] == ([] if compared else ["Plug w1"]), back
        assert sum(page["scales"].values()) == len(page["devices"]), back
    # The kit itself went silent before its days were dated: none are, and
    # when it was last heard decides. One with neither is left in.
    record[DEV_DAILY_DATES] = None
    now = dt_util.utcnow().timestamp()
    for last, compared in ((now - 3600.0, True), (now - 7.9 * 86400.0, True), (now - 8.1 * 86400.0, False), (now - 95 * 86400.0, False),
                           (None, True), ("odd", True), (float("nan"), True)):
        record[DEV_LAST_ACTIVITY] = last
        assert bool(coord.signal_trends()["devices"]) is compared, last
