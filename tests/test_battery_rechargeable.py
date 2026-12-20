# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_rechargeable.py, Version: 0.32.4 (2026-12-20)

"""A charge, counted at a quarter of the room (rules BAT-06, BAT-07).

A device whose power answer is Rechargeable, or whose battery type is in
the rechargeable group, counts a charge when its high and its low both
climb a quarter of the room left to 100 over the week before, so a partial
charge is seen. Under 85% it asks nobody; from 85% up it is asked "Was
This Battery Charged?". Its row reads "Battery last charged".
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import DEV_BATTERY_REPLACED_AT, DEV_BATTERY_RISE, DEV_LOGNORMAL_DAYS

from tests.test_battery_last_replaced import _cards, _fold, _house, _rise_day, _start


async def _charged(hass: HomeAssistant, battery_type: str, quantity: int = 1):
    """Set the battery first, then four days falling and a charge."""
    entry, coord, device, record = await _house(hass, "Bedroom Blind")
    coord.page_set_power(device.id, battery_type, quantity)
    record[DEV_LOGNORMAL_DAYS] = 33
    _fold(coord, record, device.id, [40, 39, 38, 37, 100, 100, 100], _start())
    return entry, coord, device, record


def _brief(coord) -> str:
    return "\n".join(coord._recommendations_section())


async def test_a_charge_is_recorded_and_asks_nothing(hass: HomeAssistant):
    _entry, coord, device, _record = await _charged(hass, "Rechargeable")
    view = coord.battery_replacement_view(device.id)
    assert view["day"] == _rise_day() and view["how"] == "detected"
    assert view["words"]["row"] == "Battery last charged"
    assert "battery_confirm" not in _cards(coord)
    assert "Bedroom Blind" not in _brief(coord)
    assert coord._battery_answers()[device.id]["waiting"] is False


@pytest.mark.parametrize("battery_type", ["18650", "LIR2032", "NiMH"])
async def test_a_rechargeable_battery_type_counts_too(hass: HomeAssistant, monkeypatch, battery_type: str):
    """An 18650, an LIR cell or NiMH is in the rechargeable group, as its
    20% low line already says (rule BAT-03)."""
    _entry, coord, device, record = await _house(hass, "Bedroom Blind")
    monkeypatch.setattr(coord, "power_of", lambda device_id, covers=False: {
        "kind": "battery", "type": battery_type, "quantity": 1, "source": "owner", "words": battery_type})
    record[DEV_LOGNORMAL_DAYS] = 33
    _fold(coord, record, device.id, [40, 39, 38, 37, 100, 100, 100], _start())
    assert record[DEV_BATTERY_REPLACED_AT] is not None
    assert coord.battery_words(device.id)["row"] == "Battery last charged"


async def test_the_library_type_counts_too(hass: HomeAssistant, monkeypatch):
    """The battery type from the Battery Notes library, with no answer of
    the person's own."""
    entry, coord, device, record = await _house(hass, "Bedroom Blind")
    monkeypatch.setattr(coord, "power_of", lambda device_id, covers=False: {
        "kind": "battery", "type": "LIR2450", "quantity": 1, "source": "library", "words": "1× LIR2450"})
    record[DEV_LOGNORMAL_DAYS] = 33
    _fold(coord, record, device.id, [40, 39, 38, 37, 47, 61, 62, 61], _start())
    # 37 to 61 on the next whole day: 24 points, over a quarter (15.75).
    assert record[DEV_BATTERY_REPLACED_AT] is not None


async def test_a_partial_charge_counts_on_a_rechargeable_and_not_on_a_replaceable(hass: HomeAssistant):
    """30% to 50%: a quarter of the room is 17.5, half is 35."""
    for battery_type, counted in (("Rechargeable", True), ("AAA", False)):
        _entry, coord, device, record = await _house(hass, f"Blind {battery_type}", uid=f"blind-{battery_type}")
        coord.page_set_power(device.id, battery_type, 1)
        _fold(coord, record, device.id, [30, 30, 30, 30, 30, 50, 50, 50, 50], _start())
        assert (record[DEV_BATTERY_REPLACED_AT] is not None) is counted, battery_type
        assert record[DEV_BATTERY_RISE] is None
        await hass.config_entries.async_unload(_entry.entry_id)
        await hass.async_block_till_done()


async def test_a_replaceable_battery_counts_without_asking_too(hass: HomeAssistant):
    _entry, coord, device, _record = await _charged(hass, "AAA", 2)
    view = coord.battery_replacement_view(device.id)
    assert view["how"] == "detected" and view["words"]["row"] == "Battery last replaced"
    assert "battery_confirm" not in _cards(coord)


async def test_the_pencil_still_sets_the_day(hass: HomeAssistant):
    _entry, coord, device, _record = await _charged(hass, "Rechargeable")
    given = (dt_util.now().date() - timedelta(days=3)).isoformat()
    coord.battery_answer(device.id, "date", given)
    view = coord.battery_replacement_view(device.id)
    assert view["day"] == given and view["how"] == "entered"
