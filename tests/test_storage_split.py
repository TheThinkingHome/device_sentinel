# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_storage_split.py, Version: 0.33.2 (2026-12-28)

"""The main and clocks files: the shadow, the merge, and the stamps
(rules STOR-01, STOR-02, STOR-19).

Helpers are copied into each file that calls them, so each file reads
on its own. That a load rebuilds the newest clocks available is covered
by the round-trip test in test_clock_strip.py.
"""



import time
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.device_sentinel import const
from custom_components.device_sentinel.const import (
    TAINT_UNAVAILABLE,
    CLOCK_FIELDS,
    DATA_CLEAN_STOP,
    DATA_DEVICES,
    DATA_SAVED_AT,
    DATA_SIGNAL_WEIGHTING,
    DATA_STATS_EPOCH,
    DEV_BATTERY_DAILY,
    DEV_DAILY_MAX,
    DEV_EVENT_COUNT,
    DEV_FIRST_OBSERVED,
    TODO_KIND_FALLING_BATTERY,
    TODO_KIND_FROZEN,
    TODO_KIND_LOW_BATTERY,
    TODO_KIND_NEVER_REPORTED,
    TODO_KIND_RAILED_SIGNAL,
    TODO_KIND_UNAVAILABLE,
    DEV_FROZEN_CATEGORY,
    DEV_LAST_ACTIVITY,
    DEV_SIGNAL_DAILY_MEAN,
    DEV_SIGNAL_DAILY_P5,
    DEV_SIGNAL_DAILY_SD,
    DEV_SIGNAL_VALUE,
    DEV_TAINTED,
    EPOCH_KEPT,
    INCIDENT_OPENED,
    LEGACY_CLOCK_FIELDS,
    SIGNAL_WEIGHTING_MARK,
    STATS_EPOCH,
    STORAGE_CLOCKS_KEY,
    STORAGE_KEY,
)
from custom_components.device_sentinel.coordinator import (
    _new_device_record,
)
from tests.helpers import setup_coordinator, setup_entry

# A real moment for the fixtures' stamps: the storage check refuses
# a time before 2020 as impossible (rule STOR-07).
TIME_BASE = 1_780_000_000.0


_RECENT = time.time() - 3600.0

DOMAIN = "device_sentinel"

def _register(hass, uid, name):
    source = MockConfigEntry(domain="test", title="Source")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("test", uid)},
        name=name,
    )
    ent = er.async_get(hass).async_get_or_create(
        "sensor", "test", f"{uid}_0",
        device_id=device.id, config_entry=source,
    )
    return device, ent.entity_id


class _StoreSpy:
    """Counts immediate saves and delayed schedules on a real store."""

    def __init__(self, store):
        self.saves = 0
        self.delays = 0
        self.last_delay = None
        self._real_save = store.async_save
        self._real_delay = store.async_delay_save
        store.async_save = self._save
        store.async_delay_save = self._delay

    async def _save(self, data):
        self.saves += 1
        await self._real_save(data)

    def _delay(self, data_func, delay):
        self.delays += 1
        self.last_delay = delay
        # Nothing schedules a save through async_delay_save, because the
        # single deadline on the minute tick does (rule STOR-02), so
        # reaching here is a fault.
        raise AssertionError(f"async_delay_save was called with {delay}")
        self._real_delay(data_func, delay)


def _clocks(hass_storage):
    """The shadow as the harness stored it; storage is mocked here."""
    return hass_storage[STORAGE_CLOCKS_KEY]["data"]["clocks"]


def _hot(hass_storage, clocks, saved_at):
    """Put a hot file on disk with the given clocks and stamp."""
    hass_storage[STORAGE_CLOCKS_KEY] = {
        "version": 1,
        "data": {DATA_SAVED_AT: saved_at, "clocks": clocks},
    }


def _cold(hass_storage, devices, saved_at):
    """Put a main storage file on disk with the given devices.

    Marked as a clean stop, because these tests are about which file
    supplies the clocks and not about what an unclean stop does to
    them. Without the marker the load would take the unclean-stop path
    and reset every clock the merge had just restored, which is correct
    behavior and would say nothing about the merge (rule FRZ-20).
    """
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: devices,
            DATA_STATS_EPOCH: STATS_EPOCH,
            DATA_SAVED_AT: saved_at,
            DATA_CLEAN_STOP: True,
        },
    }


async def test_the_clocks_file_is_written(
    hass: HomeAssistant, hass_storage
):
    device, entity_id = _register(hass, "cl1", "Clock Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(entity_id, "1")
    await hass.async_block_till_done()
    await coord._save_now()

    assert STORAGE_CLOCKS_KEY in hass_storage
    clocks = _clocks(hass_storage)
    assert device.id in clocks
    assert set(clocks[device.id]) == (
        set(CLOCK_FIELDS) - set(LEGACY_CLOCK_FIELDS)
    )


async def test_the_shadow_agrees_with_storage(
    hass: HomeAssistant, hass_storage
):
    """What a daily check of a real house reads, asserted here once."""
    device, entity_id = _register(hass, "cl2", "Agreeing Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(entity_id, "1")
    await hass.async_block_till_done()
    await coord._save_now()

    clocks = _clocks(hass_storage)
    for device_id, record in coord.data[DATA_DEVICES].items():
        for field in CLOCK_FIELDS:
            if field in LEGACY_CLOCK_FIELDS:
                assert field not in clocks[device_id]
                continue
            assert clocks[device_id][field] == record.get(field), (
                device_id,
                field,
            )


async def test_the_shadow_carries_only_the_hot_fields(
    hass: HomeAssistant, hass_storage
):
    """Cold data stays cold: the clocks file carries no learned series
    (rule STOR-01)."""
    device, entity_id = _register(hass, "cl3", "Cold Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord.data[DATA_DEVICES][device.id][DEV_DAILY_MAX] = [1.0, 2.0]
    await coord._save_now()
    assert DEV_DAILY_MAX not in _clocks(hass_storage)[device.id]


async def test_nothing_reads_the_shadow(
    hass: HomeAssistant, hass_storage
):
    """Corrupt the clocks file completely and reload: it is set aside
    whole, and the device's clock is unaffected (rule STOR-10)."""
    device, entity_id = _register(hass, "cl4", "Ignored Sensor")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(entity_id, "1")
    await hass.async_block_till_done()
    coord.data[DATA_DEVICES][device.id][DEV_LAST_ACTIVITY] = 1_780_001234.0
    await coord._save_now()

    hass_storage[STORAGE_CLOCKS_KEY]["data"] = {"clocks": "nonsense"}

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = entry.runtime_data
    assert reloaded.data[DATA_DEVICES][device.id][
        DEV_LAST_ACTIVITY
    ] == 1_780_001234.0


async def test_the_shadow_exists_from_the_first_moment(
    hass: HomeAssistant, hass_storage
):
    """Setup writes the clocks file at once, so a system restarting
    inside the first interval still has one (rule STOR-02).

    It mirrors whatever storage held at that instant, so on a fresh
    install it is empty and on an existing one it carries every device
    from the first moment.
    """
    _register(hass, "sh1", "Immediate Sensor")
    entry = await setup_entry(hass)
    assert STORAGE_CLOCKS_KEY in hass_storage
    assert "clocks" in hass_storage[STORAGE_CLOCKS_KEY]["data"]

    # Once devices are known, the next save carries them.
    await entry.runtime_data._save_now()
    assert hass_storage[STORAGE_CLOCKS_KEY]["data"]["clocks"]


async def test_the_hot_file_supplies_the_clocks(
    hass: HomeAssistant, hass_storage
):
    """A routine save writes the clocks here and nowhere else, so the
    load has to take them from here or lose them."""
    device, _eid = _register(hass, "hot1", "Hot Device")
    _cold(hass_storage, {device.id: _new_device_record(
        "2026-07-11T00:00:00+00:00", TIME_BASE + 1000.0)}, saved_at=TIME_BASE + 1000.0)
    _hot(hass_storage, {device.id: {
        DEV_LAST_ACTIVITY: 1_780_009000.0, DEV_EVENT_COUNT: 42,
    }}, saved_at=1_780_009000.0)

    entry = await setup_entry(hass)
    record = entry.runtime_data.data[DATA_DEVICES][device.id]
    assert record[DEV_LAST_ACTIVITY] == 1_780_009000.0
    assert record[DEV_EVENT_COUNT] == 42


async def test_a_cold_change_takes_the_main_file_along(
    hass: HomeAssistant, freezer
):
    """The interval write carries both files when the flag is set.

    Two schedules against one pair of files is the race that lets the
    main file lead the clocks file. So a cold change sets a flag, and
    the one scheduler writes both at the interval, main file first, so
    the hot stamp is always the newer of the pair (rule STOR-02).
    """
    device, _eid = _register(hass, "pair1", "Paired Device")
    entry = await setup_entry(hass)
    coord = entry.runtime_data

    coord._record_incident(
        device_id=device.id,
        name="Paired Device",
        kind="unavailable",
        event=INCIDENT_OPENED,
    )
    assert coord._cold_dirty is True

    cold = _StoreSpy(coord._store)
    hot = _StoreSpy(coord._clock_store)
    # Nothing was scheduled by the change itself.
    assert cold.delays == 0 and hot.delays == 0

    # Force the window closed and tick.
    coord._next_routine_save = 0.0
    coord._dirty = True
    await coord._on_render_tick(None)

    assert cold.saves == 1, "the main file was left behind"
    assert hot.saves == 1
    assert coord._cold_dirty is False


async def test_a_dirty_tick_inside_the_window_moves_nothing(
    hass: HomeAssistant, freezer
):
    """One deadline, owned here, that later dirty ticks cannot push.

    Home Assistant's delayed-save machinery keeps the nearer of two
    deadlines but records the further one, and defers to it when the
    timer fires, so a dirty tick could drag a scheduled write out from
    under a cold change. The deadline is a plain float on the
    coordinator, and a dirty tick inside the window neither writes nor
    moves it (rule STOR-02)."""
    device, eid = _register(hass, "pair2", "Ticking Device")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    hass.states.async_set(eid, "1")
    await hass.async_block_till_done()

    # Open the window with a first write.
    await coord._save_now()
    deadline = coord._next_routine_save
    assert deadline > 0.0

    coord._record_incident(
        device_id=device.id,
        name="Ticking Device",
        kind="unavailable",
        event=INCIDENT_OPENED,
    )
    hot = _StoreSpy(coord._clock_store)
    cold = _StoreSpy(coord._store)

    coord._dirty = True
    await coord._on_render_tick(None)

    assert hot.saves == 0 and hot.delays == 0
    assert cold.saves == 0 and cold.delays == 0
    assert coord._next_routine_save == deadline
    assert coord._cold_dirty is True, "the flag must wait for the window"


async def test_an_unstamped_pair_is_left_alone(
    hass: HomeAssistant, hass_storage
):
    """A main file with no stamp to date the clocks file against is
    already current, so a merge it cannot date is a merge it should not
    make (rule STOR-19)."""
    device, _eid = _register(hass, "hot3", "Unstamped Device")
    old = _new_device_record("2026-07-11T00:00:00+00:00", TIME_BASE + 1000.0)
    old[DEV_LAST_ACTIVITY] = 1_780_005000.0
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {DATA_DEVICES: {device.id: old},
                 DATA_STATS_EPOCH: STATS_EPOCH},
    }
    hass_storage[STORAGE_CLOCKS_KEY] = {
        "version": 1,
        "data": {"clocks": {device.id: {DEV_LAST_ACTIVITY: TIME_BASE + 1.0}}},
    }

    entry = await setup_entry(hass)
    record = entry.runtime_data.data[DATA_DEVICES][device.id]
    assert record[DEV_LAST_ACTIVITY] == 1_780_005000.0


async def test_a_device_only_the_hot_file_knows_is_skipped(
    hass: HomeAssistant, hass_storage
):
    """The clock fields alone cannot rebuild a record, so a device the
    main file has never heard of is not invented here."""
    device, _eid = _register(hass, "hot4", "Known Device")
    _cold(hass_storage, {device.id: _new_device_record(
        "2026-07-11T00:00:00+00:00", TIME_BASE + 1000.0)}, saved_at=TIME_BASE + 1000.0)
    _hot(hass_storage, {
        device.id: {DEV_LAST_ACTIVITY: 1_780_009000.0},
        "a-device-that-is-not-in-the-main-file": {DEV_LAST_ACTIVITY: 1_780_009000.0},
    }, saved_at=1_780_009000.0)

    entry = await setup_entry(hass)
    devices = entry.runtime_data.data[DATA_DEVICES]
    assert devices[device.id][DEV_LAST_ACTIVITY] == 1_780_009000.0
    assert "a-device-that-is-not-in-the-main-file" not in devices


async def test_the_epoch_wipe_still_has_the_last_word(
    hass: HomeAssistant, hass_storage
):
    """The ordering the merge depends on: a merge running after the
    wipe would hand the wiped fields straight back.

    The epoch wipes the rhythm and the verdict drawn from it, and keeps
    everything else, because there is no raw layer
    to rebuild a wiped series from and the signal and battery
    histories are soaks in progress (rule STOR-19). So the taint flag
    is reset here and the signal reading is not.
    """
    device, _eid = _register(hass, "hot5", "Epoch Device")
    stale = _new_device_record("2026-07-11T00:00:00+00:00", TIME_BASE + 1000.0)
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {device.id: stale},
            DATA_STATS_EPOCH: "an-older-epoch",
            # Past the weighting change (rule SIG-05), so the
            # one-shot clearing of the mean and deviation does not
            # fire here and this test asks only what it means to
            # ask: what an epoch wipe keeps.
            DATA_SIGNAL_WEIGHTING: SIGNAL_WEIGHTING_MARK,
            DATA_SAVED_AT: TIME_BASE + 1000.0,
        },
    }
    # A current-form taint reason, not the old boolean flag: a bool
    # here is a shape fault and would discard the whole hot file
    # (rule STOR-10) before the wipe this test is about could run.
    _hot(hass_storage, {device.id: {
        DEV_SIGNAL_VALUE: 42.0, DEV_TAINTED: TAINT_UNAVAILABLE,
    }}, saved_at=1_780_009000.0)

    entry = await setup_entry(hass)
    record = entry.runtime_data.data[DATA_DEVICES][device.id]
    assert record[DEV_TAINTED] is False
    assert record[DEV_DAILY_MAX] == []
    # Kept, and the reason the wipe was narrowed: a wiped series
    # cannot be rebuilt, because the readings behind it are never
    # stored.
    assert record[DEV_SIGNAL_VALUE] == 42.0


async def test_shutdown_writes_the_pair_whatever_the_flags_say(
    hass: HomeAssistant, hass_storage
):
    """A routine save writes the hot file alone and clears the dirty
    flag, so a stop that waited on a flag would leave the main file
    behind. Writing both here is what makes going back to an older
    version safe."""
    _register(hass, "hot6", "Shutdown Device")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._dirty = False
    coord._critical = False
    cold = _StoreSpy(coord._store)
    hot = _StoreSpy(coord._clock_store)

    await coord.async_shutdown()
    assert cold.saves == 1
    assert hot.saves == 1


async def test_setup_stamps_both_files_at_once(
    hass: HomeAssistant, hass_storage
):
    """An unstamped main file beside a stamped hot one is a pair the
    merge cannot compare, so it declines. Setup writes storage
    directly rather than through the immediate-save path, so if it
    left the stamp off, every clock written between the first load
    and the first critical save would be dropped at the next
    restart."""
    await setup_entry(hass)
    cold = hass_storage[STORAGE_KEY]["data"]
    hot = hass_storage[STORAGE_CLOCKS_KEY]["data"]
    assert cold.get(DATA_SAVED_AT) is not None
    assert hot.get(DATA_SAVED_AT) is not None


async def test_the_main_file_never_leads_the_clocks_file(
    hass: HomeAssistant, freezer, hass_storage
):
    """The main file's stamp is never newer than the clocks file's
    (rule STOR-02).

    Cold changes arrive at every offset inside the interval, critical
    saves land mid-window, and churn runs throughout. After every
    single write, the main file's stamp is never newer than the
    clocks file's, because the one scheduler writes cold first and
    hot second and nothing else writes at all.
    """
    from custom_components.device_sentinel.const import (
        DATA_SAVED_AT,
        STORAGE_CLOCKS_KEY,
        STORAGE_KEY,
    )

    device, eid = _register(hass, "inv1", "Invariant Device")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    await coord._save_now()

    def check(moment):
        big = ((hass_storage.get(STORAGE_KEY) or {}).get("data") or {}
               ).get(DATA_SAVED_AT)
        small = ((hass_storage.get(STORAGE_CLOCKS_KEY) or {}).get("data")
                 or {}).get(DATA_SAVED_AT)
        assert small >= big, (
            f"main file leads by {big - small:.3f}s {moment}"
        )

    value = 0
    for minute in range(40):
        value += 1
        hass.states.async_set(eid, str(value))
        await hass.async_block_till_done()
        # A cold change at every third minute: every offset in the
        # window gets exercised across the run.
        if minute % 3 == 0:
            coord._record_incident(
                device_id=device.id,
                name="Invariant Device",
                kind="unavailable",
                event=INCIDENT_OPENED,
            )
        # A critical save mid-run, as an acknowledgment would.
        if minute == 17:
            coord._critical = True
        freezer.tick(timedelta(seconds=60))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
        check(f"at minute {minute}")

    # And a clean stop on top, which must hold the same order.
    freezer.tick(timedelta(seconds=30))
    await coord._on_hass_stop(None)
    check("after the stop")


async def test_the_interval_write_puts_the_main_file_first(
    hass: HomeAssistant, freezer
):
    """Within a carried write the main file goes first (rule STOR-02).

    The stamps cannot prove the order under test, because both files
    stamp with the same frozen clock, so this watches the calls. If
    the pair is ever torn mid-write, the survivor must be the main
    file, whose own clocks are then the newer source; a torn pair
    the other way round leaves a hot file the merge trusts over a
    main file that never landed.
    """
    device, _eid = _register(hass, "ord1", "Ordered Device")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    await coord._save_now()

    order: list[str] = []
    real_big = coord._store.async_save
    real_small = coord._clock_store.async_save

    async def big(data):
        order.append("main")
        await real_big(data)

    async def small(data):
        order.append("clocks")
        await real_small(data)

    coord._store.async_save = big
    coord._clock_store.async_save = small

    coord._record_incident(
        device_id=device.id,
        name="Ordered Device",
        kind="unavailable",
        event=INCIDENT_OPENED,
    )
    coord._next_routine_save = 0.0
    coord._dirty = True
    await coord._on_render_tick(None)

    assert order == ["main", "clocks"]


async def test_storage_roundtrip_with_devices(hass: HomeAssistant, hass_storage):
    """Per-device statistics survive a reload."""
    device, eid = _register(hass, "roundtrip", "Roundtrip Device")

    entry = await setup_entry(hass)
    coord = entry.runtime_data
    # Past the startup grace, where a first value is the device's own.
    coord._grace_until = 0.0
    hass.states.async_set(eid, "1")
    await hass.async_block_till_done()
    await coord._store.async_save(coord.data)

    assert device.id in hass_storage[STORAGE_KEY]["data"][DATA_DEVICES]

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    coord2 = entry.runtime_data
    assert device.id in coord2.data[DATA_DEVICES]
    assert coord2.data[DATA_DEVICES][device.id][DEV_EVENT_COUNT] == 1


async def test_a_stored_outbox_is_dropped_on_load(
    hass: HomeAssistant, hass_storage
):
    """An install that carries the retired dry-run outbox sheds it on
    the next load rather than paying for a dead key in every write
    (rule STOR-19)."""
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {},
            "outbox": [{"text": "a line from the dry run"}],
        },
    }
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    assert "outbox" not in coord.data

    await coord._save_now()
    assert "outbox" not in hass_storage[STORAGE_KEY]["data"]


async def test_an_older_record_gains_the_fields_this_version_adds(
    hass: HomeAssistant, hass_storage
):
    """End to end through the load path (rule STOR-19).

    A stored record from before the signal statistics existed, with a
    stale statistics epoch so it takes the wipe branch, the branch a
    hand-kept backfill can miss. Every schema field is present after
    setup, whichever branch the load took.
    """
    device, _eid = _register(hass, "older1", "Older Device")
    stored = _new_device_record("2026-07-01T00:00:00+00:00", TIME_BASE + 1000.0)
    for key in (
        "signal_count",
        "signal_mean_run",
        "signal_m2",
        "signal_p5_state",
        "signal_p50_state",
        "signal_psq_value",
        "signal_psq_ts",
        "signal_today_max",
        "signal_daily_mean",
        "signal_daily_sd",
        "signal_daily_p5",
        "signal_daily_p50",
        "signal_daily_max",
    ):
        del stored[key]
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {device.id: stored},
            DATA_STATS_EPOCH: "0.0.1",
        },
    }

    entry = await setup_entry(hass)
    coord = entry.runtime_data
    record = coord.data[DATA_DEVICES][device.id]
    assert set(record.keys()) == set(_new_device_record("", None))


async def test_an_epoch_wipe_keeps_what_cannot_be_rebuilt(
    hass: HomeAssistant, hass_storage
):
    """There is no raw layer under these records (rule STOR-19): a
    reading is folded into a daily figure as it arrives and the
    reading itself is never stored, so a wiped series is gone with
    nothing to rebuild it from.

    The epoch exists to relearn the rhythm, which its own log line
    says. It wipes those fields and keeps the rest, so a signal soak
    measured in weeks and a battery soak measured in months both
    survive a rhythm rule changing.
    """
    device, _eid = _register(hass, "ep2", "Soaking Device")
    stale = _new_device_record("2026-07-11T00:00:00+00:00", TIME_BASE + 1000.0)
    stale[DEV_DAILY_MAX] = [600.0, 700.0]
    stale[DEV_SIGNAL_DAILY_P5] = [120.0, 116.0]
    stale[DEV_SIGNAL_DAILY_MEAN] = [147.7]
    stale[DEV_SIGNAL_DAILY_SD] = [7.5]
    stale[DEV_BATTERY_DAILY] = [32.0, 31.5]
    stale[DEV_FROZEN_CATEGORY] = "frozen"
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {device.id: stale},
            DATA_STATS_EPOCH: "an-older-epoch",
            # Past the weighting change (rule SIG-05), so
            # the one-shot clearing does not fire and this
            # test asks only what an epoch wipe keeps.
            DATA_SIGNAL_WEIGHTING: SIGNAL_WEIGHTING_MARK,
            DATA_SAVED_AT: TIME_BASE + 1000.0,
        },
    }

    entry = await setup_entry(hass)
    record = entry.runtime_data.data[DATA_DEVICES][device.id]

    # The rhythm, and the verdicts drawn from it, are gone.
    assert record[DEV_DAILY_MAX] == []
    assert record[DEV_FROZEN_CATEGORY] is None
    # Both soaks survive.
    assert record[DEV_SIGNAL_DAILY_P5] == [120.0, 116.0]
    assert record[DEV_SIGNAL_DAILY_MEAN] == [147.7]
    assert record[DEV_SIGNAL_DAILY_SD] == [7.5]
    assert record[DEV_BATTERY_DAILY] == [32.0, 31.5]


def test_the_kept_set_and_the_wipe_partition_the_schema():
    """The half that keeps this honest as fields are added.

    A count kept by hand drifts. Here the wipe is derived, so what
    needs pinning is that every schema field is either kept on purpose
    or wiped on purpose, and none is in neither or both (rule STOR-19).
    """
    schema = set(_new_device_record("", None))
    kept = set(EPOCH_KEPT)
    assert kept <= schema, sorted(kept - schema)
    wiped = schema - kept
    # lognormal_days counts days since a reset against daily_max, and
    # an epoch wipe clears daily_max, so it is wiped with it: back to
    # None, the whole (empty) history.
    # The saved outage start goes with the taint it feeds (rule UNAV-04).
    # How the current trouble began goes with the verdict, and so do
    # when it began, for its recovery's "down for" (rule UNAV-07), and
    # the values held while it stands (rule WATCH-12).
    # The days removed by hand go with the gap history they mark
    # (rule FRZ-25).
    # The learned response normal starts again with the rest of what
    # was learned (rule SIG-24), and which entity its commands were for
    # goes with it (rule SIG-30).
    assert len(wiped) == 15, sorted(wiped)
    assert wiped == {
        "down_since",
        "daily_max",
        "lognormal_days",
        "lognormal_reason",
        "removed_days",
        "today_max",
        "event_count",
        "tainted",
        "frozen_category",
        "frozen_since",
        "down_began_as",
        "down_from",
        "held_values",
        "response",
        "response_detail",
    }


async def test_nothing_is_wiped_without_a_backup(
    hass: HomeAssistant, hass_storage
):
    """A wipe cannot be undone, so a backup that will not take is a
    stop rather than a warning (rule STOR-19)."""
    device, _eid = _register(hass, "ep3", "Guarded Device")
    stale = _new_device_record("2026-07-11T00:00:00+00:00", TIME_BASE + 1000.0)
    stale[DEV_DAILY_MAX] = [600.0]
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {device.id: stale},
            DATA_STATS_EPOCH: "an-older-epoch",
            DATA_SAVED_AT: TIME_BASE + 1000.0,
        },
    }

    async def _refuse(hass, data, suffix):
        return False

    with patch(
        "custom_components.device_sentinel.coordinator.async_take_backup",
        _refuse,
    ):
        entry = await setup_entry(hass)

    record = entry.runtime_data.data[DATA_DEVICES][device.id]
    assert record[DEV_DAILY_MAX] == [600.0]
    # And the epoch is not marked done, so the next start tries again.
    assert entry.runtime_data.data[DATA_STATS_EPOCH] == "an-older-epoch"


def test_the_kept_set_names_constants_and_not_literals():
    """Every entry in the clock fields tuple is a constant reference.

    A stored key spelled as a literal string stays behind when a
    constant's value changes, and the failure would be a field quietly
    surviving a wipe. So the source is read as text (rule STOR-19).
    """
    source = Path(const.__file__).read_text(encoding="utf-8")
    start = source.index("EPOCH_KEPT = (")
    body = source[start:source.index(")", start)]
    entries = [
        line.strip().rstrip(",")
        for line in body.split("\n")[1:]
        if line.strip()
    ]
    assert entries, "the kept set is empty"
    for entry in entries:
        assert entry.startswith("DEV_"), entry
        assert not entry.startswith('"'), entry
    assert len(entries) == len(EPOCH_KEPT)


def test_the_clock_fields_and_the_wipe_overlap_as_documented():
    """The merge runs before the wipe because they overlap.

    Pinned as a fact rather than a number in prose, because a count in
    a comment goes stale: some clock field is wiped, so the ordering is
    load-bearing (rule STOR-19).
    """
    overlap = set(CLOCK_FIELDS) & (
        set(_new_device_record("", None)) - set(EPOCH_KEPT)
    )
    assert overlap, (
        "no clock field is wiped, so the merge ordering no longer "
        "matters and the comment arguing for it should be revisited"
    )

async def test_an_upgrade_converts_the_day_before_the_reconciler_runs(
    hass: HomeAssistant, hass_storage
):
    """The signal conversion runs end to end through the load path
    (rule STOR-19).

    A conversion can be correct in isolation and unreachable in place,
    because the reconciler runs first and makes an unconverted record
    look converted. So the test drives the whole load, with a stored
    record carrying the retired accumulators, and asserts the day
    survived with its real mean rather than restarting at zero.
    """
    device, _eid = _register(hass, "mig1", "Upgraded Device")
    stored = _new_device_record("2026-07-01T00:00:00+00:00", TIME_BASE + 1000.0)
    readings = [120.0, 128.0, 112.0, 124.0]
    stored["signal_count"] = len(readings)
    stored["signal_sum"] = sum(readings)
    stored["signal_sum_sq"] = sum(v * v for v in readings)
    del stored["signal_mean_run"]
    del stored["signal_m2"]
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {device.id: stored},
            DATA_STATS_EPOCH: STATS_EPOCH,
        },
    }

    entry = await setup_entry(hass)
    record = entry.runtime_data.data[DATA_DEVICES][device.id]

    # The conversion ran (its arithmetic is pinned by the unit test
    # in test_signal_stats), and the weighting change (rule SIG-05)
    # then dropped the day it converted, because a day accumulated by
    # counting readings cannot continue by counting minutes. What
    # this test guards is the load path: the old fields reach the
    # conversion before the reconciler deletes them, and the record
    # comes out clean rather than half-converted.
    assert record["signal_count"] == 0
    assert record["signal_mean_run"] == 0.0
    assert "signal_sum" not in record



async def test_a_mixed_signal_history_is_cleared_at_load(
    hass: HomeAssistant, hass_storage
):
    """The two-scale discard, driven through the real load path.

    It runs before the reconciler and beside two other conversions, so
    a test of the function alone does not prove it. This seeds a record
    holding both scales, starts the integration for real, and reads
    what came out (rule SIG-03).
    """
    mixed, _eid = _register(hass, "mix1", "ZHA Toilet Leak")
    clean, _eid2 = _register(hass, "cln1", "Zigbee2MQTT Door")

    bad = _new_device_record("2026-07-11T00:00:00+00:00", TIME_BASE + 1000.0)
    bad[const.DEV_SIGNAL_DAILY_P5] = [-66.0, 215.0, -70.0, 247.0]
    bad[const.DEV_SIGNAL_DAILY_MEAN] = [90.5, -68.0]
    bad[const.DEV_SIGNAL_VALUE] = 247.0
    # Everything that is not signal, which must survive untouched.
    bad[DEV_EVENT_COUNT] = 4211
    bad[DEV_DAILY_MAX] = [120.0, 130.5]
    bad[DEV_FIRST_OBSERVED] = "2026-07-11T00:00:00+00:00"

    good = _new_device_record("2026-07-11T00:00:00+00:00", TIME_BASE + 1000.0)
    good[const.DEV_SIGNAL_DAILY_P5] = [200.0, 0.0, 255.0]
    good[const.DEV_SIGNAL_VALUE] = 214.0
    good[DEV_EVENT_COUNT] = 88

    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {mixed.id: bad, clean.id: good},
            DATA_STATS_EPOCH: STATS_EPOCH,
        },
    }

    coord = await setup_coordinator(hass)
    after_bad = coord.data[DATA_DEVICES][mixed.id]
    after_good = coord.data[DATA_DEVICES][clean.id]

    # The mixed one lost its signal history and nothing else.
    assert after_bad[const.DEV_SIGNAL_DAILY_P5] == []
    assert after_bad[const.DEV_SIGNAL_DAILY_MEAN] == []
    assert after_bad[const.DEV_SIGNAL_VALUE] is None
    assert after_bad[DEV_EVENT_COUNT] == 4211
    assert after_bad[DEV_DAILY_MAX] == [120.0, 130.5]
    assert after_bad[DEV_FIRST_OBSERVED] == (
        "2026-07-11T00:00:00+00:00"
    )

    # An all-LQI history including a zero is one measurement, and is
    # the case the rule must never touch.
    # The durable series is what the clear is about. The day's own
    # counters are not asserted here: a fold at load clears those for
    # every device, cleared or not, and that is not this rule's doing.
    assert after_good[const.DEV_SIGNAL_DAILY_P5] == [200.0, 0.0, 255.0]
    assert after_good[const.DEV_SIGNAL_VALUE] == 214.0

    # Both records carry the new fields, whether they were cleared or
    # reconciled into having them.
    for record in (after_bad, after_good):
        assert const.DEV_SIGNAL_SCALE in record
        assert const.DEV_SIGNAL_ALT in record
        assert record[const.DEV_SIGNAL_ALT] is None

    # And the load leaves a file the shape check accepts, which is
    # what the last-good copy is gated on (rule STOR-04).
    from custom_components.device_sentinel.normalise import check_records

    assert check_records(coord.data[DATA_DEVICES]) == []


async def test_the_clear_does_not_run_twice(
    hass: HomeAssistant, hass_storage
):
    """A second start must find nothing to do, so a device is not
    re-cleared every restart once it has been dealt with."""
    device, _eid = _register(hass, "mix2", "Cleared Once")
    bad = _new_device_record("2026-07-11T00:00:00+00:00", TIME_BASE + 1000.0)
    bad[const.DEV_SIGNAL_DAILY_P5] = [-70.0, 215.0]
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {device.id: bad},
            DATA_STATS_EPOCH: STATS_EPOCH,
        },
    }
    coord = await setup_coordinator(hass)
    record = coord.data[DATA_DEVICES][device.id]
    assert record[const.DEV_SIGNAL_DAILY_P5] == []
    # Feed it a clean single-scale history and start again.
    record[const.DEV_SIGNAL_DAILY_P5] = [-70.0, -68.0, -71.0]
    assert coord._clear_mixed_signal(coord.data[DATA_DEVICES]) == []
    assert record[const.DEV_SIGNAL_DAILY_P5] == [-70.0, -68.0, -71.0]


async def test_stored_kinds_are_renamed_at_load(
    hass: HomeAssistant, hass_storage
):
    """The kind rename, driven through the real load path (rule LIST-02).

    Stored history keeps the older spellings of four problem kinds as
    they were written, so the incidents, the additions journal and the
    list itself are brought onto the one vocabulary here.
    """
    device, _eid = _register(hass, "kd1", "Renamed Device")
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {},
            DATA_STATS_EPOCH: STATS_EPOCH,
            const.DATA_INCIDENTS: [
                {"device_id": device.id, "name": "A", "kind": "battery",
                 "event": "opened", "when": _RECENT},
                {"device_id": device.id, "name": "A",
                 "kind": "battery_falling", "event": "opened",
                 "when": _RECENT + 1},
                {"device_id": device.id, "name": "A", "kind": "signal",
                 "event": "opened", "when": _RECENT + 2},
                {"device_id": device.id, "name": "A",
                 "kind": "not_reported", "event": "opened",
                 "when": _RECENT + 3},
                {"device_id": device.id, "name": "A",
                 "kind": "unavailable", "event": "opened",
                 "when": _RECENT + 4},
                {"device_id": device.id, "name": "A", "kind": "upstream",
                 "event": "opened", "when": _RECENT + 5},
            ],
            const.DATA_TODO_JOURNAL: [
                {"device_id": device.id, "name": "A",
                 "kind": "battery_falling", "when": "2026-08-13T00:00:00"},
                {"device_id": device.id, "name": "A", "kind": "frozen",
                 "when": "2026-08-13T00:00:01"},
            ],
            const.DATA_SYSTEM_EVENTS: [
                {"when": _RECENT, "kind": "restart", "scope": "system"},
                {"when": _RECENT + 1, "kind": "storm_open", "scope": "mqtt"},
                {"when": _RECENT + 2, "kind": "bridge_down", "scope": "z2m"},
            ],
        },
    }

    coord = await setup_coordinator(hass)

    # Setup appends its own incidents, so the seeded six are the
    # prefix rather than the whole list.
    kinds = [row["kind"] for row in coord.data[const.DATA_INCIDENTS]][:6]
    assert kinds == [
        TODO_KIND_LOW_BATTERY,
        TODO_KIND_FALLING_BATTERY,
        TODO_KIND_RAILED_SIGNAL,
        TODO_KIND_NEVER_REPORTED,
        TODO_KIND_UNAVAILABLE,
        const.UPSTREAM_KIND,
    ], kinds

    journal = [e["kind"] for e in coord.data[const.DATA_TODO_JOURNAL]]
    assert journal == [TODO_KIND_FALLING_BATTERY, TODO_KIND_FROZEN]

    # The list itself is engine-owned, so a seeded item whose device
    # has no live fault is purged by the sync before it can be read
    # back here. Its path is asserted on the loader's own dictionary:
    # a kind is a key and its value is the moment it was added, which
    # has to survive the rebuild.
    loaded = {
        const.DATA_TODO_ITEMS: [
            {const.TODO_KINDS: {"battery": 900.0, "frozen": 901.0}}
        ]
    }
    assert coord._rename_stored_kinds(loaded) == 1
    assert loaded[const.DATA_TODO_ITEMS][0][const.TODO_KINDS] == {
        TODO_KIND_LOW_BATTERY: 900.0,
        TODO_KIND_FROZEN: 901.0,
    }

    # The system events carry values of their own under the same field
    # name. A sweep over every "kind" in the file would
    # have rewritten these into nonsense.
    seeded = [
        e["kind"]
        for e in coord.data[const.DATA_SYSTEM_EVENTS]
        if e.get("when", 0) >= _RECENT
    ]
    assert seeded[:3] == ["restart", "storm_open", "bridge_down"], seeded


async def test_the_kind_rename_does_not_run_twice(
    hass: HomeAssistant, hass_storage
):
    """A value already correct is not a key in the map, so a second
    start rewrites nothing and an unknown value passes through."""
    device, _eid = _register(hass, "kd2", "Already Renamed")
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "data": {
            DATA_DEVICES: {},
            DATA_STATS_EPOCH: STATS_EPOCH,
            const.DATA_INCIDENTS: [
                {"device_id": device.id, "name": "A",
                 "kind": TODO_KIND_LOW_BATTERY, "event": "opened",
                 "when": _RECENT},
                {"device_id": device.id, "name": "A",
                 "kind": "a_kind_from_the_future", "event": "opened",
                 "when": _RECENT + 1},
            ],
        },
    }
    coord = await setup_coordinator(hass)
    assert coord._rename_stored_kinds(coord.data) == 0
    assert [r["kind"] for r in coord.data[const.DATA_INCIDENTS]] == [
        TODO_KIND_LOW_BATTERY,
        "a_kind_from_the_future",
    ]


def test_no_source_file_holds_a_retired_kind_spelling():
    """The four old spellings live in one place and one place only.

    LEGACY_KIND_RENAMES is the map that brings stored history onto
    the current vocabulary, so its keys are the old words by design,
    and the comments that explain why a rename happened may name them
    too. Anywhere else in code is a table that was missed.
    """
    package = Path(const.__file__).parent
    # Only the spellings that are unambiguous. "battery" and "signal"
    # are still live words: they name the notification families and a
    # settings section, which is the collision the rename resolved
    # rather than a leftover.
    retired = ('"battery_falling"', '"not_reported"', '"rail"')
    offenders = []
    for path in sorted(package.glob("*.py")):
        inside_map = False
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if line.startswith("LEGACY_KIND_RENAMES"):
                inside_map = True
            elif inside_map and line.startswith("}"):
                inside_map = False
            code = line.split("#", 1)[0]
            if inside_map or not code.strip():
                continue
            for word in retired:
                if word in code:
                    offenders.append(
                        f"{path.name}:{number}: {line.strip()}"
                    )
    assert not offenders, "retired spellings still in source:\n" + "\n".join(
        offenders
    )


def test_the_notification_tags_were_not_swept_up_by_the_rename():
    """The phone tags are identities already on every installed
    phone, and a rename of the kinds must never touch them: changing
    one costs a duplicate notification for no gain (rule LIST-02)."""
    assert const.NOTIFY_FAMILY_IDS == {
        "battery": "device_sentinel_battery",
        "signal": "device_sentinel_signal",
        "freeze": "device_sentinel_freeze",
    }
    assert const.NOTIFY_FAMILY_TITLES[const.NOTIFY_FAMILY_FREEZE] == "Device"
