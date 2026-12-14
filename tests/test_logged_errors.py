# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_logged_errors.py, Version: 0.31.9 (2026-12-14)

"""Logged Errors under Extended Diagnostics (rule STACK-23).

Every warning and error Home Assistant logs is counted by integration
and hour, and by device when the record names an entity Home Assistant
knows. The message is never kept. Catching costs the logging thread one
append; a burst beyond the queue is counted as uncounted. Kept 14 days
across restarts, stopped when the choice is unticked and dropped at the
next fold.
"""

from __future__ import annotations

import json
import logging
import threading
import time

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.config_flow import _studiable
from custom_components.device_sentinel.const import (
    CONF_STUDY_HARDWARE,
    DATA_LOGGED_ERRORS,
    ERRORS_KEY,
    LOGGED_ERRORS_KEYS_PER_HOUR,
    LOGGED_ERRORS_QUEUE_CAP,
    STUDIABLE,
)
from custom_components.device_sentinel.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.device_sentinel.study_errors import (
    LoggedErrorCounter,
    domain_of_logger,
    source_of,
)

from .helpers import setup_coordinator, setup_entry

CHOSEN = {CONF_STUDY_HARDWARE: [STUDIABLE[ERRORS_KEY]]}


def _counters() -> list[logging.Handler]:
    return [h for h in logging.root.handlers if isinstance(h, LoggedErrorCounter)]


def _leviton(hass: HomeAssistant):
    """A Leviton switch: a decora_wifi light on a device of its own."""
    entry = MockConfigEntry(domain="decora_wifi", title="Leviton")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("decora_wifi", "D1")}, name="Barn Lights",
    )
    er.async_get(hass).async_get_or_create(
        "light", "decora_wifi", "D1", device_id=device.id, suggested_object_id="barn_lights",
    )
    return device


def _find(value, key):
    """The first value under a key, anywhere in the download."""
    if isinstance(value, dict):
        if key in value:
            return value[key]
        for inner in value.values():
            found = _find(inner, key)
            if found is not None:
                return found
    return None


def _rows(coord) -> dict:
    return coord.errors_diagnostics()


async def _stop(coord) -> None:
    coord._errors_detach()


async def test_the_switch_runs_it_on_every_house_with_no_box(hass: HomeAssistant):
    from custom_components.device_sentinel.study import studied_domains

    assert STUDIABLE[ERRORS_KEY] not in _studiable(hass)
    assert ERRORS_KEY in studied_domains({"extended_diagnostics": True})


async def test_nothing_is_caught_unless_chosen(hass: HomeAssistant):
    before = len(_counters())
    coord = await setup_coordinator(hass, {})
    assert len(_counters()) == before
    logging.getLogger("homeassistant.components.decora_wifi.light").error("fails")
    coord.probe_tick(time.time())
    assert DATA_LOGGED_ERRORS not in coord.data
    assert "logged_errors" not in coord.study_diagnostics


async def test_catching_starts_with_the_entry_before_the_first_minute(hass: HomeAssistant):
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        assert coord._error_counter in logging.root.handlers
        logging.getLogger("homeassistant.components.decora_wifi.light").error("early")
        assert len(coord._error_counter.queue) == 1
    finally:
        await _stop(coord)


async def test_counted_by_integration_level_and_hour(hass: HomeAssistant):
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        log = logging.getLogger("homeassistant.components.decora_wifi.light")
        for _ in range(3):
            log.error("Failed to update %s", "something")
        log.warning("slow")
        coord._errors_tick(time.time())
        rows = _rows(coord)["integrations"]
        error = [r for r in rows if r["integration"] == "decora_wifi" and r["level"] == "error"]
        warning = [r for r in rows if r["integration"] == "decora_wifi" and r["level"] == "warning"]
        assert error[0]["total"] == 3 and error[0]["source"] == "homeassistant.components.decora_wifi.light"
        assert warning[0]["total"] == 1
        assert sum(error[0]["by_hour"].values()) == 3
        day = _rows(coord)["by_day"]
        assert sum(t.get("error", 0) for t in day.values()) >= 3
    finally:
        await _stop(coord)


async def test_info_and_debug_are_not_counted(hass: HomeAssistant):
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        log = logging.getLogger("homeassistant.components.decora_wifi.light")
        log.setLevel(logging.DEBUG)
        log.info("hello")
        log.debug("detail")
        coord._errors_tick(time.time())
        assert not [r for r in _rows(coord)["integrations"] if r["integration"] == "decora_wifi"]
    finally:
        log.setLevel(logging.NOTSET)
        await _stop(coord)


async def test_update_fails_is_counted_against_the_device(hass: HomeAssistant):
    """Home Assistant's own words for a polled entity whose update
    threw: the entity's integration and device take the count, and the
    exception's class is kept."""
    device = _leviton(hass)
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        log = logging.getLogger("homeassistant.helpers.entity")
        for _ in range(2):
            try:
                raise ConnectionError("cloud said no to marc@example.com")
            except ConnectionError:
                log.exception("Update for %s fails", "light.barn_lights")
        coord._errors_tick(time.time())
        found = _rows(coord)
        mine = [r for r in found["devices"] if r["device_id"] == device.id]
        assert len(mine) == 1
        assert mine[0]["total"] == 2
        assert mine[0]["integration"] == "decora_wifi"
        assert mine[0]["exception"] == "ConnectionError"
        assert mine[0]["source"] == "homeassistant.helpers.entity"
        assert mine[0]["name"] == "Barn Lights"
        assert [r for r in found["integrations"] if r["integration"] == "decora_wifi"][0]["total"] == 2
    finally:
        await _stop(coord)


async def test_an_id_in_the_template_or_an_entity_passed_whole_is_found(hass: HomeAssistant):
    device = _leviton(hass)
    coord = await setup_coordinator(hass, CHOSEN)

    class Whole:
        entity_id = "light.barn_lights"

    try:
        logging.getLogger("custom_components.leviton_cloud").error("Update for light.barn_lights failed")
        logging.getLogger("homeassistant.helpers.entity").error("Update for %s fails", Whole())
        coord._errors_tick(time.time())
        mine = [r for r in _rows(coord)["devices"] if r["device_id"] == device.id]
        assert sum(r["total"] for r in mine) == 2
        # The logger's own integration wins over the entity's.
        assert {r["integration"] for r in mine} == {"leviton_cloud", "decora_wifi"}
    finally:
        await _stop(coord)


async def test_the_message_never_reaches_the_download(hass: HomeAssistant):
    """A tester's log carried his email address inside an error."""
    _leviton(hass)
    entry = await setup_entry(hass, CHOSEN)
    coord = entry.runtime_data
    try:
        log = logging.getLogger("homeassistant.components.decora_wifi.light")
        log.error("Login failed for %s with password %s", "marc@example.com", "hunter2secret")
        log.error("Token TOPSECRETTOKEN refused for light.barn_lights")
        try:
            raise ValueError("ValueSecretInException")
        except ValueError:
            log.exception("Update for %s fails", "light.barn_lights")
        coord._errors_tick(time.time())
        download = json.dumps(await async_get_config_entry_diagnostics(hass, entry), default=str)
        assert "logged_errors" in download
        for secret in ("marc@example.com", "hunter2secret", "TOPSECRETTOKEN", "ValueSecretInException", "Login failed"):
            assert secret not in download
        assert json.dumps(coord.data[DATA_LOGGED_ERRORS]).find("marc@") == -1
    finally:
        await _stop(coord)


async def test_logged_from_another_thread_is_counted(hass: HomeAssistant):
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        def worker():
            for _ in range(50):
                logging.getLogger("homeassistant.components.vicare.sensor").error("timeout")

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        coord._errors_tick(time.time())
        row = [r for r in _rows(coord)["integrations"] if r["integration"] == "vicare"][0]
        assert row["total"] == 200
    finally:
        await _stop(coord)


def test_catching_costs_the_logging_thread_almost_nothing():
    """Twenty thousand records into a counter: each a few microseconds,
    and past the cap each is a single count."""
    counter = LoggedErrorCounter()
    record = logging.LogRecord(
        "homeassistant.helpers.entity", logging.ERROR, __file__, 1,
        "Update for %s fails", ("light.barn_lights",), None,
    )
    start = time.perf_counter()
    for _ in range(20000):
        counter.handle(record)
    spent = time.perf_counter() - start
    assert spent < 1.0, spent
    assert len(counter.queue) == LOGGED_ERRORS_QUEUE_CAP
    assert counter.overflow == 20000 - LOGGED_ERRORS_QUEUE_CAP


async def test_a_burst_is_drained_quickly_and_the_overflow_counted(hass: HomeAssistant):
    _leviton(hass)
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        log = logging.getLogger("homeassistant.helpers.entity")
        for _ in range(LOGGED_ERRORS_QUEUE_CAP + 700):
            log.error("Update for %s fails", "light.barn_lights")
        start = time.perf_counter()
        coord._errors_tick(time.time())
        spent = time.perf_counter() - start
        assert spent < 2.0, spent
        found = _rows(coord)
        counted = sum(r["total"] for r in found["integrations"] if r["integration"] == "decora_wifi")
        assert counted == LOGGED_ERRORS_QUEUE_CAP
        assert found["uncounted"] == 700
        assert not coord._error_counter.queue
    finally:
        await _stop(coord)


async def test_an_hour_keeps_a_bounded_number_of_rows(hass: HomeAssistant):
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        for n in range(LOGGED_ERRORS_KEYS_PER_HOUR + 20):
            logging.getLogger(f"homeassistant.components.fake{n}").error("x")
        coord._errors_tick(time.time())
        record = coord.data[DATA_LOGGED_ERRORS]
        assert all(len(rows) <= LOGGED_ERRORS_KEYS_PER_HOUR for rows in record["hours"].values())
        assert _rows(coord)["uncounted"] >= 20
    finally:
        await _stop(coord)


def test_a_logger_name_keeps_only_its_code_parts():
    assert source_of("homeassistant.components.decora_wifi.light") == "homeassistant.components.decora_wifi.light"
    assert source_of("pyatv.192.168.1.5") == "pyatv"
    assert source_of("lib.host-name.x") == "lib"
    assert source_of("a.b.c.d.e.f.g") == "a.b.c.d.e"


def test_a_library_logger_belongs_to_the_integration_that_lists_it():
    owners = {"decora_wifi": "decora_wifi", "pyvicare": "vicare"}
    assert domain_of_logger("homeassistant.components.rest.data", owners) == "rest"
    assert domain_of_logger("custom_components.leviton_cloud.api", owners) == "leviton_cloud"
    assert domain_of_logger("decora_wifi.models.residence", owners) == "decora_wifi"
    assert domain_of_logger("PyViCare.x", owners) == ""
    assert domain_of_logger("aiohttp.client", owners) == ""


async def test_a_library_logger_is_counted_against_its_integration(hass: HomeAssistant):
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        coord._error_loggers = {"decora_wifi": "decora_wifi"}
        coord._error_components = len(hass.config.components)
        logging.getLogger("decora_wifi.models").error("session expired")
        coord._errors_tick(time.time())
        row = [r for r in _rows(coord)["integrations"] if r["source"] == "decora_wifi.models"][0]
        assert row["integration"] == "decora_wifi"
    finally:
        await _stop(coord)


async def test_older_than_fourteen_days_is_dropped(hass: HomeAssistant):
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        now = time.time()
        old = str(int((now - 15 * 86400) // 3600) * 3600)
        kept = str(int((now - 13 * 86400) // 3600) * 3600)
        coord.data[DATA_LOGGED_ERRORS] = {
            "since": "2026-11-20T00:00:00+00:00",
            "keys": {"hours": {"0": "rest\terror\trest\t", "1": "vicare\terror\tvicare\t"},
                     "devices": {"0": "d\trest\terror\trest\t"}},
            "hours": {old: {"0": 4, "1": 1}, kept: {"0": 5}},
            "devices": {old: {"0": 4}},
            "uncounted": {old: 2},
        }
        coord.probe_fold(now)
        record = coord.data[DATA_LOGGED_ERRORS]
        assert old not in record["hours"] and kept in record["hours"]
        assert old not in record["devices"] and old not in record["uncounted"]
        # The rows only the dropped hours used go with them.
        assert record["keys"] == {"hours": {"0": "rest\terror\trest\t"}, "devices": {}}
    finally:
        await _stop(coord)


async def test_a_damaged_store_is_read_with_care(hass: HomeAssistant):
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        hour = str(int(time.time() // 3600) * 3600)
        coord.data[DATA_LOGGED_ERRORS] = {
            "since": 5,
            "keys": {"hours": {"0": "a\terror\ta\t", "1": "too\tfew", "x": "a\tb\tc\td", "2": 7},
                     "devices": "broken"},
            "hours": {"abc": {"0": 1}, hour: {"0": 2, "1": 3, "9": 4, "bad": "x", "neg": -1, "flag": True}},
            "devices": [],
            "uncounted": {"1": "lots"},
        }
        found = _rows(coord)
        assert found["integrations"] == [
            {"integration": "a", "level": "error", "source": "a", "exception": "",
             "total": 2, "first": found["integrations"][0]["first"],
             "last": found["integrations"][0]["last"], "by_hour": found["integrations"][0]["by_hour"]}
        ]
        assert found["devices"] == [] and found["uncounted"] == 0
        assert isinstance(found["since"], str)
    finally:
        await _stop(coord)


async def test_the_store_holds_each_row_once(hass: HomeAssistant):
    """An hour holds numbers and counts; each row's words are stored once."""
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        log = logging.getLogger("homeassistant.components.decora_wifi.light")
        for _ in range(5):
            log.error("x")
        coord._errors_tick(time.time())
        record = coord.data[DATA_LOGGED_ERRORS]
        number = [n for n, row in record["keys"]["hours"].items() if row.startswith("decora_wifi\t")]
        assert len(number) == 1
        hour = max(record["hours"], key=int)
        assert record["hours"][hour][number[0]] == 5
        assert all(len(n) < 5 for counts in record["hours"].values() for n in counts)
    finally:
        await _stop(coord)


async def test_new_counts_are_saved_at_most_every_15_minutes_and_at_a_stop(hass: HomeAssistant):
    coord = await setup_coordinator(hass, CHOSEN)
    try:
        now = time.time()
        log = logging.getLogger("homeassistant.components.decora_wifi.light")
        log.error("x")
        coord._errors_tick(now)
        coord._cold_dirty = False
        log.error("x")
        coord._errors_tick(now + 60)
        assert coord._cold_dirty is False and coord._error_unsaved
        coord._errors_tick(now + 901)
        assert coord._cold_dirty is True and not coord._error_unsaved
        coord._cold_dirty = False
        log.error("x")
        coord._errors_tick(now + 960)
        coord._errors_save_at_stop()
        assert coord._cold_dirty is True
    finally:
        await _stop(coord)


async def test_the_counts_survive_a_restart(hass: HomeAssistant):
    entry = await setup_entry(hass, CHOSEN)
    coord = entry.runtime_data
    logging.getLogger("homeassistant.components.decora_wifi.light").error("x")
    coord._errors_tick(time.time())
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    try:
        rows = [r for r in _rows(coord)["integrations"] if r["integration"] == "decora_wifi"]
        assert rows and rows[0]["total"] == 1
        assert len(_counters()) == 1
    finally:
        await _stop(coord)


async def test_unticking_stops_at_once_and_drops_at_the_fold(hass: HomeAssistant):
    entry = await setup_entry(hass, CHOSEN)
    coord = entry.runtime_data
    logging.getLogger("homeassistant.components.decora_wifi.light").error("x")
    coord._errors_tick(time.time())
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_STUDY_HARDWARE: []})
    await hass.async_block_till_done()
    coord = entry.runtime_data
    coord.probe_tick(time.time())
    assert not _counters()
    assert coord._error_counter is None
    assert "logged_errors" not in coord.study_diagnostics
    coord.probe_fold(time.time())
    assert DATA_LOGGED_ERRORS not in coord.data


async def test_an_unload_takes_the_counter_off_the_root_logger(hass: HomeAssistant):
    entry = await setup_entry(hass, CHOSEN)
    assert len(_counters()) == 1
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not _counters()


async def test_a_device_name_is_a_stand_in_when_names_are_not_shared(hass: HomeAssistant):
    from custom_components.device_sentinel.const import CONF_SHARE_NAMES

    _leviton(hass)
    entry = await setup_entry(hass, {**CHOSEN, CONF_SHARE_NAMES: False})
    coord = entry.runtime_data
    try:
        logging.getLogger("homeassistant.helpers.entity").error("Update for %s fails", "light.barn_lights")
        coord._errors_tick(time.time())
        download = await async_get_config_entry_diagnostics(hass, entry)
        rows = _find(download, "logged_errors")["devices"]
        assert rows and rows[0]["name"] != "Barn Lights"
        assert "Barn Lights" not in json.dumps(download, default=str)
    finally:
        await _stop(coord)


async def test_ticking_the_choice_counts_from_that_moment(hass: HomeAssistant):
    """A download straight after the choice is ticked reads counting, with
    its start, before any minute has passed; a download a minute after
    ticking read not counting (rule STACK-23)."""
    entry = await setup_entry(hass, {})
    coord = entry.runtime_data
    try:
        assert coord._error_counter is None
        hass.config_entries.async_update_entry(entry, options={**entry.options, **CHOSEN})
        await hass.async_block_till_done()
        coord = entry.runtime_data
        rows = _rows(coord)
        assert rows["counting"] is True
        assert rows["since"] is not None
        logging.getLogger("homeassistant.components.decora_wifi.light").error("now")
        assert len(coord._error_counter.queue) == 1
    finally:
        await _stop(entry.runtime_data)


def test_an_automation_or_script_keeps_its_kind_but_never_its_name():
    """An automation's or a script's logger ends in the name its owner
    gave it, which reached the download with Share Names off too: the
    source stops at the kind (rule STACK-23)."""
    assert source_of("homeassistant.components.automation.who_is_here") == (
        "homeassistant.components.automation"
    )
    assert source_of(
        "homeassistant.helpers.script.gate_garage_package_guarded_close_cover"
    ) == "homeassistant.helpers.script"
    assert source_of("homeassistant.components.script.bedtime") == (
        "homeassistant.components.script"
    )
    assert source_of("homeassistant.components.automation") == (
        "homeassistant.components.automation"
    )
    # Neighbours with a longer name are not mistaken for them.
    assert source_of("homeassistant.components.automation_tools.x") == (
        "homeassistant.components.automation_tools.x"
    )
    assert source_of("homeassistant.helpers.scripts") == "homeassistant.helpers.scripts"
