# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_dashboard_mode.py, Version: 0.31.0 (2026-12-07)

"""Which dashboard a window opens in (rule DASH-03).

A setting on the Advanced screen: Simple on a new install, Advanced on
an install that upgrades from before the setting. The status reply
carries it. The dashboard's own switch saves it too, for an admin, so
the next visit opens the same way; a view change re-judges nothing and
writes no row in the brief.
"""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    CONF_DASHBOARD_MODE,
    DOMAIN,
    OPTIONS_MINOR_VERSION,
)

from .helpers import setup_entry


async def _status(hass, hass_ws_client):
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "device_sentinel/status"})
    reply = await client.receive_json()
    assert reply["success"], reply
    return reply["result"]


async def test_an_upgrade_opens_in_advanced(hass: HomeAssistant, hass_ws_client):
    entry = MockConfigEntry(domain=DOMAIN, title="Device Sentinel", data={}, version=1, minor_version=6, options={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.minor_version == OPTIONS_MINOR_VERSION == 8
    assert entry.options[CONF_DASHBOARD_MODE] == "advanced"
    assert (await _status(hass, hass_ws_client))["dashboard"] == "advanced"


async def test_a_new_install_opens_in_simple(hass: HomeAssistant, hass_ws_client):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    if result["type"] is FlowResultType.FORM:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert CONF_DASHBOARD_MODE not in entry.options
    assert (await _status(hass, hass_ws_client))["dashboard"] == "simple"


async def test_a_choice_already_made_is_kept_at_the_upgrade(hass: HomeAssistant):
    entry = MockConfigEntry(
        domain=DOMAIN, title="Device Sentinel", data={}, version=1, minor_version=6,
        options={CONF_DASHBOARD_MODE: "simple"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.options[CONF_DASHBOARD_MODE] == "simple"


async def test_the_advanced_screen_sets_it(hass: HomeAssistant, hass_ws_client):
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "advanced"})
    assert CONF_DASHBOARD_MODE in result["data_schema"].schema
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_DASHBOARD_MODE: "advanced"})
    assert result["type"] is FlowResultType.MENU
    assert entry.options[CONF_DASHBOARD_MODE] == "advanced"
    assert (await _status(hass, hass_ws_client))["dashboard"] == "advanced"


async def test_a_hand_edited_value_reads_as_simple(hass: HomeAssistant):
    entry = await setup_entry(hass, {CONF_DASHBOARD_MODE: "fancy"})
    assert entry.runtime_data.dashboard_status()["dashboard"] == "simple"


async def _press(hass, hass_ws_client, mode, token=None):
    client = await (hass_ws_client(hass, token) if token else hass_ws_client(hass))
    await client.send_json({"id": 1, "type": "device_sentinel/dashboard_mode", "mode": mode})
    return await client.receive_json()


async def test_the_view_pressed_on_the_dashboard_is_kept(hass: HomeAssistant, hass_ws_client):
    """Pressed once, the view is the setting, and the next visit opens in it."""
    entry = await setup_entry(hass)
    assert (await _status(hass, hass_ws_client))["dashboard"] == "simple"
    reply = await _press(hass, hass_ws_client, "advanced")
    assert reply["success"], reply
    await hass.async_block_till_done()
    assert entry.options[CONF_DASHBOARD_MODE] == "advanced"
    assert (await _status(hass, hass_ws_client))["dashboard"] == "advanced"
    reply = await _press(hass, hass_ws_client, "simple")
    assert reply["success"], reply
    await hass.async_block_till_done()
    assert (await _status(hass, hass_ws_client))["dashboard"] == "simple"


async def test_a_view_change_rejudges_nothing_and_writes_no_row(hass: HomeAssistant, hass_ws_client):
    """The view changes nothing judged: no rebuild and no brief row."""
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    rebuilt, rows = [], []
    real_rebuild, real_record = coord._rebuild_registry_view, coord._record_system_event
    coord._rebuild_registry_view = lambda *a, **k: (rebuilt.append(1), real_rebuild(*a, **k))[1]
    coord._record_system_event = lambda *a, **k: (rows.append(a), real_record(*a, **k))[1]
    reply = await _press(hass, hass_ws_client, "advanced")
    assert reply["success"], reply
    await hass.async_block_till_done()
    assert entry.options[CONF_DASHBOARD_MODE] == "advanced"
    assert rebuilt == [] and rows == []


async def test_only_an_admin_saves_the_view(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token):
    """For anyone else the switch lasts the visit; the setting is unchanged."""
    entry = await setup_entry(hass)
    reply = await _press(hass, hass_ws_client, "advanced", hass_read_only_access_token)
    assert not reply["success"] and reply["error"]["code"] == "unauthorized"
    assert entry.options.get(CONF_DASHBOARD_MODE, "simple") == "simple"


async def test_an_unknown_view_is_refused(hass: HomeAssistant, hass_ws_client):
    entry = await setup_entry(hass)
    reply = await _press(hass, hass_ws_client, "fancy")
    assert not reply["success"]
    assert entry.options.get(CONF_DASHBOARD_MODE, "simple") == "simple"
