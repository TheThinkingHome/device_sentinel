# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_settings_heal.py, Version: 0.33.1 (2026-12-27)

"""Settings saved in a form Device Sentinel never writes, put right at
each start (rule STOR-25).

A list setting saved as one piece of text, as a hand edit of Home
Assistant's file can leave it, was once read four ways: push
targets one letter at a time, excluded devices and integrations and the
label mutes as nothing at all, the global mutes as a mute the dashboard
did not show, and Wi-Fi networks letter by letter. Every list setting is
checked here saved as text and as a list, and must read the same.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import label_registry as lr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel import const
from custom_components.device_sentinel.const import (
    CONF_DASHBOARD_MODE,
    CONF_HIGH_PRIORITY_TARGETS,
    CONF_MUTED_DEVICES,
    CONF_QUIET_ENABLED,
    CONF_RETENTION_DAYS,
    DATA_SYSTEM_EVENTS,
    SYS_DETAIL,
    SYS_KIND,
    SYS_STORAGE_REPAIR,
    TRIM_BACKUP_DIR,
)
from custom_components.device_sentinel.settings_heal import LIST, SETTING_FORMS, heal_settings
from tests.helpers import setup_entry

ROOT = Path(__file__).resolve().parents[1]


def test_every_setting_has_its_form():
    """A setting added later must say what form it is written in, or it
    could never be put right (rule STOR-25)."""
    names = set(re.findall(r'^CONF_[A-Z0-9_]+ = "([^"]+)"', (ROOT / "custom_components/device_sentinel/const.py")
                           .read_text(encoding="utf-8"), re.M))
    assert names == set(SETTING_FORMS)


@pytest.mark.parametrize(
    ("value", "healed", "changed"),
    [
        ("notify.phone", ["notify.phone"], True),
        ("  ", [], True),
        (["notify.phone", "", 7, None], ["notify.phone"], True),
        (None, [], True),
        ({"a": 1}, [], True),
        (["notify.phone", "notify.tablet"], ["notify.phone", "notify.tablet"], False),
        ([], [], False),
    ],
)
def test_a_list_setting(value, healed, changed):
    result, changes = heal_settings({CONF_HIGH_PRIORITY_TARGETS: value})
    assert result == {CONF_HIGH_PRIORITY_TARGETS: healed}
    assert bool(changes) is changed


@pytest.mark.parametrize(
    ("value", "healed"),
    [("30", 30), (" 12.5 ", 12.5), ("thirty", None), (True, None), (float("nan"), None), (None, None)],
)
def test_a_number_saved_in_the_wrong_form(value, healed):
    result, changes = heal_settings({"low_threshold_alkaline": value})
    assert result.get("low_threshold_alkaline") == healed and changes


@pytest.mark.parametrize(
    ("key", "value", "healed"),
    [
        (CONF_RETENTION_DAYS, 1e308, 360),
        (CONF_RETENTION_DAYS, 99999, 360),
        (CONF_RETENTION_DAYS, -1e308, 30),
        (CONF_RETENTION_DAYS, 10**20, 360),
        ("freeze_delta_low", 0.0, 1),
        ("low_threshold_alkaline", 500, 99),
        (CONF_RETENTION_DAYS, "1e308", 360),
    ],
)
def test_a_number_out_of_range_comes_to_the_nearest_end(key, value, healed):
    """No reader checks the range: 1e308 days of history once stopped the
    start (rule STOR-25)."""
    result, changes = heal_settings({key: value})
    assert result[key] == healed
    assert changes and changes[-1].endswith(f"is now {healed}")


def test_a_number_within_range_is_left_as_it_is():
    options = {CONF_RETENTION_DAYS: 30, "freeze_delta_low": 2.5, "wifi_confirm_seconds": 45}
    assert heal_settings(options) == (options, [])


async def test_every_range_is_its_screens_own(hass: HomeAssistant):
    from homeassistant.helpers import selector

    from custom_components.device_sentinel.settings_heal import NUMBER, SETTING_RANGES
    from custom_components.device_sentinel.settings_tab import _end, _fields, _open_screen

    entry = await setup_entry(hass)
    found = {}
    for screen in ("battery", "signal", "freeze", "wifi", "advanced"):
        result = await _open_screen(hass, entry, screen)
        for (_part, name), (_key, field) in _fields(result["data_schema"]).items():
            if isinstance(field, selector.NumberSelector):
                found[name] = (field.config["min"], field.config["max"])
        _end(hass, result["flow_id"])
    # A Confirmation Delay an earlier release allowed is kept as it was
    # saved and read as the least, so no one is told of a repair for it.
    assert found.pop("wifi_confirm_seconds") == (120, 300)
    assert SETTING_RANGES["wifi_confirm_seconds"] == (30, 300)
    assert {key: SETTING_RANGES[key] for key in found} == found
    numbers = {key for key, form in SETTING_FORMS.items() if form == NUMBER}
    # Every number has a range; the one no screen shows is the old single threshold.
    assert set(SETTING_RANGES) == numbers and numbers - set(found) == {"low_threshold", "wifi_confirm_seconds"}


async def test_a_history_of_1e308_days_starts(hass: HomeAssistant):
    entry = await setup_entry(hass, options={CONF_RETENTION_DAYS: 1e308})
    assert entry.state.value == "loaded"
    assert entry.options[CONF_RETENTION_DAYS] == 360


@pytest.mark.parametrize(
    ("value", "healed"),
    [("true", True), ("Off", False), (1, True), (0, False), ("maybe", None), (2, None), ([], None)],
)
def test_a_switch_saved_in_the_wrong_form(value, healed):
    result, changes = heal_settings({CONF_QUIET_ENABLED: value})
    assert result.get(CONF_QUIET_ENABLED) == healed and changes


def test_text_saved_as_anything_else_uses_its_default():
    result, changes = heal_settings({CONF_DASHBOARD_MODE: 5})
    assert CONF_DASHBOARD_MODE not in result and changes == ["dashboard_mode could not be read as text and now uses its default"]


def test_a_setting_this_release_does_not_know_is_left_as_it_is():
    assert heal_settings({"some_later_setting": "x", CONF_MUTED_DEVICES: []}) == (
        {"some_later_setting": "x", CONF_MUTED_DEVICES: []}, [])


async def test_a_start_puts_it_right_keeps_a_copy_and_tells_it(hass: HomeAssistant):
    """Copied to trim_backups as found, put right, and told once in the
    events log; a second start writes nothing (rule STOR-25)."""
    entry = await setup_entry(hass, options={CONF_HIGH_PRIORITY_TARGETS: "notify.phone", CONF_RETENTION_DAYS: 90})
    assert entry.options[CONF_HIGH_PRIORITY_TARGETS] == ["notify.phone"]
    assert entry.options[CONF_RETENTION_DAYS] == 90
    folder = hass.config.path(TRIM_BACKUP_DIR)
    copies = sorted(name for name in os.listdir(folder) if name.endswith(".settings.json"))
    assert len(copies) == 1
    with open(os.path.join(folder, copies[0]), encoding="utf-8") as handle:
        assert json.load(handle)[CONF_HIGH_PRIORITY_TARGETS] == "notify.phone"
    coord = entry.runtime_data
    told = [row for row in coord.data[DATA_SYSTEM_EVENTS] if row.get(SYS_KIND) == SYS_STORAGE_REPAIR]
    assert len(told) == 1 and "high_priority_targets was saved as text and is now a list" in told[0][SYS_DETAIL]
    assert "kept in trim_backups" in told[0][SYS_DETAIL]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert sorted(name for name in os.listdir(folder) if name.endswith(".settings.json")) == copies


async def test_without_a_copy_nothing_is_changed(hass: HomeAssistant, monkeypatch):
    import custom_components.device_sentinel as integration

    def refuse(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(integration, "keep_settings_as_found", refuse)
    entry = await setup_entry(hass, options={CONF_HIGH_PRIORITY_TARGETS: "notify.phone"})
    assert entry.options[CONF_HIGH_PRIORITY_TARGETS] == "notify.phone"


LIST_SETTINGS = sorted(key for key, form in SETTING_FORMS.items() if form == LIST and key not in (
    # Written by the settings screens alone, as their own records of
    # which integrations were ticked.
    const.CONF_CACHED_INTEGRATIONS, const.CONF_CACHED_ADDED, const.CONF_CACHED_REMOVED,
))


@pytest.mark.parametrize("key", LIST_SETTINGS)
async def test_a_list_setting_saved_as_text_reads_as_the_list(hass: HomeAssistant, key):
    """Each list setting saved as text is put right at the start, so it
    reads as the same setting saved as a list everywhere it is read, and
    every settings screen opens (rule STOR-25)."""
    from custom_components.device_sentinel.study import studied_domains

    source = MockConfigEntry(domain="zha", title="ZHA")
    source.add_to_hass(hass)
    label = lr.async_get(hass).async_create("Outdoor")
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("zha", "door")}, name="Door Front",
    )
    dr.async_get(hass).async_update_device(device.id, labels={label.label_id})
    from custom_components.device_sentinel.study import STUDIABLE

    pick = {"devices": device.id, "integrations": "zha", "labels": label.label_id,
            "wifi": "Home", "study": next(iter(STUDIABLE.values())), "targets": "notify.phone",
            "internet": "sensor.router_internet_status"}
    real = next(value for part, value in pick.items() if part in key)
    entry = await setup_entry(hass, options={key: real})
    coord = entry.runtime_data
    await hass.async_block_till_done()
    assert entry.options[key] == [real]
    for step in (await hass.config_entries.options.async_init(entry.entry_id)).get("menu_options") or []:
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        shown = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": step})
        assert shown["type"] in ("form", "menu"), (step, shown)
        hass.config_entries.options.async_abort(flow["flow_id"])
    kind = key.split("_")[0]
    if key in (const.CONF_EXCLUDED_DEVICES, const.CONF_EXCLUDED_INTEGRATIONS):
        assert device.id not in coord._watched
    elif key in (const.CONF_TRIM_DEVICES, const.CONF_TRIM_INTEGRATIONS):
        pass  # a pick to delete history at midnight, read only then
    elif key in (const.CONF_HIGH_PRIORITY_TARGETS, const.CONF_NORMAL_PRIORITY_TARGETS):
        assert coord._push_targets() == ["notify.phone"]
    elif key == const.CONF_BRIEF_TARGETS:
        assert coord._brief_targets_stored() == ["notify.phone"]
    elif key == const.CONF_WIFI_NETWORKS:
        assert coord.wifi_networks() == ["Home"] if callable(coord.wifi_networks) else coord.wifi_networks == ["Home"]
    elif key == const.CONF_INTERNET_SENSORS:
        assert coord.internet_sensors == [real]
    elif key == const.CONF_STUDY_HARDWARE:
        # A house that never set Enable Extended Diagnostics is on when a
        # box is ticked, so the two studies the switch runs come too.
        assert studied_domains(entry.options) == {next(iter(STUDIABLE)), "problem_polling", "logged_errors"}
    elif kind == "muted":
        assert device.id in coord._muted_devices
    else:
        reader = {"freeze": "_freeze_muted", "unavailable": "_unavailable_muted",
                  "battery": "_battery_muted", "signal": "_signal_muted"}[kind]
        assert getattr(coord, reader)(device.id), key
