# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_slow_reporting_card.py, Version: 0.30.14 (2026-11-29)

"""Slow Reporting Devices leaves off a device its link sensor speaks
for (rule REC-06).

A tester's ten Lightwave dimmers, used once or twice a week, stayed on
the card after their Connected sensors began clearing them. A device
whose link sensor reads connected is never called frozen, so the card's
Mute freeze offered nothing. Such a device is left off, as an awake
ESPHome device is, unless a frozen verdict stands. A device whose link
sensor is switched off is judged by the freeze rule, so the card still
offers it the mute.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DEV_FROZEN_CATEGORY,
    FREEZE_CATEGORY_FROZEN,
)

from .outage_helpers import arm
from .test_lightwave_connectivity import _house

DAY = 86400.0


async def test_a_connected_lightwave_dimmer_is_left_off(hass: HomeAssistant, freezer):
    coord, dev, _ids, _records = await _house(hass, freezer)
    arm(coord, dev["light"].id, rhythm=3 * DAY)
    arm(coord, dev["radio"].id, rhythm=3 * DAY)
    assert not coord._slow_reporter(dev["light"].id)
    assert not coord._slow_reporter(dev["radio"].id)


async def test_a_frozen_verdict_standing_keeps_it_on(hass: HomeAssistant, freezer):
    coord, dev, _ids, _records = await _house(hass, freezer)
    arm(coord, dev["light"].id, rhythm=3 * DAY)
    coord.data[DATA_DEVICES][dev["light"].id][DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_FROZEN
    assert coord._slow_reporter(dev["light"].id)


async def test_with_its_link_sensor_switched_off_it_is_offered(hass: HomeAssistant, freezer):
    coord, dev, _ids, _records = await _house(hass, freezer, link_on=False)
    arm(coord, dev["light"].id, rhythm=3 * DAY)
    assert coord._slow_reporter(dev["light"].id)


async def test_a_quiet_dimmer_with_its_link_off_reading_is_offered(hass: HomeAssistant, freezer):
    """A link sensor reading off says the device is gone, not working:
    the freeze rule stands, so the card offers the mute."""
    coord, dev, ids, _records = await _house(hass, freezer)
    hass.states.async_set(ids["link"], "off")
    await hass.async_block_till_done()
    arm(coord, dev["light"].id, rhythm=3 * DAY)
    assert coord._slow_reporter(dev["light"].id)
