# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_matter_power.py, Version: 0.30.17 (2026-12-01)

"""The battery a Matter device reports fills its Power row (rule DEV-06).

Below the owner's answer and Battery Notes' library: by
its common designation, its IEC or ANSI designation, or its replacement
words when those are a designation alone. A count of 0, or none, is 1. A
sentence fills nothing, and neither does a device that reports no
battery. The cases are a tester's devices.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.matter_power import reported_battery

from tests.helpers import setup_coordinator

FABRIC = "00000000000000AB"


def _node(attributes):
    return SimpleNamespace(node_data=SimpleNamespace(attributes=attributes))


# IKEA sensors: replaceable, "AAA" in words and designation 1.
IKEA = {"0/47/65532": 10, "0/47/19": "AAA", "0/47/20": 1}
# A HEIMAN smoke sensor: "CR123A" in words, no designation, no count.
HEIMAN = {"1/47/65532": 10, "1/47/19": "CR123A"}
# A sensor whose words are a sentence.
SENTENCE = {"1/47/65532": 10, "1/47/19": "Remove the back cover and replace the battery."}


@pytest.mark.parametrize(("attributes", "found"), [
    (IKEA, ("AAA", 1)),
    ({**IKEA, "0/47/25": 2}, ("AAA", 2)),
    (HEIMAN, ("CR123A", 1)),
    ({**HEIMAN, "1/47/25": 0}, ("CR123A", 1)),
    ({**HEIMAN, "1/47/25": 99}, ("CR123A", 1)),
    (SENTENCE, None),
    ({"1/47/65532": 10}, None),
    ({"1/47/65532": 1, "1/47/19": "AAA"}, None),
    ({"1/47/65532": 10, "1/47/22": "lr03"}, ("LR03", 1)),
    ({"1/47/65532": 10, "1/47/21": "24A", "1/47/20": 0}, ("24A", 1)),
    ({"1/47/65532": 10, "1/47/20": 29, "1/47/19": "AAA"}, ("CR123A", 1)),
    ({"1/47/65532": True, "1/47/19": "AAA"}, None),
    ({"1/47/65532": 10, "1/47/19": "3 V"}, None),
    ({}, None),
])
def test_what_the_device_names(attributes, found):
    assert reported_battery(_node(attributes)) == found


def test_an_odd_node_names_nothing():
    assert reported_battery(SimpleNamespace()) is None
    assert reported_battery(None) is None
    assert reported_battery(_node({"1/47/65532": 10, "1/47/20": True, "1/47/19": ["AAA"]})) is None


class _Client:
    def __init__(self, nodes):
        self.nodes = nodes

    def get_node(self, number):
        if number == 99:
            raise RuntimeError("gone")
        return self.nodes.get(number)


def _house(hass: HomeAssistant, nodes) -> dict[int, str]:
    entry = MockConfigEntry(domain="matter", title="Matter")
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    entry.runtime_data = SimpleNamespace(adapter=SimpleNamespace(matter_client=_Client(nodes)))
    registry = dr.async_get(hass)
    return {
        number: registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("matter", f"deviceid_{FABRIC}-{number:016X}-MatterNodeDevice")},
            manufacturer="HEIMAN", model=f"Model {number}", name=f"Node {number}",
        ).id
        for number in (5, 6, 7, 99)
    }


async def test_it_fills_the_power_row_below_the_owner(hass: HomeAssistant):
    devices = _house(hass, {5: _node(HEIMAN), 6: _node(SENTENCE), 7: _node({})})
    coord = await setup_coordinator(hass)
    power = coord.power_of(devices[5])
    assert power["source"] == "reported" and power["type"] == "CR123A" and power["quantity"] == 1
    assert power["words"] == "CR123A" and power["reported_by"] == "Matter"
    # A lithium cell's line and voltage rules read it as they read the library.
    assert coord.battery_group_of(devices[5]) == "lithium" and coord.coin_cell(devices[5])
    assert coord.power_of(devices[6]) is None and coord.power_of(devices[7]) is None
    assert coord.power_of(devices[99]) is None, "a node the client cannot give is passed over"
    coord.page_set_power(devices[5], "AA", 2)
    assert coord.power_of(devices[5])["source"] == "owner", "the owner's answer comes first"


async def test_the_library_comes_before_the_device(hass: HomeAssistant, monkeypatch):
    devices = _house(hass, {5: _node(IKEA)})
    coord = await setup_coordinator(hass)
    said = SimpleNamespace(words="2× AAA", battery_type="AAA", quantity=2)
    monkeypatch.setattr(type(coord), "power_library_answer", lambda self, device_id: said)
    power = coord.power_of(devices[5])
    assert power["source"] == "library" and power["quantity"] == 2
