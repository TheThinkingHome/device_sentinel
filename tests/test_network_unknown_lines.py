# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_unknown_lines.py, Version: 0.33.14 (2026-12-31)

"""The words of a Zigbee2MQTT error Device Sentinel does not know: one
example of each kind, with what can be private taken out (rule STACK-26)."""

from __future__ import annotations

import json
import time

import pytest
from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.const import CONF_EXTENDED_DIAGNOSTICS, CONF_SHARE_NAMES, DATA_NETWORK_STUDY, NETWORK_STUDY_KINDS
from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics
from custom_components.device_sentinel.network_unknown import clean_lines, keep_line, kind_of, line_said, without_secrets

from .response_house import response_house
from .test_network_health_study import STUDY, _house, _log

KEY_ERROR = "z2m: Exception while calling fromZigbee converter: Key '64' for device 'Hall Light' not found"
HALL = "0x00158d0000000bb1"
NAMES = {"Hall Light": HALL, "Hall Light 2": "0x00158d0000000bb2", "TV": "0x00158d0000000bb3", "Küche (oben)": "0x00158d0000000bb4", "a.b*c": "0x00158d0000000bb5"}


@pytest.mark.parametrize(("line", "kept"), [
    ("z2m: Key '64' is not known", "Key '64' is not known"),
    ("zh:ember:uart: Error at 'Hall Light 2'", "Error at '⟨0x00158d0000000bb2⟩'"),
    ("Topic zigbee2mqtt/TV/set was TV", "Topic zigbee2mqtt/⟨0x00158d0000000bb3⟩/set was TV"),
    ("Küche (oben) failed, a.b*c too, axbxc not", "⟨0x00158d0000000bb4⟩ failed, ⟨0x00158d0000000bb5⟩ too, axbxc not"),
    ("Invalid message '{\"pin_code\": \"4711\", \"user\": 1}' received", "Invalid message '{...}' received"),
    ("Unfinished {\"a\": {\"b\": 1", "Unfinished {...}"),
    ("Cannot reach mqtt://james:hunter2@192.168.68.51:1883 now", "Cannot reach [address] now"),
    ("password: hunter2 was refused", "password: [hidden] was refused"),
    ("password 'hunter2' of user 'james'", "password [hidden] of user [hidden]"),
    ("Invalid value '4711' for pin_code", "Invalid value '[hidden]' for pin_code"),
    ("auth token = 'abc def' refused", "auth token = [hidden] refused"),
    ("wrong network_key [1, 3, 5, 7, 9, 11, 13, 15, 0, 2, 4, 6, 8, 10, 12, 13]", "wrong network_key [hidden]"),
    ("got 01 03 05 07 09 0B 0D 0F 00 02", "got [hidden]"),
    ("got <Buffer 01 03 05 07 09 0b 0d 0f 00 02>", "got [hidden]"),
    ("key 01030507090b0d0f00020406080a0c0d", "key [hidden]"),
    ("device 0x00158d0000000bb1 and 0x00158d00000fffff", "device ⟨0x00158d0000000bb1⟩ and [address]"),
    ("at 192.168.1.20:6638 and fe80::1:2:3 and AA:BB:CC:DD:EE:FF", "at [address]:6638 and [address] and [address]"),
    ("getaddrinfo ENOTFOUND myhouse.duckdns.org", "getaddrinfo ENOTFOUND [address]"),
    ("mail me@example.com", "mail [address]"),
    ("Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9", "Bearer [hidden]"),
    ("at 12:30:45 in index.js:120:5, version 2.14.4", "at 12:30:45 in index.js:120:5, version 2.14.4"),
    ("Error: x\n    at Hall.run (/app/a.js:1:2)", "Error: x"),
    ("⟨0x1⟩ forged", "(0x1) forged"),
    ("", ""),
])
def test_what_can_be_private_is_taken_out(line, kept):
    found = without_secrets(line, NAMES)
    assert found == kept or " ".join(found.split()) == kept


def test_a_long_line_is_cut_and_never_through_a_device():
    line = without_secrets("x" * 9 + " " + "word " * 45 + "'Hall Light' and more and more", NAMES)
    assert len(line) < 300 and line.endswith("...") and line.count("⟨") == line.count("⟩")


@pytest.mark.parametrize("line", ["a" * 900, "'" * 900, "{" * 900, "0 " * 450, "a.b" * 300, ":" * 900, "-_" * 450, "password" * 110, "user:" * 180, "\"a " * 300, "⟨" * 900])
def test_no_line_takes_long_to_read(line):
    names = {f"Device {n} {'x' * 20}": f"0x{n:016x}" for n in range(500)}
    without_secrets("warm", names)
    began = time.perf_counter()
    for _ in range(20):
        line_said(without_secrets(line, names), str, False)
    assert time.perf_counter() - began < 1.0


def test_the_same_error_with_another_number_or_device_is_the_same_kind():
    rows: list = []
    for number, name in ((64, "Hall Light"), (65, "TV"), (64, "Hall Light")):
        keep_line(rows, "error", "z2m", without_secrets(f"z2m: Key '{number}' for '{name}' not found", NAMES), 1_798_000_000 + number, 40)
    assert [(row[3], row[4], row[5], row[6]) for row in rows] == [
        ("Key '64' for '⟨0x00158d0000000bb1⟩' not found", 3, 1_798_000_064, 1_798_000_064)]
    assert kind_of("Key '64'") == kind_of("Key '7'")


def test_with_every_place_taken_the_one_longest_unseen_goes():
    rows: list = []
    for at in range(45):
        keep_line(rows, "error", "z2m", f"kind {'abcdefghij'[at // 10]}{'abcdefghij'[at % 10]}", 1_798_000_000 + at, 40)
    assert len(rows) == 40 and rows[0][3] == "kind af" and rows[-1][3] == "kind ee"


@pytest.mark.parametrize("raw", [None, "x", [1], [["a"] * 7], [["error", "z2m", "k", "l", 0, 1_798_000_000, 1_798_000_000]],
                                 [["error", "z2m", "k", "l", 1, 5, 5]], [["error", "z2m", "k", "l", True, 1_798_000_000, 1_798_000_000]]])
def test_a_damaged_line_is_left_out(raw):
    assert clean_lines(raw, 40, lambda at: at > 1_000_000_000) == []


@pytest.mark.parametrize("expected_lingering_timers", [True])
@pytest.mark.parametrize("names", [True, False])
async def test_the_download_has_an_example_of_each_unknown_error(hass: HomeAssistant, mqtt_mock, freezer, names):
    house = await _house(hass, freezer, {**STUDY, CONF_SHARE_NAMES: names})
    for _ in range(3):
        _log(hass, KEY_ERROR)
    _log(hass, "zh:zstack:znp: Cannot read 'Old Group' of undefined (reading 'x9')", "error")
    _log(hass, "z2m: Something else entirely", "warning")
    _log(hass, "z2m: Device 'Hall Light' left the network", "warning")
    _log(hass, "z2m: An ordinary line that is not known", "info")
    await hass.async_block_till_done()
    whole = await async_get_config_entry_diagnostics(hass, house.coord.entry)
    part = whole["data"]["classification"]["study"]["network_health"]["networks"]["z2m"] if "data" in whole else None
    part = part or _find(whole, "networks")["z2m"]
    lines = {row["said"]: row for row in part["unknown_lines"]}
    said = "Exception while calling fromZigbee converter: Key '64' for device '%s' not found" % ("Hall Light" if names else "[device]")
    assert (lines[said]["times"], lines[said]["level"], lines[said]["from"]) == (3, "error", "z2m")
    assert [row["name"] for row in lines[said]["devices"]] == ["Hall Light"] if names else lines[said]["devices"][0]["name"].startswith("Device ")
    other = "Cannot read 'Old Group' of undefined (reading 'x9')" if names else "Cannot read '[name]' of undefined (reading '[name]')"
    assert set(lines) == {said, other, "Something else entirely"}
    assert part["other_lines"] == {"error z2m": 3, "warning z2m": 1}
    text = json.dumps(part)
    assert HALL not in text and "0x0000" not in text and (names or "Hall Light" not in text)


@pytest.mark.parametrize("expected_lingering_timers", [True])
@pytest.mark.parametrize(("options", "kept"), [
    (STUDY, True), ({**STUDY, "study_hardware": ["Z-Wave"]}, True), ({**STUDY, "measure_network_health": False}, False), ({}, False), ({**STUDY, CONF_EXTENDED_DIAGNOSTICS: False}, False)])
async def test_nothing_is_kept_unless_extended_diagnostics_is_on(hass: HomeAssistant, mqtt_mock, options, kept):
    """The words are for the download alone (rule STACK-26)."""
    house = await response_house(hass, options)
    await house.coord._on_render_tick(None)
    await hass.async_block_till_done()
    _log(hass, KEY_ERROR)
    await hass.async_block_till_done()
    assert ("Exception" in json.dumps(house.coord.data.get(DATA_NETWORK_STUDY) or {})) is kept


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_a_flood_of_kinds_is_held_and_an_old_one_goes(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    for first in "abcdefgh":
        for second in "abcdefghij":
            _log(hass, f"z2m: Trouble {first}{second}")
    await hass.async_block_till_done()
    rows = house.coord.data[DATA_NETWORK_STUDY]["z2m"]["unknown"]
    assert len(rows) == NETWORK_STUDY_KINDS
    freezer.tick(15 * 86400)
    house.coord.netstudy_fold()
    assert house.coord.data[DATA_NETWORK_STUDY]["z2m"]["unknown"] == []


def _find(payload, key):
    if isinstance(payload, dict):
        if key in payload and isinstance(payload[key], dict) and "z2m" in payload[key]:
            return payload[key]
        for each in payload.values():
            if (found := _find(each, key)) is not None:
                return found
    return None
