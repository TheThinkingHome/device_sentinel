# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_added_later.py, Version: 0.31.5 (2026-12-11)

"""A battery reading added to a device already watched (rule BAT-03).

A re-pair or a firmware update can give a running device a battery
sensor. Its level is judged from what it reads when it is chosen, and
its first value is its level, never left until the level next changes,
which for a battery can be days.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.device_sentinel.const import CONF_HIGH_PRIORITY_TARGETS, DATA_DEVICES, DEV_BATTERY_VALUE

from .helpers import setup_coordinator


async def _house(hass, count=3):
    source = MockConfigEntry(domain="src0", title="Source")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    devices = []
    for index in range(count):
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=source.entry_id, identifiers={("src0", f"d{index}")}, name=f"Lock {index}")
        value = er.async_get(hass).async_get_or_create(
            "sensor", "src0", f"d{index}_v", device_id=device.id, config_entry=source).entity_id
        hass.states.async_set(value, "1")
        devices.append((device, value))
    calls = []

    async def phone(call):
        calls.append(call.data.get("message", ""))
    hass.services.async_register("notify", "phone", phone)
    coord = await setup_coordinator(hass, {CONF_HIGH_PRIORITY_TARGETS: ["notify.phone"]})
    coord._grace_until = 0.0
    return source, devices, coord, calls


async def _minutes(hass, freezer, devices, count):
    for step in range(count):
        freezer.tick(timedelta(seconds=60))
        for _device, value in devices:
            hass.states.async_set(value, str(step + 2))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()


def _add_battery(hass, source, device):
    return er.async_get(hass).async_get_or_create(
        "sensor", "src0", f"{device.name}_battery", device_id=device.id, config_entry=source,
        original_device_class="battery").entity_id


async def test_a_battery_added_with_its_level_already_set_is_read(hass, freezer):
    source, devices, coord, _calls = await _house(hass)
    await _minutes(hass, freezer, devices, 5)
    for device, _value in devices:
        hass.states.async_set(_add_battery(hass, source, device), "80")
    await _minutes(hass, freezer, devices, 10)
    assert [coord.data[DATA_DEVICES][d.id].get(DEV_BATTERY_VALUE) for d, _ in devices] == [80.0] * 3


@pytest.mark.parametrize("when", ["before_it_is_chosen", "after_it_is_chosen"])
async def test_a_battery_added_low_is_low_at_once(hass, freezer, when):
    source, devices, coord, calls = await _house(hass, 1)
    device = devices[0][0]
    await _minutes(hass, freezer, devices, 5)
    battery = _add_battery(hass, source, device)
    if when == "before_it_is_chosen":
        hass.states.async_set(battery, "5")
    await _minutes(hass, freezer, devices, 2)
    if when == "after_it_is_chosen":
        hass.states.async_set(battery, "5")
    await _minutes(hass, freezer, devices, 10)
    assert [row.get("name") for row in coord.battery_low_list] == ["Lock 0"]
    assert any("Lock 0 battery crossed the threshold" in message for message in calls), calls

