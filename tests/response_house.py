# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/response_house.py, Version: 0.31.9 (2026-12-14)

"""A house with a device on each network whose response times are built,
and one on a network that is not, for the response time tests.

Every device is watched. A command is a real service call; a device's
answer is the state Home Assistant writes with the command's context.
"""

from __future__ import annotations

import pytest

from types import SimpleNamespace

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import STACK_Z2M
from custom_components.device_sentinel.stack_z2m import Z2MBridgeReader

from .helpers import record_events, setup_entry

BASE = "zigbee2mqtt"
STUDY = {"study_hardware": ["Response Times"]}
TASMOTA_MAC = "aa:bb:cc:dd:ee:01"


def _entry(hass: HomeAssistant, domain: str, data: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(domain=domain, title=domain, data=data or {})
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    return entry


def _device(hass, source, identifier, name, entities, connections=None):
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={identifier},
        connections=connections or set(),
        name=name,
    )
    reg = er.async_get(hass)
    ids = []
    for domain, platform, unique, object_id, extra in entities:
        ids.append(
            reg.async_get_or_create(
                domain, platform, unique, device_id=device.id, config_entry=source,
                suggested_object_id=object_id, **extra,
            ).entity_id
        )
    return device, ids


@pytest.fixture
def zha_not_proven(monkeypatch):
    """The proven list as it was before ZHA, Z-Wave, Matter and ESPHome
    joined it, for a test of a network not proven (rule SIG-27)."""
    from custom_components.device_sentinel import response_networks, response_times

    before = frozenset({"mqtt", "tasmota", "motion_blinds"})
    monkeypatch.setattr(response_times, "RESPONSE_PROVEN", before)
    monkeypatch.setattr(response_networks, "RESPONSE_PROVEN", before)


async def response_house(hass: HomeAssistant, options: dict | None = None) -> SimpleNamespace:
    mqtt = _entry(hass, "mqtt")
    zha = _entry(hass, "zha")
    zwave = _entry(hass, "zwave_js")
    matter = _entry(hass, "matter")
    tasmota = _entry(hass, "tasmota", {"discovery_prefix": "tasmota/discovery"})
    hue = _entry(hass, "hue")
    blinds = _entry(hass, "motion_blinds")

    hall, (hall_light,) = _device(
        hass, mqtt, ("mqtt", "zigbee2mqtt_0x00bb"), "Hall Light",
        [("light", "mqtt", "0x00bb_light_zigbee2mqtt", "hall_light", {})],
    )
    porch, (porch_light,) = _device(
        hass, zha, ("zha", "00:11:22:33:44:55:66:77"), "Porch Light",
        [("light", "zha", "00:11:22:33:44:55:66:77-1", "porch_light", {})],
    )
    den, (den_light, den_status) = _device(
        hass, zwave, ("zwave_js", "3967862967-12"), "Den Dimmer",
        [("light", "zwave_js", "3967862967.12-38-0-currentValue", "den_dimmer", {}),
         ("sensor", "zwave_js", "3967862967.12.node_status", "den_dimmer_node_status",
          {"entity_category": er.EntityCategory.DIAGNOSTIC})],
    )
    garage, (garage_signal,) = _device(
        hass, zwave, ("zwave_js", "3967862967-20"), "Garage Door",
        [("switch", "zwave_js", "3967862967.20-102-0-signalingState-2", "garage_signal", {})],
    )
    door, (door_lock, door_status) = _device(
        hass, zwave, ("zwave_js", "3967862967-30"), "Front Door",
        [("lock", "zwave_js", "3967862967.30-98-0-currentMode", "front_door", {}),
         ("sensor", "zwave_js", "3967862967.30.node_status", "front_door_node_status",
          {"entity_category": er.EntityCategory.DIAGNOSTIC})],
    )
    office, (office_plug,) = _device(
        hass, matter, ("matter", "deviceid_00000000000004D2-0000000000000005-MatterNodeDevice"), "Office Plug",
        [("switch", "matter", "00000000000004D2-0000000000000005-MatterNodeDevice-1-MatterPlug-6-0", "office_plug", {})],
    )
    pump, (pump_one, pump_two) = _device(
        hass, tasmota, ("tasmota", "AABBCCDDEE01"), "Pump Relay",
        [("switch", "tasmota", "aabbccddee01_switch_relay_0", "pump_one", {}),
         ("switch", "tasmota", "aabbccddee01_switch_relay_1", "pump_two", {})],
        connections={(dr.CONNECTION_NETWORK_MAC, TASMOTA_MAC)},
    )
    lamp, (lamp_light,) = _device(
        hass, hue, ("hue", "lamp-1"), "Lamp",
        [("light", "hue", "lamp-1-light", "lamp", {})],
    )
    shade, (shade_cover,) = _device(
        hass, blinds, ("motion_blinds", "f008d1aabbcc"), "Study Shade",
        [("cover", "motion_blinds", "f008d1aabbcc-cover", "study_shade", {})],
    )
    for eid in (hall_light, porch_light, den_light, garage_signal, office_plug, pump_one, pump_two, lamp_light):
        hass.states.async_set(eid, "off")
    hass.states.async_set(shade_cover, "closed", {"current_position": 0})
    hass.states.async_set(door_lock, "locked")
    hass.states.async_set(den_status, "alive")
    hass.states.async_set(door_status, "alive")

    calls: list[ServiceCall] = []

    @callback
    def _service(call: ServiceCall) -> None:
        calls.append(call)

    for domain in ("switch", "light"):
        for service in ("turn_on", "turn_off", "toggle"):
            hass.services.async_register(domain, service, _service)
    for service in ("lock", "unlock"):
        hass.services.async_register("lock", service, _service)
    for service in ("open_cover", "close_cover", "set_cover_position"):
        hass.services.async_register("cover", service, _service)

    events = record_events(hass, "device_sentinel_response")
    entry = await setup_entry(hass, options)
    coord = entry.runtime_data
    coord._grace_until = 0.0
    for device, domain in (
        (hall, "mqtt"), (porch, "zha"), (den, "zwave_js"), (garage, "zwave_js"), (door, "zwave_js"),
        (office, "matter"), (pump, "tasmota"), (lamp, "hue"), (shade, "motion_blinds"),
    ):
        coord._watched[device.id] = domain
    reader = Z2MBridgeReader(hass, BASE)
    reader._devices_by_name = {"Hall Light": {"ieee_address": "0x00bb"}}
    coord._bridge_readers[STACK_Z2M] = reader
    return SimpleNamespace(
        coord=coord, entry=entry, calls=calls, events=events,
        hall=hall, porch=porch, den=den, garage=garage, door=door, office=office, pump=pump, lamp=lamp, shade=shade,
        hall_light=hall_light, porch_light=porch_light, den_light=den_light, den_status=den_status,
        garage_signal=garage_signal, door_lock=door_lock, door_status=door_status,
        office_plug=office_plug, pump_one=pump_one, pump_two=pump_two, lamp_light=lamp_light,
        shade_cover=shade_cover,
    )


async def command(hass: HomeAssistant, domain: str, service: str, data: dict) -> None:
    await hass.services.async_call(domain, service, data, blocking=True)


def answer(hass: HomeAssistant, house, entity_id: str, value: str, call_index: int = -1, **attrs) -> None:
    """The device's report: the state written with the command's context."""
    hass.states.async_set(entity_id, value, attrs, context=house.calls[call_index].context)


def study_log(house) -> list[dict]:
    return house.coord.response_study_download()["commands"]


def study_counts(house) -> dict:
    counts = house.coord.response_study_download()["counts"]
    assert len(counts) == 1
    return next(iter(counts.values()))
