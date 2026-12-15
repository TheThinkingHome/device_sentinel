# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_storage_big_numbers.py, Version: 0.31.10 (2026-12-15)

"""A whole number too large to save, kept as a decimal as it is read
(rule STOR-08).

Home Assistant's Store reads a whole number beyond 64 bits from a file
without complaint and then refuses to write it, so every later save of
that file failed.
"""

from __future__ import annotations

import logging

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.json import json_bytes

from custom_components.device_sentinel.big_numbers import fit_numbers
from custom_components.device_sentinel.const import DATA_DEVICES, STORAGE_KEY

from .helpers import register_device, setup_coordinator
from .outage_helpers import PIN, arm, restart

BIG = 10**20


def test_home_assistants_writer_refuses_one():
    with pytest.raises(TypeError):
        json_bytes({"x": BIG})


def test_each_is_kept_as_a_decimal_and_nothing_else_changes(caplog):
    caplog.set_level(logging.WARNING)
    node = {"a": BIG, "b": [1, -BIG, {"c": 2**63}], "d": 2**63 - 1, "e": -(2**63), "f": True, "g": 1e308, "h": 10**400}
    assert fit_numbers(node, "the test file") == 4
    assert node == {"a": 1e20, "b": [1, -1e20, {"c": float(2**63)}], "d": 2**63 - 1, "e": -(2**63),
                    "f": True, "g": 1e308, "h": None}
    json_bytes(node)
    assert "the test file held 4 whole numbers too large to save" in caplog.text


def test_nothing_to_put_right_says_nothing(caplog):
    caplog.set_level(logging.WARNING)
    assert fit_numbers({"a": [1, 2.5, "x", None]}, "x") == 0
    assert fit_numbers(None, "x") == 0
    assert caplog.text == ""


async def test_a_main_file_holding_one_saves_again(hass: HomeAssistant, hass_storage, freezer):
    freezer.move_to(PIN)
    device, eids = register_device(hass, "big1", entity_count=1)
    coord = await setup_coordinator(hass)
    arm(coord, device.id)
    hass.states.async_set(eids[0], "21.5")
    await hass.async_block_till_done()
    await coord._save_main()
    assert device.id in hass_storage[STORAGE_KEY]["data"][DATA_DEVICES]

    def damage():
        hass_storage[STORAGE_KEY]["data"][DATA_DEVICES][device.id]["hand_edited"] = BIG

    coord = await restart(hass, freezer, before_setup=damage)
    coord.data[DATA_DEVICES][device.id]["after_the_start"] = 7
    await coord._save_main()
    saved = hass_storage[STORAGE_KEY]["data"][DATA_DEVICES][device.id]
    assert saved["hand_edited"] == 1e20
    assert saved["after_the_start"] == 7
