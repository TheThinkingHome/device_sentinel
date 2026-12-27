# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_firmware_lines.py, Version: 0.33.0 (2026-12-27)

"""The updates a device's page draws on its graphs (rule DEV-15): its
own, its coordinator's or hub's, and Zigbee2MQTT's.

tools/panel_checks/check_firmware_lines.js proves the drawing.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    BRIDGE_SEEN_FIRMWARES,
    BRIDGE_SEEN_VERSION,
    BRIDGE_SEEN_VERSION_SINCE,
    BRIDGE_SEEN_VERSIONS,
    DATA_BRIDGE_SEEN,
    DATA_DEVICES,
    DEV_FIRMWARE_HISTORY,
)
from custom_components.device_sentinel.firmware_lines import changed_parts

from tests.helpers import register_device, setup_coordinator


def _ago(days: float) -> float:
    return dt_util.utcnow().timestamp() - days * 86400.0


async def _house(hass: HomeAssistant, monkeypatch, key="z2m"):
    """A plug on a network whose coordinator is a device of its own."""
    plug, _ = register_device(hass, "plug", name="Hall Plug")
    stick, _ = register_device(hass, "stick", name="SLZB-06M")
    coord = await setup_coordinator(hass)
    monkeypatch.setattr(coord, "device_networks", lambda device_id: [key] if device_id == plug.id else [])
    monkeypatch.setattr(coord, "_network_hardware", lambda _key: [
        {"label": "Device", "value": "SLZB-06M", "device_id": stick.id},
        {"label": "Firmware", "value": "8.0.2 [GA]", "device_id": None},
    ])
    return coord, plug.id, stick.id


def _shown(coord, device_id):
    return [(row["own"], row["name"], row["from"], row["to"]) for row in coord.dashboard_device(device_id)["updates"]]


async def test_its_own_and_its_networks_updates_oldest_first(hass: HomeAssistant, monkeypatch):
    coord, plug, stick = await _house(hass, monkeypatch)
    records = coord.data[DATA_DEVICES]
    records[plug][DEV_FIRMWARE_HISTORY] = [["1.0", _ago(90)], ["1.1", _ago(20)]]
    records[stick][DEV_FIRMWARE_HISTORY] = [
        ["core: v3.4.6 / zigbee: 20250220", _ago(60)],
        ["core: v3.4.7 / zigbee: 20250220", _ago(26)],
        ["core: v3.4.7 / zigbee: 20261208", _ago(19)],
    ]
    coord.data[DATA_BRIDGE_SEEN]["z2m"] = {BRIDGE_SEEN_VERSIONS: [["2.14.3", _ago(40)], ["2.14.4", _ago(25)]]}
    assert _shown(coord, plug) == [
        (False, "SLZB-06M", "core v3.4.6", "core v3.4.7"),
        (False, "Zigbee2MQTT", "2.14.3", "2.14.4"),
        (True, None, "1.0", "1.1"),
        (False, "SLZB-06M", "zigbee 20250220", "zigbee 20261208"),
    ]
    row = coord.dashboard_device(plug)["updates"][2]
    assert row["day"] == (dt_util.now() - timedelta(days=20)).date().isoformat() and "when" not in row
    # The coordinator's own page has them as its own.
    assert [row[0] for row in _shown(coord, stick)] == [True, True]


async def test_one_update_read_two_ways_is_one_line(hass: HomeAssistant, monkeypatch):
    """The coordinator's integration and Zigbee2MQTT both name it."""
    coord, plug, stick = await _house(hass, monkeypatch)
    coord.data[DATA_DEVICES][stick][DEV_FIRMWARE_HISTORY] = [["7.4", _ago(60)], ["8.0", _ago(10)]]
    coord.data[DATA_BRIDGE_SEEN]["z2m"] = {
        BRIDGE_SEEN_FIRMWARES: [["7.4.1 [GA]", _ago(60)], ["8.0.2 [GA]", _ago(9.9)], ["8.1.0 [GA]", _ago(3)]]}
    assert _shown(coord, plug) == [
        (False, "SLZB-06M", "7.4", "8.0"), (False, "Coordinator", "8.0.2 [GA]", "8.1.0 [GA]")]


async def test_the_bridge_keeps_each_version_it_gives(hass: HomeAssistant, freezer):
    coord = await setup_coordinator(hass)
    for version in ("2.14.3", "2.14.3", "2.14.4", "2.14.4"):
        coord._record_bridge_version("z2m", version)
        coord._record_bridge_firmware("z2m", f"fw {version}")
        freezer.tick(3600)
    entry = coord.data[DATA_BRIDGE_SEEN]["z2m"]
    assert [text for text, _ in entry[BRIDGE_SEEN_VERSIONS]] == ["2.14.3", "2.14.4"]
    assert [text for text, _ in entry[BRIDGE_SEEN_FIRMWARES]] == ["fw 2.14.3", "fw 2.14.4"]
    # What the battery rule reads is as it was (rule BAT-06).
    assert entry[BRIDGE_SEEN_VERSION] == "2.14.4" and entry[BRIDGE_SEEN_VERSION_SINCE]


@pytest.mark.parametrize("since, given, steps", [
    (None, "2.14.4", []),
    (None, "2.15.0", [("2.14.4", "2.15.0")]),
    (12.0, "2.14.4", [(None, "2.14.4")]),
    (12.0, "2.15.0", [(None, "2.14.4"), ("2.14.4", "2.15.0")]),
])
async def test_what_an_older_release_kept_is_carried_on(hass: HomeAssistant, monkeypatch, since, given, steps):
    coord, plug, _stick = await _house(hass, monkeypatch)
    entry = {BRIDGE_SEEN_VERSION: "2.14.4"}
    if since:
        entry[BRIDGE_SEEN_VERSION_SINCE] = _ago(since)
    coord.data[DATA_BRIDGE_SEEN]["z2m"] = entry
    coord._record_bridge_version("z2m", given)
    assert [(was, now) for _own, _name, was, now in _shown(coord, plug)] == steps


async def test_versions_older_than_the_history_kept_are_dropped(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    keep = coord.retention_days
    coord.data[DATA_BRIDGE_SEEN]["z2m"] = {
        BRIDGE_SEEN_VERSIONS: [["1", _ago(keep + 90)], ["2", _ago(keep + 60)], ["3", _ago(keep + 30)], ["4", _ago(5)]]}
    coord._record_bridge_version("z2m", "5")
    assert [text for text, _ in coord.data[DATA_BRIDGE_SEEN]["z2m"][BRIDGE_SEEN_VERSIONS]] == ["3", "4", "5"]


@pytest.mark.parametrize("before, after, said", [
    ("core: v1 / zigbee: 1", "core: v1 / zigbee: 2", ("zigbee 1", "zigbee 2")),
    ("core: v1 / zigbee: 1", "core: v2 / zigbee: 2", ("core v1, zigbee 1", "core v2, zigbee 2")),
    ("zigbee: 1 / core: v1", "core: v1 / zigbee: 1", ("zigbee: 1 / core: v1", "core: v1 / zigbee: 1")),
    ("core: v1 / zigbee: 1", "core: v1 / zigbee: 1 / thread: 5", (None, "thread 5")),
    ("1.02.05 (ESPHome 2025.9.0)", "1.02.06 (ESPHome 2025.9.0)",
     ("1.02.05 (ESPHome 2025.9.0)", "1.02.06 (ESPHome 2025.9.0)")),
    ("20230913-111730/v1.14.0", "1.0 / 2.0", ("20230913-111730/v1.14.0", "1.0 / 2.0")),
    (None, "core: v1 / zigbee: 1", (None, "core: v1 / zigbee: 1")),
])
def test_only_the_part_that_changed_is_named(before, after, said):
    assert changed_parts(before, after) == said


@pytest.mark.parametrize("history", [
    None, "x", 5, {}, [None], [[]], [["1.0"]], [[None, None]], [["1.0", None], ["1.1", None]],
    [["1.0", 1.0], ["1.1", float("nan")]], [["1.0", True], ["1.1", True]], [[1, 2], [3, 4]],
    [["1.0", 1.7e9], ["1.1", 9e15]], [["", 1.7e9], ["  ", 1.7e9]],
])
async def test_a_damaged_history_draws_nothing_and_breaks_nothing(hass: HomeAssistant, monkeypatch, history):
    coord, plug, stick = await _house(hass, monkeypatch)
    coord.data[DATA_DEVICES][plug][DEV_FIRMWARE_HISTORY] = history
    coord.data[DATA_DEVICES][stick][DEV_FIRMWARE_HISTORY] = history
    coord.data[DATA_BRIDGE_SEEN]["z2m"] = {BRIDGE_SEEN_VERSIONS: history, BRIDGE_SEEN_FIRMWARES: history}
    assert coord.device_updates_seen(plug, coord.data[DATA_DEVICES][plug]) == []
    coord._record_bridge_version("z2m", "2.0")
    coord._record_bridge_firmware("z2m", "8.0")
    assert coord.data[DATA_BRIDGE_SEEN]["z2m"][BRIDGE_SEEN_VERSIONS][-1][0] == "2.0"
