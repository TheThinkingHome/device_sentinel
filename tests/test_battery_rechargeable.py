# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_rechargeable.py, Version: 0.31.8 (2026-12-13)

"""A charge is not a question (rule BAT-07).

A device whose power answer is Rechargeable, or whose battery type is
in the rechargeable group, records each detected charge with its day
and asks nobody: no Confirm Battery Charge card and no Brief line. A
replaceable battery still waits for a person.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import DEV_LOGNORMAL_DAYS

from tests.test_battery_last_replaced import _card, _fold, _house, _rise_day, _start


async def _charged(hass: HomeAssistant, battery_type: str, quantity: int = 1):
    """Set the battery first, then four days falling and a charge."""
    entry, coord, device, record = await _house(hass, "Bedroom Blind")
    coord.page_set_power(device.id, battery_type, quantity)
    record[DEV_LOGNORMAL_DAYS] = 33
    _fold(coord, record, device.id, [40, 39, 38, 37, 100, 100], _start())
    return entry, coord, device, record


def _brief(coord) -> str:
    return "\n".join(coord._recommendations_section())


async def test_a_charge_is_recorded_and_asks_nothing(hass: HomeAssistant):
    _entry, coord, device, _record = await _charged(hass, "Rechargeable")
    view = coord.battery_replacement_view(device.id)
    assert view["day"] == _rise_day() and view["how"] == "detected"
    assert view["waiting"] is False
    assert view["words"]["row"] == "Battery last charged"
    assert _card(coord) is None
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
    _fold(coord, record, device.id, [40, 39, 38, 37, 100, 100], _start())
    assert coord.battery_replacement_view(device.id)["waiting"] is False
    assert coord.battery_words(device.id)["row"] == "Battery last charged"
    assert _card(coord) is None


async def test_the_library_type_counts_too(hass: HomeAssistant, monkeypatch):
    """The battery type from the Battery Notes library, with no answer of
    the person's own."""
    entry, coord, device, record = await _house(hass, "Bedroom Blind")
    monkeypatch.setattr(coord, "power_of", lambda device_id, covers=False: {
        "kind": "battery", "type": "LIR2450", "quantity": 1, "source": "library", "words": "1× LIR2450"})
    record[DEV_LOGNORMAL_DAYS] = 33
    _fold(coord, record, device.id, [40, 39, 38, 37, 100, 100], _start())
    assert coord.battery_replacement_view(device.id)["waiting"] is False
    assert _card(coord) is None


async def test_a_replaceable_battery_still_asks(hass: HomeAssistant):
    _entry, coord, device, _record = await _charged(hass, "AAA", 2)
    assert coord.battery_replacement_view(device.id)["waiting"] is True
    card = _card(coord)
    assert card is not None and card["title"] == "Confirm Battery Replacement"


async def test_a_charge_waiting_from_before_stops_asking(hass: HomeAssistant):
    """A detection that waited before the device was set Rechargeable, or
    before this release, asks no more, and is stored so at the next
    settling."""
    _entry, coord, device, _record = await _charged(hass, "AAA", 2)
    assert _card(coord) is not None
    coord.page_set_power(device.id, "Rechargeable", 1)
    assert _card(coord) is None
    assert coord.battery_replacement_view(device.id)["waiting"] is False
    coord._settle_battery_entries()
    assert coord._battery_answers()[device.id]["waiting"] is False
    assert coord._battery_answers()[device.id]["day"] == _rise_day()


async def test_the_pencil_still_sets_the_day(hass: HomeAssistant):
    _entry, coord, device, _record = await _charged(hass, "Rechargeable")
    given = (dt_util.now().date() - timedelta(days=3)).isoformat()
    coord.battery_answer(device.id, "date", given)
    view = coord.battery_replacement_view(device.id)
    assert view["day"] == given and view["how"] == "entered" and view["waiting"] is False
