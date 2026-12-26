# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_dashboard_problem_list.py, Version: 0.32.12 (2026-12-26)

"""The Problem List and Recommendations tabs (rules LIST-03, GEN-07).

The Problem List reads the to-do items themselves, acknowledged ones
included, because the to-do list shows them and the brief's Now table
does not. A tick on the dashboard is the same act as a tick on the
to-do list: one path, one record. Recommendations come from the brief's
own builder, so the tab and the brief say the same thing.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.const import DATA_TODO_ITEMS

from tests.helpers import register_device, setup_coordinator


async def _call(client, **message):
    await client.send_json_auto_id(message)
    return await client.receive_json()


def _item(uid, device_id, name, problem, kind, since, status="needs_action"):
    return {
        "uid": uid,
        "device_id": device_id,
        "summary": f"{name}: {problem}",
        "description": f"{problem} since then.",
        "status": status,
        "acked_at": None if status == "needs_action" else "2026-09-12T11:25:32+00:00",
        "sort_name": name,
        "kinds": {kind: since},
    }


async def _house(hass):
    soil, _ = register_device(hass, "soil", name="Soil Irrigation (Monstera)")
    window, _ = register_device(hass, "win", name="Window Living Room Right")
    coord = await setup_coordinator(hass)
    coord.data[DATA_TODO_ITEMS] = [
        _item("u1", soil.id, "Soil Irrigation (Monstera)", "battery 0%", "low_battery", 1784750864.9),
        _item("u2", window.id, "Window Living Room Right", "signal (rail)", "railed_signal",
              1788930000.4, status="completed"),
    ]
    return coord, soil, window


async def test_the_problem_list_carries_every_item(hass: HomeAssistant, hass_ws_client):
    coord, soil, window = await _house(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/problem_list")
    assert reply["success"], reply
    rows = reply["result"]["rows"]
    assert [row["uid"] for row in rows] == ["u1", "u2"]
    first = rows[0]
    assert first["name"] == "Soil Irrigation (Monstera)"
    # The reason, its colour and the details (rule LIST-15).
    assert (first["reason"], first["tone"]) == ("Low battery", "warn")
    assert first["details"] == "Battery low. It dropped to its 20% threshold on Jul 22. Replace or recharge its battery."
    assert first["device_id"] == soil.id
    assert first["integration"] == coord._watched[soil.id]
    assert first["acknowledged"] is False
    assert first["since"].startswith("2026-07-22")
    assert rows[1]["acknowledged"] is True
    assert (rows[1]["reason"], rows[1]["tone"]) == ("Signal railed", "warn")
    assert first["rank"] < rows[1]["rank"], "worst first"


async def test_acknowledging_is_the_to_do_lists_own_act(hass: HomeAssistant, hass_ws_client):
    coord, _, _ = await _house(hass)
    client = await hass_ws_client(hass)
    before = coord.change_marker
    reply = await _call(client, type="device_sentinel/acknowledge", uid="u1", acknowledged=True)
    assert reply["success"], reply
    item = next(i for i in coord.data[DATA_TODO_ITEMS] if i["uid"] == "u1")
    assert item["status"] == "completed"
    assert item["acked_at"] is not None
    assert coord.change_marker > before
    await _call(client, type="device_sentinel/acknowledge", uid="u1", acknowledged=False)
    assert item["status"] == "needs_action"
    assert item["acked_at"] is None


async def test_acknowledging_an_item_that_is_gone_says_so(hass: HomeAssistant, hass_ws_client):
    await _house(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/acknowledge", uid="nope", acknowledged=True)
    assert not reply["success"]
    assert reply["error"]["code"] == "not_found"


async def test_recommendations_are_the_briefs_own(hass: HomeAssistant, hass_ws_client, monkeypatch):
    from custom_components.device_sentinel import wifi as wifi_module

    async def _found(_hass):
        return [{"interface": "wlan0"}]

    monkeypatch.setattr(wifi_module, "wireless_interfaces", _found)
    coord = await setup_coordinator(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/recommendations")
    assert reply["success"], reply
    lines = reply["result"]["lines"]
    # Each line carries its key, whether Simple shows it and its tick
    # (rules REC-07, REC-09); the words are the brief's own.
    assert [line["text"] for line in lines] == coord._recommendation_items()
    # The Wi-Fi adapter is asked on the Networks tab, not here (rule DASH-23).
    assert not any("(wlan0)" in line["text"] for line in lines)
    assert reply["result"]["closing"].startswith("These suggestions come from what Device Sentinel has seen")


async def test_the_new_commands_are_admin_only(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token):
    await _house(hass)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    for message in (
        {"type": "device_sentinel/problem_list"},
        {"type": "device_sentinel/recommendations"},
        {"type": "device_sentinel/acknowledge", "uid": "u1", "acknowledged": True},
    ):
        reply = await _call(client, **message)
        assert reply["error"]["code"] == "unauthorized", message


async def test_a_zigbee2mqtt_device_is_listed_as_zigbee2mqtt(hass: HomeAssistant, hass_ws_client):
    """A device Zigbee2MQTT owns is named for it, not "mqtt", because its
    faults are Zigbee's; another MQTT device keeps MQTT's name, and every
    row still carries the domain that opens its integration page
    (rule GEN-07).
    """
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    source = MockConfigEntry(domain="mqtt", title="MQTT")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    made = {}
    for uid, ident, name in (("s73", "zigbee2mqtt_0x00158d0001a2b3c4", "S73 Door Tilt"),
                             ("panel", "panel_kitchen", "Kitchen Panel")):
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=source.entry_id, identifiers={("mqtt", ident)}, name=name,
        )
        er.async_get(hass).async_get_or_create(
            "sensor", "mqtt", f"{uid}_value", device_id=device.id, config_entry=source,
        )
        made[uid] = device
    coord = await setup_coordinator(hass)
    coord.data[DATA_TODO_ITEMS] = [
        _item("z", made["s73"].id, "S73 Door Tilt", "unavailable", "unavailable", 1791300000.0),
        _item("p", made["panel"].id, "Kitchen Panel", "unavailable", "unavailable", 1791300000.0),
    ]
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/problem_list")
    assert reply["success"], reply
    rows = {row["uid"]: row for row in reply["result"]["rows"]}
    assert (rows["z"]["integration_name"], rows["z"]["integration"]) == ("Zigbee2MQTT", "mqtt")
    assert rows["p"]["integration_name"] == coord._integration_title("mqtt")
    assert rows["p"]["integration"] == "mqtt"
    # The same name on the Devices tab and on the device's own page.
    tab = {row["device_id"]: row for row in coord.dashboard_devices()}
    assert tab[made["s73"].id]["integration_name"] == "Zigbee2MQTT"
    assert tab[made["panel"].id]["integration_name"] == coord._integration_title("mqtt")
    assert coord.dashboard_device(made["s73"].id)["identity"]["integration_name"] == "Zigbee2MQTT"
    assert coord.dashboard_device(made["s73"].id)["identity"]["integration"] == "mqtt"
