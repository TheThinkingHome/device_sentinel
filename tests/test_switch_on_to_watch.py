# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_switch_on_to_watch.py, Version: 0.31.6 (2026-12-12)

"""Switch On to Watch (rules WATCH-04, REC-05).

Walter's SwitchBot Hub 3 on Matter had only its Identify button switched
on; Matter had switched off its Wi-Fi RSSI, Uptime and Reboot Count. It
was set aside for having nothing that reports, and no card told him that
turning the RSSI on would let Device Sentinel watch it. The card names
the one switched-off sensor that reports most often, by its kind: Last
Seen, then RSSI before LQI, then a measurement, power first. A device
with only times and counters switched off, as his PoE Aqara Hub M3, is
offered nothing.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.device_recommendations import (
    KIND_LAST_SEEN,
    KIND_SWITCH_ON_TO_WATCH,
    card_rank,
)
from custom_components.device_sentinel.recommendation_steps import RECOMMENDATION_STEPS

from .helpers import setup_coordinator
from .outage_helpers import PIN, past_grace

OFF = er.RegistryEntryDisabler.INTEGRATION
DIAG = EntityCategory.DIAGNOSTIC

# Each entity: (domain, key, name, device class, unit, switched off by).
IDENTIFY = ("button", "identify", "Identify", "identify", None, None)
RSSI = ("sensor", "rssi", "RSSI", "signal_strength", "dBm", OFF)
LQI = ("sensor", "linkquality", "Linkquality", None, "lqi", OFF)
UPTIME = ("sensor", "uptime", "Uptime", "timestamp", None, OFF)
REBOOTS = ("sensor", "reboot_count", "Reboot count", None, None, OFF)
POWER = ("sensor", "power", "Power", "power", "W", OFF)
TEMPERATURE = ("sensor", "temperature", "Temperature", "temperature", "°C", OFF)
LAST_SEEN = ("sensor", "last_seen", "Last seen", "timestamp", None, OFF)
FIRMWARE = ("update", "firmware", "Firmware", "firmware", None, None)


def _device(hass: HomeAssistant, uid: str, entities, domain: str = "matter"):
    source = MockConfigEntry(domain=domain, title=domain)
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={(domain, uid)}, name=f"Hub {uid}",
    )
    reg = er.async_get(hass)
    ids = {}
    for kind, key, name, device_class, unit, off in entities:
        entry = reg.async_get_or_create(
            kind, domain, f"{uid}_{key}", device_id=device.id, config_entry=source,
            original_name=name, original_device_class=device_class, unit_of_measurement=unit,
            entity_category=None if kind == "button" and key != "identify" else DIAG,
            suggested_object_id=f"{uid}_{key}", disabled_by=off,
        )
        ids[key] = entry.entity_id
        if off is None:
            hass.states.async_set(entry.entity_id, "unknown")
    return device, ids


async def _house(hass, freezer, *devices):
    freezer.move_to(PIN)
    made = [_device(hass, uid, entities) for uid, entities in devices]
    coord = await setup_coordinator(hass)
    await hass.async_block_till_done()
    await past_grace(hass, freezer)
    return coord, made


def _card(coord):
    return next((c for c in coord.device_recommendations() if c["kind"] == KIND_SWITCH_ON_TO_WATCH), None)


async def test_walters_hub_is_offered_its_rssi(hass: HomeAssistant, freezer):
    coord, [(hub, ids)] = await _house(hass, freezer, ("sb3", [IDENTIFY, RSSI, UPTIME, REBOOTS]))
    assert coord._set_aside[hub.id][2] == "nothing switched on that can report", "set aside, never never reported"
    card = _card(coord)
    assert card is not None, "a card tells him the RSSI would let Device Sentinel watch it"
    [row] = card["devices"]
    assert (row["device_id"], row["entity_id"], row["detail"]) == (hub.id, ids["rssi"], "RSSI")
    assert not row["acknowledged"] and card["active"] == 1
    assert card["simple"], "shown in Simple: a device that cannot be watched cannot raise an alarm"
    assert "nothing switched on that reports" in card["body"]
    assert card["brief"] and "Recommendations tab" in card["brief"]


async def test_turning_it_on_switches_on_that_sensor_alone_and_the_device_is_watched(hass: HomeAssistant, freezer):
    coord, [(hub, ids)] = await _house(hass, freezer, ("sb3b", [IDENTIFY, RSSI, UPTIME, REBOOTS]))
    assert coord.page_turn_on(hub.id, "watch") == 1
    reg = er.async_get(hass)
    assert reg.async_get(ids["rssi"]).disabled_by is None
    assert reg.async_get(ids["uptime"]).disabled_by is OFF, "one entity per device, never everything"
    assert reg.async_get(ids["reboot_count"]).disabled_by is OFF
    hass.states.async_set(ids["rssi"], "-61")
    coord._rebuild_registry_view()
    await hass.async_block_till_done()
    assert hub.id in coord._watched
    assert _card(coord) is None, "the device leaves the card once watched"


async def test_a_hub_with_only_times_and_counters_off_is_offered_nothing(hass: HomeAssistant, freezer):
    """Walter's Aqara Hub M3, on PoE: Uptime and Reboot Count only."""
    coord, [(hub, _)] = await _house(hass, freezer, ("m3", [IDENTIFY, UPTIME, REBOOTS, FIRMWARE]))
    assert hub.id in coord._set_aside
    assert coord.watch_candidate(hub.id) is None
    assert _card(coord) is None
    assert coord.page_turn_on(hub.id, "watch") == 0


async def test_the_sensor_that_reports_most_often_is_named(hass: HomeAssistant, freezer):
    coord, made = await _house(
        hass, freezer,
        ("all", [IDENTIFY, TEMPERATURE, POWER, LQI, RSSI, LAST_SEEN, UPTIME]),
        ("radio", [IDENTIFY, TEMPERATURE, POWER, LQI, RSSI]),
        ("lqi", [IDENTIFY, TEMPERATURE, POWER, LQI]),
        ("plug", [IDENTIFY, TEMPERATURE, POWER]),
        ("climate", [IDENTIFY, TEMPERATURE, REBOOTS]),
    )
    named = {coord._device_name(d.id): coord.watch_candidate(d.id).entity_id.split("_", 1)[1] for d, _ in made}
    assert named == {
        "Hub all": "last_seen", "Hub radio": "rssi", "Hub lqi": "linkquality",
        "Hub plug": "power", "Hub climate": "temperature",
    }


async def test_a_sensor_the_person_switched_off_starts_acknowledged(hass: HomeAssistant, freezer):
    mine = ("sensor", "rssi", "RSSI", "signal_strength", "dBm", er.RegistryEntryDisabler.USER)
    coord, _ = await _house(hass, freezer, ("own", [IDENTIFY, mine]))
    card = _card(coord)
    [row] = card["devices"]
    assert row["by_user"] and row["acknowledged"]
    assert card["active"] == 0 and card["brief"] is None


async def test_a_device_with_something_that_reports_is_not_listed(hass: HomeAssistant, freezer):
    on = ("sensor", "temperature", "Temperature", "temperature", "°C", None)
    coord, [(device, _)] = await _house(hass, freezer, ("on", [IDENTIFY, on, RSSI]))
    assert device.id in coord._watched
    assert coord.watch_candidate(device.id) is None and _card(coord) is None


async def test_its_place_beside_last_seen_and_in_the_first_step():
    assert card_rank(KIND_SWITCH_ON_TO_WATCH) == card_rank(KIND_LAST_SEEN) + 1
    assert KIND_SWITCH_ON_TO_WATCH in RECOMMENDATION_STEPS[0]["cards"]


async def test_the_download_names_the_sensor_for_each_device(hass: HomeAssistant, freezer):
    from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

    coord, [(hub, ids)] = await _house(hass, freezer, ("dl", [IDENTIFY, RSSI, UPTIME]))
    data = await async_get_config_entry_diagnostics(hass, coord.entry)
    assert data["switch_on_to_watch"] == {hub.id: {"entity_id": ids["rssi"], "by_user": False}}


async def test_the_download_hides_the_sensors_name_when_names_are_not_shared(hass: HomeAssistant, freezer):
    from custom_components.device_sentinel.const import CONF_SHARE_NAMES
    from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

    freezer.move_to(PIN)
    hub, ids = _device(hass, "walters_hub", [IDENTIFY, RSSI, UPTIME])
    coord = await setup_coordinator(hass, {CONF_SHARE_NAMES: False})
    await hass.async_block_till_done()
    await past_grace(hass, freezer)
    data = await async_get_config_entry_diagnostics(hass, coord.entry)
    [(_, entry)] = data["switch_on_to_watch"].items()
    assert "walters_hub" not in entry["entity_id"]


class _Node:
    def __init__(self, attributes):
        self.node_data = type("NodeData", (), {"attributes": attributes})()


class _Client:
    def __init__(self, nodes):
        self._nodes = nodes

    def get_node(self, number):
        return self._nodes[number]


def _node_hub(hass, attributes, monkeypatch):
    """A hub paired straight to Home Assistant as Matter node 1, its
    attributes as the Matter client keeps them."""
    from custom_components.device_sentinel import switch_on_to_watch

    monkeypatch.setattr(switch_on_to_watch, "matter_client", lambda hass: _Client({1: _Node(attributes)}), raising=False)
    return ("deviceid_ABCDEF0123456789-0000000000000001-MatterNodeDevice", [IDENTIFY, RSSI, UPTIME, REBOOTS])


# The hub on its cable: feature map 4 is Ethernet. It still carries the
# Wi-Fi diagnostics cluster, with a dummy reading of 0 and the placeholder
# access point 01:23:45:67:89:AB, so Home Assistant made it a Wi-Fi RSSI
# sensor anyway.
ETHERNET_HUB = {"0/49/65532": 4, "0/54/0": "ASNFZ4mr", "0/54/4": 0}


async def test_a_hub_on_its_cable_is_not_offered_a_wifi_signal(hass: HomeAssistant, freezer, monkeypatch):
    coord, [(hub, _)] = await _house(hass, freezer, _node_hub(hass, ETHERNET_HUB, monkeypatch))
    assert coord._set_aside[hub.id][2] == "nothing switched on that can report"
    assert _card(coord) is None, "nothing it could switch on would report"


async def test_a_wifi_reading_of_nothing_is_no_reading(hass: HomeAssistant, freezer, monkeypatch):
    coord, _ = await _house(hass, freezer, _node_hub(hass, {"0/49/65532": 1, "0/54/4": None}, monkeypatch))
    assert _card(coord) is None


async def test_a_thread_device_is_not_offered_a_wifi_signal(hass: HomeAssistant, freezer, monkeypatch):
    coord, _ = await _house(hass, freezer, _node_hub(hass, {"0/49/65532": 2}, monkeypatch))
    assert _card(coord) is None


async def test_a_hub_on_wifi_with_a_reading_is_still_offered(hass: HomeAssistant, freezer, monkeypatch):
    coord, [(hub, ids)] = await _house(hass, freezer, _node_hub(hass, {"0/49/65532": 1, "0/54/4": -52}, monkeypatch))
    [row] = _card(coord)["devices"]
    assert row["entity_id"] == ids["rssi"]
