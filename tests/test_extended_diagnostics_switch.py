# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_extended_diagnostics_switch.py, Version: 0.31.9 (2026-12-14)

"""Enable Extended Diagnostics (rule STACK-11).

One switch over every study. Off, nothing is recorded and no hardware
box can be ticked. On, Problem Sensors and Polling and Logged Errors
run, with whatever hardware is ticked; those two are no longer boxes.
A house that never set the switch is on when any box was ticked, so a
study under way goes on after the update. Share Names stays its own
switch. The same switch is on the What's New tab.
"""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.config_flow import _studiable
from custom_components.device_sentinel.const import (
    CONF_EXTENDED_DIAGNOSTICS,
    CONF_SHARE_NAMES,
    CONF_STUDY_HARDWARE,
)
from custom_components.device_sentinel.settings_heal import heal_settings
from custom_components.device_sentinel.study import (
    extended_on,
    hardware_choices,
    studied_domains,
)

from .helpers import setup_coordinator, setup_entry

ALWAYS = {"problem_polling", "logged_errors"}


async def _call(client, **message):
    await client.send_json_auto_id(message)
    return await client.receive_json()


async def _extended_screen(hass: HomeAssistant, entry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "extended"}
    )


# ------------------------------------------------- what the switch means


@pytest.mark.parametrize(
    ("options", "on"),
    [
        ({}, False),
        ({CONF_STUDY_HARDWARE: []}, False),
        ({CONF_STUDY_HARDWARE: ["Tado"]}, True),
        ({CONF_STUDY_HARDWARE: ["Logged Errors"]}, True),
        ({CONF_EXTENDED_DIAGNOSTICS: False, CONF_STUDY_HARDWARE: ["Tado"]}, False),
        ({CONF_EXTENDED_DIAGNOSTICS: True}, True),
    ],
)
def test_a_house_that_never_set_it_is_on_when_a_box_was_ticked(options, on):
    assert extended_on(options) is on


def test_off_studies_nothing_even_with_hardware_stored():
    assert studied_domains({CONF_EXTENDED_DIAGNOSTICS: False, CONF_STUDY_HARDWARE: ["Tado"]}) == set()
    assert studied_domains({}) == set()


def test_on_runs_problem_sensors_and_logged_errors_with_the_hardware_ticked():
    assert studied_domains({CONF_EXTENDED_DIAGNOSTICS: True}) == ALWAYS
    assert studied_domains({CONF_EXTENDED_DIAGNOSTICS: True, CONF_STUDY_HARDWARE: ["Tado"]}) == ALWAYS | {"tado"}


def test_an_existing_study_goes_on_after_the_update():
    """A house that had only Logged Errors ticked keeps it, and gains
    Problem Sensors and Polling, which the switch runs with it."""
    assert studied_domains({CONF_STUDY_HARDWARE: ["Logged Errors", "Tado"]}) == ALWAYS | {"tado"}


def test_the_two_old_boxes_are_not_counted_as_hardware():
    options = {CONF_STUDY_HARDWARE: ["Problem Sensors and Polling", "Tado", "Logged Errors"]}
    assert hardware_choices(options) == ["Tado"]


def test_a_switch_saved_as_text_is_put_right():
    healed, _notes = heal_settings({CONF_EXTENDED_DIAGNOSTICS: "on", CONF_STUDY_HARDWARE: []})
    assert healed[CONF_EXTENDED_DIAGNOSTICS] is True


# ---------------------------------------------------------- Configure


async def test_the_switch_comes_first_and_the_two_old_boxes_are_gone(hass: HomeAssistant):
    MockConfigEntry(domain="tado").add_to_hass(hass)
    entry = await setup_entry(hass, {CONF_STUDY_HARDWARE: ["Logged Errors"]})
    shown = await _extended_screen(hass, entry)
    fields = [str(key) for key in shown["data_schema"].schema]
    assert fields[:3] == [CONF_EXTENDED_DIAGNOSTICS, CONF_SHARE_NAMES, CONF_STUDY_HARDWARE]
    defaults = shown["data_schema"]({})
    assert defaults[CONF_EXTENDED_DIAGNOSTICS] is True
    assert defaults[CONF_STUDY_HARDWARE] == []
    offered = _studiable(hass)
    assert "Tado" in offered
    assert "Logged Errors" not in offered
    assert "Problem Sensors and Polling" not in offered


async def test_a_new_house_starts_off(hass: HomeAssistant):
    entry = await setup_entry(hass)
    shown = await _extended_screen(hass, entry)
    assert shown["data_schema"]({})[CONF_EXTENDED_DIAGNOSTICS] is False


async def test_saving_off_unticks_every_box(hass: HomeAssistant):
    MockConfigEntry(domain="tado").add_to_hass(hass)
    entry = await setup_entry(hass, {CONF_STUDY_HARDWARE: ["Tado"]})
    shown = await _extended_screen(hass, entry)
    await hass.config_entries.options.async_configure(
        shown["flow_id"], {CONF_EXTENDED_DIAGNOSTICS: False, CONF_STUDY_HARDWARE: ["Tado"]}
    )
    assert entry.options[CONF_EXTENDED_DIAGNOSTICS] is False
    assert entry.options[CONF_STUDY_HARDWARE] == []
    assert studied_domains(entry.options) == set()


async def test_saving_on_keeps_the_hardware_and_drops_the_old_boxes(hass: HomeAssistant):
    MockConfigEntry(domain="tado").add_to_hass(hass)
    entry = await setup_entry(hass, {CONF_STUDY_HARDWARE: ["Logged Errors", "Tado"]})
    shown = await _extended_screen(hass, entry)
    await hass.config_entries.options.async_configure(
        shown["flow_id"], {CONF_EXTENDED_DIAGNOSTICS: True, CONF_STUDY_HARDWARE: ["Tado"]}
    )
    assert entry.options[CONF_EXTENDED_DIAGNOSTICS] is True
    assert entry.options[CONF_STUDY_HARDWARE] == ["Tado"]
    assert studied_domains(entry.options) == ALWAYS | {"tado"}


async def test_the_coordinator_studies_what_the_switch_says(hass: HomeAssistant):
    coord = await setup_coordinator(hass, {CONF_EXTENDED_DIAGNOSTICS: True})
    assert coord.studied == ALWAYS


# ---------------------------------------------------- the What's New tab


async def test_the_whats_new_tab_shows_the_switch(hass: HomeAssistant, hass_ws_client):
    MockConfigEntry(domain="tado").add_to_hass(hass)
    await setup_coordinator(hass, {CONF_STUDY_HARDWARE: ["Logged Errors", "Tado"]})
    client = await hass_ws_client(hass)
    result = (await _call(client, type="device_sentinel/whats_new"))["result"]
    assert result["extended"] is True
    assert result["study"] == [{"label": "Tado", "on": True}]


async def test_the_whats_new_switch_off_unticks_and_refuses_a_box(hass: HomeAssistant, hass_ws_client):
    MockConfigEntry(domain="tado").add_to_hass(hass)
    coord = await setup_coordinator(hass, {CONF_STUDY_HARDWARE: ["Tado"]})
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/whats_new_switch", extended=False)
    assert reply["success"], reply
    await hass.async_block_till_done()
    assert coord.entry.options[CONF_EXTENDED_DIAGNOSTICS] is False
    assert coord.entry.options[CONF_STUDY_HARDWARE] == []
    reply = await _call(client, type="device_sentinel/whats_new_switch", study="Tado", on=True)
    assert not reply["success"]
    assert coord.entry.options[CONF_STUDY_HARDWARE] == []
    reply = await _call(client, type="device_sentinel/whats_new_switch", extended=True)
    assert reply["success"], reply
    await hass.async_block_till_done()
    assert coord.studied == ALWAYS
