# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: helpers.py, Version: 0.31.3 (2026-12-10)

"""Shared test helpers, one version of each.

One copy of each helper, so a test's behavior never depends on which
copy its file holds. Each extra parameter defaults to the simplest
case, so a caller that wants the plain behavior writes nothing extra,
and a caller that wants a variant asks for it by name.

Every helper here is a plain function, imported, not a fixture, so a
call site reads `await setup_entry(hass)`. Fixtures that every test
shares stay in conftest.py; these are the building blocks a test calls
directly.
"""

from __future__ import annotations

from awesomeversion import AwesomeVersion

from custom_components.device_sentinel.const import OPTIONS_MINOR_VERSION
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "device_sentinel"

# Set by the real_disk fixture while a test writes real files.
REAL_DISK_MARK = "device_sentinel_test_real_disk"


async def start_storage_as_home_assistant_does(hass: HomeAssistant) -> None:
    """Start Home Assistant's storage the way a real start does.

    At start Home Assistant lists the files in .storage once, and from
    then on a Store whose file was not on that list reads as missing
    without looking at the disk, until something saves through it. The
    harness never makes the list, so a file put back on disk always
    read as there, and a restore that read its file back through a
    Store passed every test while a real start went on empty (rule
    STOR-08). Called before each start of a test on the real disk.
    """
    if not hass.data.get(REAL_DISK_MARK):
        return
    from homeassistant.helpers import storage as ha_storage

    manager = ha_storage._StoreManager(hass)
    hass.data[ha_storage.STORAGE_MANAGER] = manager
    await manager.async_initialize()

# From Home Assistant 2026.8 a device belongs to exactly one config
# entry, and asking for a second one is refused. The suite runs on two
# harnesses until the minimum version reaches 2026.8, and a test that
# needs a device with two owners can only be built on the older one.
MULTI_OWNER_POSSIBLE = AwesomeVersion(HA_VERSION) < AwesomeVersion("2026.8.0")
MULTI_OWNER_GONE = (
    "a device can belong to only one config entry from Home Assistant "
    "2026.8; this case is proven on the 2026.5 harness"
)


async def setup_entry(
    hass: HomeAssistant, options: dict | None = None
) -> MockConfigEntry:
    """Set up the integration and return its config entry.

    options defaults to none, so a test that does not care about
    settings calls setup_entry(hass) and gets the plain integration;
    a test that needs a threshold or a target passes options.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Device Sentinel",
        data={},
        options=options or {},
        # A fresh install is created at the current version and runs
        # no migration, which is what a test writing today's option
        # names describes. Left at the default, every entry here would
        # arrive looking like an old upgrade and the migration chain
        # would rename the names the test just wrote.
        version=1,
        minor_version=OPTIONS_MINOR_VERSION,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # Device Sentinel's own setup registers its entities, which opens a
    # registry cooldown. On a real server time passes before anything
    # else happens, so the view catches up here (rule WATCH-11).
    await registry_settled(hass)
    # The entities a test registers stand for an integration already
    # loaded when Device Sentinel starts, the common case, so a value a
    # test writes after setup is a device speaking. The first value of
    # an integration that loads later is tested through the restart
    # helpers, which keep this set (rule UNAV-05).
    entry.runtime_data._stateless_at_start.clear()
    return entry


async def setup_coordinator(
    hass: HomeAssistant, options: dict | None = None
):
    """Set up the integration and return its coordinator.

    The coordinator is entry.runtime_data; most tests want it rather
    than the entry, so this is the common entry point. A test that
    needs the entry itself (to reload or read its id) calls
    setup_entry instead.
    """
    entry = await setup_entry(hass, options)
    return entry.runtime_data


async def write_reports(hass: HomeAssistant, coordinator, *args):
    """Write the reports as Device Sentinel does, behind its report lock.

    Every write Device Sentinel makes waits its turn on that lock (rule
    BRIEF-14). A test that wrote outside it raced the brief the clock
    started in the same minute, when its clock crossed the brief time:
    both moved the same temporary file. Returns what the writer returns.
    """
    async with coordinator._report_lock:
        return await hass.async_add_executor_job(coordinator._write_reports, *args)


def register_device(
    hass: HomeAssistant,
    uid: str,
    name: str | None = None,
    entity_count: int = 1,
    entity_domain: str = "sensor",
):
    """Create a real registry device with N entities under a source.

    Returns (device, [entity_id, ...]). A device must exist in the
    registry or setup prunes its storage record as an orphan, so tests
    that drive a device through the coordinator register it here first.

    name defaults to the uid, entity_count to one, the entity domain
    to sensor. The return is always the device and the list of entity
    ids; a caller wanting the single common case reads
    device, (eid,) = ... or indexes [0].
    """
    source = MockConfigEntry(domain="test", title="Source")
    source.add_to_hass(hass)
    # A device in a running house sits behind an integration that has
    # loaded, and Device Sentinel asks the entry for that. Left unloaded,
    # every fixture device would read as one whose integration is still
    # starting (rule UP-04).
    source.mock_state(hass, ConfigEntryState.LOADED)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("test", uid)},
        name=name or uid,
    )
    entity_ids = []
    for index in range(entity_count):
        suffix = uid if entity_count == 1 else f"{uid}_{index}"
        entry = er.async_get(hass).async_get_or_create(
            entity_domain,
            "test",
            suffix,
            device_id=device.id,
            config_entry=source,
        )
        entity_ids.append(entry.entity_id)
    return device, entity_ids


def register_fleet(
    hass: HomeAssistant,
    source: MockConfigEntry,
    count: int,
    prefix: str = "dev",
):
    """Create count devices under one shared source entry.

    Used by the storm tests, which need a whole fleet under a single
    config entry so the entry can be judged a synchronized poller. The
    source is passed in rather than made here, because those tests set
    its domain deliberately (poller, zigbee_like) and then assert on
    it. Returns a list of (device, entity_id).
    """
    fleet = []
    for index in range(count):
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=source.entry_id,
            identifiers={("test", f"{prefix}{index}")},
            name=f"{prefix} {index}",
        )
        # The entity's platform is the integration that made it, as in
        # Home Assistant: a device of `poller` whose entity said `test`
        # was, to the registry, another integration's entity on it, and
        # such an entity is not the device speaking (rule WATCH-02).
        entry = er.async_get(hass).async_get_or_create(
            "sensor",
            source.domain,
            f"{prefix}_uid{index}",
            device_id=device.id,
            config_entry=source,
        )
        fleet.append((device, entry.entity_id))
    return fleet


def flat_schema(schema) -> dict:
    """Return a form's fields with section nesting removed.

    Every exclude picker sits in a section, so a test reading
    `result["data_schema"].schema` meets a `section` object, not a
    selector. The nesting only draws the screen and changes nothing
    stored, so a test asking what a picker offers should not have to
    know which section holds it (rule CFG-02).
    """
    from homeassistant.data_entry_flow import section as _section

    flat = {}
    for key, value in schema.items():
        if isinstance(value, _section):
            flat.update(flat_schema(value.schema.schema))
        else:
            flat[key] = value
    return flat


def nest_for(step: str, payload: dict) -> dict:
    """Return a submit payload with the excludes under their section.

    The four sectioned steps take their exclude picks nested and store
    them flat (rule CFG-02). A test that knows the flat keys can hand
    them here rather than restating the section layout.
    """
    sections = {
        "battery": ("battery_muting", "battery_excluded_"),
        "signal": ("signal_muting", "signal_excluded_"),
        "freeze": ("freeze_muting", "freeze_excluded_"),
        "exclusions": ("exclusions", "excluded_"),
    }
    if step not in sections:
        return dict(payload)
    name, prefix = sections[step]
    loose, nested, unavailable = {}, {}, {}
    for key, value in payload.items():
        if key.startswith(prefix):
            nested[key] = value
        elif step == "freeze" and key.startswith("unavailable_muted_"):
            # Its own section on the same screen (rule MUTE-06).
            unavailable[key] = value
        else:
            loose[key] = value
    loose[name] = nested
    if unavailable:
        loose["unavailable_muting"] = unavailable
    return loose


def add_mac(hass: HomeAssistant, device, mac: str):
    """Give a registry device one more MAC connection.

    Home Assistant 2026.9 deprecated `merge_connections`, and from code
    it cannot tie to an integration a deprecated call raises. Passing
    the whole set as `new_connections` is the replacement it names, and
    it behaves the same on every harness the suite runs on.
    """
    registry = dr.async_get(hass)
    current = registry.async_get(device.id)
    connections = set(current.connections) if current else set()
    connections.add((dr.CONNECTION_NETWORK_MAC, mac))
    return registry.async_update_device(
        device.id, new_connections=connections
    )


def devices_of_entry(hass: HomeAssistant, entry_id: str) -> list:
    """Return the registry devices a config entry owns.

    Reading `registry.devices` as a mapping is deprecated from 2026.9,
    and iterating it yields entries only from 2026.9. The lookup by
    config entry reads the same on every harness.
    """
    return dr.async_entries_for_config_entry(dr.async_get(hass), entry_id)


def record_events(hass: HomeAssistant, event_type: str) -> list:
    """Record the data of every event of one type, in firing order.

    A plain function or lambda passed to `hass.bus.async_listen` is not
    a callback, so Home Assistant runs it as a job off the event loop,
    and a burst of events can be recorded out of order: fifty down and
    up pairs were measured arriving interleaved in up to eleven runs of
    twenty. A callback runs in the loop, in firing order, which is the
    order a test about events needs.
    """
    seen: list = []

    @callback
    def _record(event: Event) -> None:
        seen.append(dict(event.data))

    hass.bus.async_listen(event_type, _record)
    return seen


def record_labelled(hass: HomeAssistant, labels: dict[str, str]) -> list:
    """Record several event types into one list, in firing order.

    `labels` maps each event type to the word stored beside its data,
    so a test about pairing reads `("down", {...})` then
    `("restored", {...})`. Ordered for the reason `record_events` gives.
    """
    seen: list = []
    for event_type, label in labels.items():

        @callback
        def _record(event: Event, _label: str = label) -> None:
            seen.append((_label, dict(event.data)))

        hass.bus.async_listen(event_type, _record)
    return seen


def probe_lines(coord, node=None):
    """The probe lines written this session, as dicts.

    The probe renders each line at once and appends it to
    stack_probe.md at the next tick, so a test reads the rendered
    lines, keyed by the probe's own column names; DEVICE is the name
    (rule STACK-12).
    """
    from custom_components.device_sentinel.const import (
        PROBE_AGREES,
        PROBE_DETAIL,
        PROBE_DEVICE_ID,
        PROBE_NODE,
        PROBE_NOW,
        PROBE_SENTINEL,
        PROBE_STACK,
        PROBE_WAS,
        PROBE_WHEN,
    )

    keys = (PROBE_WHEN, PROBE_STACK, PROBE_NODE, PROBE_DEVICE_ID, PROBE_WAS,
            PROBE_NOW, PROBE_SENTINEL, PROBE_AGREES, PROBE_DETAIL)
    rows = []
    for line in coord._probe_recent:
        cells = [cell.strip() for cell in line.strip().strip("|").split(" | ")]
        row = dict(zip(keys, cells))
        if node is None or row[PROBE_NODE] == node:
            rows.append(row)
    return rows


def card_message(hass):
    """The state card's message as Home Assistant holds it, or None.

    The card is raised through Home Assistant's own persistent
    notification helpers, not a service call, so a test reads it from
    where it lives rather than from a mocked service (rule NOTE-11).
    """
    from homeassistant.components.persistent_notification import (
        _async_get_or_create_notifications,
    )

    from custom_components.device_sentinel.const import NOTIFY_CARD_ID

    card = _async_get_or_create_notifications(hass).get(NOTIFY_CARD_ID)
    return card["message"] if card else None



async def registry_settled(hass: HomeAssistant) -> None:
    """Let Device Sentinel's view of the registry catch up, as 2 seconds would.

    A registry change rebuilds the view at once only when no rebuild ran
    in the last cooldown, and otherwise when the cooldown ends. A test
    that changes the registry and then reads the view calls this between
    the two. It runs any rebuild the debouncer is holding and clears the
    cooldown, as a real server does once the cooldown passes, without
    moving Home Assistant's clock, so no other timer fires (rule WATCH-11).
    """
    await hass.async_block_till_done()
    for entry in hass.config_entries.async_entries("device_sentinel"):
        coord = getattr(entry, "runtime_data", None)
        debouncer = getattr(coord, "_registry_debouncer", None)
        if debouncer is None:
            continue
        pending = debouncer._execute_at_end_of_timer
        debouncer.async_cancel()
        if pending:
            coord._rebuild_and_notify()
    await hass.async_block_till_done()


async def settle_parked(hass, coordinator) -> None:
    """A minute passes for the items whose last problem cleared: each
    waits 60 seconds before it leaves and its recovery is told, dated
    when it cleared. For tests that do not move the clock, the list is
    synced as it would be a minute on (rule LIST-06)."""
    from datetime import timedelta
    from unittest.mock import patch

    from homeassistant.util import dt as dt_util

    from custom_components.device_sentinel.const import INCIDENT_SETTLE_SECONDS

    later = dt_util.utcnow() + timedelta(seconds=INCIDENT_SETTLE_SECONDS + 1)
    with patch.object(dt_util, "utcnow", return_value=later):
        coordinator._sync_problem_list()
    await hass.async_block_till_done()


def share_names_off(hass: HomeAssistant, entry) -> None:
    """Turn Share Names in Diagnostics off, so the download shows each
    device, entity, area and label by its stand-in (rule STOR-21)."""
    hass.config_entries.async_update_entry(entry, options={**entry.options, "share_names": False})


def thresholds(level: float) -> dict:
    """Every battery type's low line set to one level, for a test that
    judges one cell against a line it chose (rule BAT-03)."""
    from custom_components.device_sentinel.const import LOW_THRESHOLD_KEYS

    return {key: level for key, _default in LOW_THRESHOLD_KEYS.values()}


def give_issue(flow, issue_id: str) -> None:
    """Hand a repair flow its issue, as Home Assistant's flow manager does.

    From 2026.11 the flow reads its issue from its context and refuses to
    have it set directly from 2026.12; before, it was a plain attribute.
    A test that builds the flow itself gives it the way its release reads.
    """
    if isinstance(getattr(type(flow), "issue_id", None), property):
        flow.context = {**(getattr(flow, "context", None) or {}), "issue_id": issue_id}
    else:
        flow.issue_id = issue_id
