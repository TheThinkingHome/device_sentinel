"""A device that has never reported for two weeks gets a Recommendations
card, beside its Problem List row (rule REC-15).

# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
# File: test_never_reported_card.py, Version: 0.30.13 (2026-11-28)
# Copyright (C) 2026 James Lander
# SPDX-License-Identifier: GPL-3.0-or-later

Seen on a tester's house: nine devices had read "never reported" for
five weeks, a row each, every day. They may be paired but dead, or never
meant to speak; the card asks a person to check each one or exclude it.
"""

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    CONF_EXCLUDED_DEVICES,
    DATA_DEVICES,
    DEV_FIRST_OBSERVED,
    DEV_FROZEN_CATEGORY,
    DEV_WATCHED_FROM,
    FREEZE_CATEGORY_NEVER_REPORTED,
)
from custom_components.device_sentinel.device_recommendations import card_rank

from .helpers import register_device, setup_coordinator


def _card(coord):
    return next((c for c in coord.device_recommendations() if c["kind"] == "never_reported"), None)


async def test_two_weeks_silent_gets_the_card_and_less_does_not(hass: HomeAssistant):
    old, _ = register_device(hass, "n1", name="Remote Old")
    new, _ = register_device(hass, "n2", name="Remote New")
    coord = await setup_coordinator(hass)
    now = dt_util.utcnow()
    for device, days in ((old, 20), (new, 10)):
        record = coord.data[DATA_DEVICES][device.id]
        record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_NEVER_REPORTED
        record[DEV_FIRST_OBSERVED] = (now - timedelta(days=days)).isoformat()
    card = _card(coord)
    assert card is not None
    assert [row["device_id"] for row in card["devices"]] == [old.id]
    assert card["title"] == "Devices That Have Never Reported"


async def test_watched_again_counts_from_then(hass: HomeAssistant):
    """A device excluded and watched again counts its two weeks from its
    return, not from when it was first seen (rule WATCH-08)."""
    device, _ = register_device(hass, "n3", name="Remote Back")
    coord = await setup_coordinator(hass)
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_NEVER_REPORTED
    record[DEV_FIRST_OBSERVED] = (dt_util.utcnow() - timedelta(days=60)).isoformat()
    record[DEV_WATCHED_FROM] = (dt_util.utcnow() - timedelta(days=3)).timestamp()
    assert _card(coord) is None


async def test_a_device_that_reported_has_no_card(hass: HomeAssistant):
    device, _ = register_device(hass, "n4", name="Remote Fine")
    coord = await setup_coordinator(hass)
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_FIRST_OBSERVED] = (dt_util.utcnow() - timedelta(days=60)).isoformat()
    assert _card(coord) is None


async def test_it_ranks_before_slow_reporters(hass: HomeAssistant):
    assert card_rank("never_reported") < card_rank("slow")


async def test_excluding_from_the_card_says_where(hass: HomeAssistant, hass_ws_client):
    device, _ = register_device(hass, "n5", name="Remote Gone")
    coord = await setup_coordinator(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({
        "type": "device_sentinel/device_exclude", "device_id": device.id, "on": True, "source": "recommendations",
    })
    reply = await client.receive_json()
    assert reply["success"], reply
    await hass.async_block_till_done()
    assert device.id in coord.entry.options.get(CONF_EXCLUDED_DEVICES, [])
