# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_settings_page.py, Version: 0.33.1 (2026-12-27)

"""The dashboard's Settings page (rule DASH-22).

Configure's screens under seven headings, read from the real options
flow and saved through it, so Configure's checks apply and nothing is
written twice. The tuning and the Data Trim tool stay in Configure,
and a save keeps their values as they are.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.const import (
    CONF_HIGH_PRIORITY_TARGETS,
    CONF_HOUSE_NAME,
    CONF_MUTED_DEVICES,
)

from .helpers import register_device, setup_entry

HEADINGS = ["Notifications and Daily Brief", "Exclusions and Muting", "Low Battery", "Wi-Fi", "Internet", "Advanced", "Extended Diagnostics"]
KEPT_OUT = {
    "keep_config_on_removal", "storage_write_minutes", "freeze_delta_low", "freeze_delta_high",
    "badday_drop_lqi", "badday_drop_rssi", "badday_sensitivity", "badday_baseline_days",
    "repeat_floor", "wifi_confirm_seconds", "trim_integrations", "trim_devices",
}


async def _call(client, **message):
    await client.send_json_auto_id(message)
    return await client.receive_json()


async def _page(hass, client):
    reply = await _call(client, type="device_sentinel/settings")
    assert reply["success"], reply
    return reply["result"]


def _fields(page):
    return {
        field["id"]: field
        for heading in page["headings"] for group in heading["groups"] for field in group["fields"]
    }


def _no_flow_left(hass):
    return not hass.config_entries.options.async_progress()


async def test_headings_in_order(hass: HomeAssistant, hass_ws_client):
    await setup_entry(hass)
    page = await _page(hass, await hass_ws_client(hass))
    assert [heading["title"] for heading in page["headings"]] == HEADINGS
    assert _no_flow_left(hass)


async def test_the_tuning_and_data_trim_stay_in_configure(hass: HomeAssistant, hass_ws_client):
    await setup_entry(hass)
    shown = {fid.rsplit(".", 1)[-1] for fid in _fields(await _page(hass, await hass_ws_client(hass)))}
    assert not shown & KEPT_OUT, shown & KEPT_OUT
    assert {"history_days", "short_drop_limit", "maintenance_minutes", "cached_integrations"} <= shown


async def test_every_mute_list_is_under_exclusions_and_muting(hass: HomeAssistant, hass_ws_client):
    await setup_entry(hass)
    page = await _page(hass, await hass_ws_client(hass))
    muting = page["headings"][1]
    names = [field["id"].rsplit(".", 1)[-1] for group in muting["groups"] for field in group["fields"]]
    for kind in ("muted", "freeze_muted", "signal_muted", "battery_muted"):
        assert f"{kind}_devices" in names
    assert "unavailable_muted_devices" in names and "excluded_integrations" in names
    # Each list says which mute it is, in Configure's own words.
    assert all(group["title"] for group in muting["groups"])


async def test_each_field_has_configures_words_and_its_value(hass: HomeAssistant, hass_ws_client):
    await setup_entry(hass, {CONF_HOUSE_NAME: "Panorama", "low_threshold_alkaline": 25})
    fields = _fields(await _page(hass, await hass_ws_client(hass)))
    house = fields["notifications.house_name"]
    assert house["label"] == "House Name"
    assert house["help"].startswith("The name your alerts and Daily Brief use.")
    assert house["value"] == "Panorama"
    assert house["selector"]["type"] == "text"
    low = fields["battery.low_threshold_alkaline"]
    assert low["value"] == 25
    assert low["selector"] == {"type": "number", "min": 1.0, "max": 99.0, "step": 1.0, "unit_of_measurement": "%"}
    mode = fields["advanced.dashboard_mode"]["selector"]
    assert {"value": "simple", "label": "Simple"} in mode["options"]


async def test_a_save_changes_only_what_changed(hass: HomeAssistant, hass_ws_client):
    entry = await setup_entry(hass, {"repeat_floor": 3, "storage_write_minutes": 7})
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/settings_save", values={
        "notifications.house_name": "Panorama",
        "battery.low_threshold_alkaline": 30,
        "wifi.wifi_networks": [],
    })
    assert reply["success"], reply
    assert reply["result"] == {"saved": ["notifications", "battery"], "refused": {}}
    assert entry.options[CONF_HOUSE_NAME] == "Panorama"
    assert entry.options["low_threshold_alkaline"] == 30
    # What the page does not show keeps its value.
    assert entry.options["repeat_floor"] == 3
    assert entry.options["storage_write_minutes"] == 7
    assert _no_flow_left(hass)


async def test_configures_own_checks_refuse_a_bad_value(hass: HomeAssistant, hass_ws_client):
    entry = await setup_entry(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/settings_save", values={
        "notifications.instant.high_priority_targets": ["someone@example.com"],
        "battery.low_threshold_alkaline": 30,
    })
    assert reply["success"], reply
    refused = reply["result"]["refused"]
    assert list(refused) == ["notifications"]
    assert "email" in refused["notifications"].lower() or "address" in refused["notifications"].lower()
    assert "someone@example.com" not in (entry.options.get(CONF_HIGH_PRIORITY_TARGETS) or [])
    # The other heading still saved.
    assert reply["result"]["saved"] == ["battery"]
    assert entry.options["low_threshold_alkaline"] == 30
    assert _no_flow_left(hass)


async def test_a_value_out_of_range_is_refused_not_stored(hass: HomeAssistant, hass_ws_client):
    entry = await setup_entry(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/settings_save", values={"battery.low_threshold_alkaline": 500})
    assert reply["success"], reply
    assert reply["result"]["refused"] == {"battery": "Alkaline Batteries: this value is not allowed, so it was not saved."}
    assert entry.options.get("low_threshold_alkaline") != 500
    assert _no_flow_left(hass)


async def test_a_device_muted_everywhere_leaves_the_freeze_list(hass: HomeAssistant, hass_ws_client):
    door, _ = register_device(hass, "door", "Front Door")
    entry = await setup_entry(hass)
    entry.runtime_data._rebuild_registry_view()
    client = await hass_ws_client(hass)
    fields = _fields(await _page(hass, client))
    assert door.id in {option["value"] for option in fields["freeze.freeze_muting.freeze_muted_devices"]["selector"]["options"]}
    reply = await _call(client, type="device_sentinel/settings_save", values={
        "exclusions.muting.muted_devices": [door.id],
        "freeze.freeze_muting.freeze_muted_devices": [door.id],
    })
    assert reply["success"], reply
    assert reply["result"]["refused"] == {}
    assert entry.options[CONF_MUTED_DEVICES] == [door.id]
    assert door.id not in (entry.options.get("freeze_muted_devices") or [])


async def test_the_data_trim_tool_never_runs_from_the_page(hass: HomeAssistant, hass_ws_client):
    entry = await setup_entry(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/settings_save", values={
        "advanced.history_days": 60, "advanced.data_trim.trim_integrations": ["device_sentinel"],
    })
    assert reply["success"], reply
    assert reply["result"]["saved"] == ["advanced"]
    assert entry.options["history_days"] == 60
    assert not entry.options.get("trim_integrations")


async def test_the_extended_diagnostics_switch_saves_from_the_page(hass: HomeAssistant, hass_ws_client):
    entry = await setup_entry(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/settings_save", values={"extended.extended_diagnostics": True})
    assert reply["result"]["saved"] == ["extended"]
    assert entry.options["extended_diagnostics"] is True


async def test_a_non_admin_is_refused(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token):
    await setup_entry(hass)
    reader = await hass_ws_client(hass, hass_read_only_access_token)
    for message in ({"type": "device_sentinel/settings"}, {"type": "device_sentinel/settings_save", "values": {}}):
        reply = await _call(reader, **message)
        assert not reply["success"]
        assert reply["error"]["code"] == "unauthorized"


async def test_each_section_says_what_configure_says_above_it(hass: HomeAssistant, hass_ws_client):
    """Excluding deletes what was recorded at midnight: the page says so."""
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    page = await _page(hass, client)
    groups = {(h["id"], g["title"]): g["description"] for h in page["headings"] for g in h["groups"]}
    assert "discarded at the next local midnight" in groups[("muting", "Integrations and Devices to Exclude")]
    assert "broad to narrow" in groups[("muting", "Battery Muting")]
    assert groups[("battery", None)].startswith("Device Sentinel watches each battery it finds by default.")
    assert "[Wi-Fi on the wiki](https://" in groups[("wifi", None)]
    # A section Configure says nothing above says nothing here.
    assert groups[("notifications", "Quiet Hours")] == ""


async def test_a_refusal_that_names_no_setting_says_so_in_words(hass: HomeAssistant):
    import voluptuous as vol

    from custom_components.device_sentinel.settings_tab import UNNAMED_REFUSAL, _refusal

    assert _refusal("notifications", vol.Invalid("bad", path=["base"]), {}) == UNNAMED_REFUSAL
    assert _refusal("notifications", vol.Invalid("bad"), {}) == UNNAMED_REFUSAL
    words = {"component.device_sentinel.options.step.notifications.sections.quiet.data.quiet_hours_start": "Start"}
    err = vol.Invalid("bad", path=["quiet", "quiet_hours_start"])
    assert _refusal("notifications", err, words) == "Start: this value is not allowed, so it was not saved."
