# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_connectivity_record.py, Version: 0.30.15 (2026-11-30)

"""Connectivity sensors recorded for information only (rule STACK-21).

On a tester's house, 29 TP-Link lights each carry a "Cloud connection"
sensor that reads off whenever TP-Link's cloud is down, while the lights
work. Such a sensor is shown on the device's page and kept in the
download, and never changes how the device is judged.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    CONF_SHARE_NAMES,
    DEV_FROZEN_CATEGORY,
)

from .helpers import setup_coordinator
from .outage_helpers import PIN, arm, past_grace, walk


async def _light(hass, freezer, options=None):
    freezer.move_to(PIN)
    source = MockConfigEntry(domain="tplink")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("tplink", "w04")}, name="Kitchen Sink Light",
    )
    reg = er.async_get(hass)
    light = reg.async_get_or_create("light", "tplink", "w04_light", device_id=device.id, config_entry=source).entity_id
    cloud = reg.async_get_or_create(
        "binary_sensor", "tplink", "w04_cloud_connection", device_id=device.id, config_entry=source,
        original_device_class="connectivity", original_name="Cloud connection",
        translation_key="cloud_connection", entity_category=EntityCategory.DIAGNOSTIC,
    ).entity_id
    hass.states.async_set(light, "on")
    hass.states.async_set(cloud, "on")
    coord = await setup_coordinator(hass, options)
    record = arm(coord, device.id, rhythm=3600.0)
    await hass.async_block_till_done()
    await past_grace(hass, freezer)
    hass.states.async_set(light, "off")
    await hass.async_block_till_done()
    return coord, device, {"light": light, "cloud": cloud}, record


async def test_its_page_shows_it_for_information(hass: HomeAssistant, freezer):
    coord, device, ids, _record = await _light(hass, freezer)
    assert coord.other_connectivity(device.id) == [
        {"name": "Cloud connection", "integration": "tplink", "reads": "Connected"}]
    hass.states.async_set(ids["cloud"], "off")
    assert coord.other_connectivity(device.id)[0]["reads"] == "Disconnected"
    page = coord.dashboard_device(device.id)
    assert page["identity"]["other_connectivity"][0]["reads"] == "Disconnected"


async def test_it_never_changes_how_the_device_is_judged(hass: HomeAssistant, freezer):
    """Off for hours while the light is fine: never listed; on while the
    light is silent past its window: still called frozen."""
    coord, device, ids, record = await _light(hass, freezer)
    hass.states.async_set(ids["cloud"], "off")
    await hass.async_block_till_done()
    await walk(hass, freezer, 30 * 60, step=300)
    assert record[DEV_FROZEN_CATEGORY] is None
    hass.states.async_set(ids["cloud"], "on")
    await hass.async_block_till_done()
    await walk(hass, freezer, 8 * 3600, step=600)
    assert record[DEV_FROZEN_CATEGORY] == "frozen"


async def test_the_download_keeps_it_without_names(hass: HomeAssistant, freezer):
    from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

    coord, device, _ids, _record = await _light(hass, freezer, {CONF_SHARE_NAMES: False})
    data = await async_get_config_entry_diagnostics(hass, coord.entry)
    assert data["classification"]["other_connectivity"] == [{
        "device_id": device.id, "integration": "tplink", "device_integration": "tplink",
        "sensor": "cloud_connection", "state": "on"}]


async def test_a_trusted_sensor_is_not_listed_as_information(hass: HomeAssistant, freezer):
    """A Tado valve's Connection State sensor judges it, so it is not shown
    as information only (rule STACK-20)."""
    from .test_tado_connection import _ready

    coord, dev, _ids, _record = await _ready(hass, freezer)
    assert coord.other_connectivity(dev["valve"].id) == []
