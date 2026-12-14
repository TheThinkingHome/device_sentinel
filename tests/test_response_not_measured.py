# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_not_measured.py, Version: 0.31.9 (2026-12-14)

"""Why a device's commands are not timed, on its page and its
integration's page (rule SIG-28)."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.device_sentinel.const import CONF_MEASURE_RESPONSE, RESPONSE_HELP_LINK
from custom_components.device_sentinel.response_networks import note_kind

from .response_house import _device, _entry, response_house, zha_not_proven  # noqa: F401


@pytest.mark.parametrize(
    ("platform", "iot", "z2m", "kind"),
    [
        ("mqtt", "local_push", True, None),
        ("mqtt", "local_push", False, "not_built"),
        ("zha", "local_polling", True, None),
        ("zwave_js", "local_push", True, None),
        ("matter", "local_push", True, None),
        ("esphome", "local_push", True, None),
        ("lutron_caseta", "local_push", True, "not_proven"),
        ("hue", "local_push", True, "not_built"),
        ("shelly", "local_push", True, "not_proven"),
        ("hue", None, True, "not_built"),
        ("lightwave_smart", "cloud_push", True, "cloud"),
        ("tado", "cloud_polling", True, "cloud"),
        ("tplink", "local_polling", True, "polled"),
        (None, "local_push", True, None),
    ],
)
def test_each_kind_of_integration_has_its_reason(platform, iot, z2m, kind):
    assert note_kind(platform, iot, zigbee2mqtt=z2m) == kind


@pytest.mark.usefixtures("zha_not_proven")
async def test_a_device_on_a_network_not_proven_invites_help(hass: HomeAssistant):
    house = await response_house(hass)
    note = house.coord.response_note(house.porch.id)
    assert note == {"kind": "not_proven", "integration": note["integration"], "link": RESPONSE_HELP_LINK}
    assert RESPONSE_HELP_LINK.endswith("/discussions/43")


async def test_a_device_on_a_network_not_built_invites_help(hass: HomeAssistant):
    house = await response_house(hass)
    note = house.coord.response_note(house.lamp.id)
    assert (note["kind"], note["link"]) == ("not_built", RESPONSE_HELP_LINK)


async def test_a_cloud_device_says_why_and_invites_nothing(hass: HomeAssistant, monkeypatch):
    house = await response_house(hass)
    monkeypatch.setattr(house.coord, "_resp_iot_class", lambda domain: "cloud_push" if domain == "hue" else None)
    note = house.coord.response_note(house.lamp.id)
    assert (note["kind"], note["link"]) == ("cloud", None)
    monkeypatch.setattr(house.coord, "_resp_iot_class", lambda domain: "local_polling")
    assert house.coord.response_note(house.lamp.id)["kind"] == "polled"


async def test_a_zigbee2mqtt_device_is_timed_so_has_no_note(hass: HomeAssistant):
    house = await response_house(hass)
    assert house.coord.response_note(house.hall.id) is None


async def test_no_note_with_measuring_off(hass: HomeAssistant):
    house = await response_house(hass, {CONF_MEASURE_RESPONSE: False})
    assert house.coord.response_note(house.porch.id) is None
    assert house.coord.response_integration_note("zha") is None


async def test_no_note_for_a_device_not_watched(hass: HomeAssistant):
    house = await response_house(hass)
    house.coord._watched.pop(house.porch.id, None)
    assert house.coord.response_note(house.porch.id) is None


async def test_no_note_for_a_device_that_takes_no_commands(hass: HomeAssistant):
    house = await response_house(hass)
    source = _entry(hass, "zha")
    sensor, _ = _device(
        hass, source, ("zha", "00:aa"), "Motion Hall",
        [("binary_sensor", "zha", "00:aa-1-1030", "motion_hall", {}),
         # A setting is not a command a person sends.
         ("select", "zha", "00:aa-1-sens", "motion_hall_sensitivity", {"entity_category": er.EntityCategory.CONFIG})],
    )
    house.coord._watched[sensor.id] = "zha"
    assert house.coord.response_note(sensor.id) is None


@pytest.mark.usefixtures("zha_not_proven")
async def test_the_integration_page_carries_the_line(hass: HomeAssistant):
    house = await response_house(hass)
    assert house.coord.response_integration_note("zha")["kind"] == "not_proven"
    assert house.coord.response_integration_note("hue")["kind"] == "not_built"
    assert house.coord.response_integration_note("mqtt") is None
    # An integration none of whose watched devices takes commands.
    assert house.coord.response_integration_note("nothing_here") is None


@pytest.mark.usefixtures("zha_not_proven")
async def test_the_pages_carry_the_note(hass: HomeAssistant):
    house = await response_house(hass)
    page = house.coord.dashboard_device(house.porch.id)
    assert page["response_note"]["kind"] == "not_proven"
    assert page["response"] is None
    assert house.coord.dashboard_device(house.hall.id)["response_note"] is None
    assert house.coord.dashboard_integration("zha")["response_note"]["kind"] == "not_proven"


async def test_a_device_without_a_registry_entry_has_no_note(hass: HomeAssistant):
    house = await response_house(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=house.entry.entry_id, identifiers={("x", "y")})
    assert house.coord.response_note(device.id) is None
