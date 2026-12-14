# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_house_name.py, Version: 0.31.9 (2026-12-14)

"""House Name (rule NOTE-14).

The name alerts and the Daily Brief use, set under Notifications, so a
person who runs more than one Home Assistant can tell them apart. Left
alone it reads Device Sentinel, so nothing changes for anyone else.
"""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.device_sentinel.const import (
    CONF_BRIEF_TARGETS,
    CONF_HIGH_PRIORITY_TARGETS,
    CONF_HOUSE_NAME,
    CONF_NORMAL_PRIORITY_TARGETS,
    CONF_PERSISTENT_ENABLED,
    CONF_QUIET_ENABLED,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_REMINDER_MODE,
    CONF_REMINDER_TIME,
    CONF_REPORT_LINKS,
    REMINDER_MODE_DAILY,
    REPORT_LINKS_NONE,
)
from custom_components.device_sentinel.house_name import clean_house_name
from custom_components.device_sentinel.settings_heal import heal_settings

from tests.helpers import setup_coordinator, setup_entry


def _capture(hass, service="brief_mail"):
    calls = []

    async def handler(call):
        calls.append(dict(call.data))

    hass.services.async_register("notify", service, handler)
    return calls


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("Panorama", "Panorama"),
        ("  The   Lake\nHouse ", "The Lake House"),
        ("", "Device Sentinel"),
        ("   ", "Device Sentinel"),
        (None, "Device Sentinel"),
        (42, "Device Sentinel"),
        ("x" * 60, "x" * 40),
    ],
)
def test_the_name_is_kept_to_one_short_line(given, kept):
    assert clean_house_name(given) == kept


async def test_left_alone_nothing_changes(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    assert coord.house_name() == "Device Sentinel"
    assert coord._family_payload("battery", "Door is low.", False)["title"].startswith("Device Sentinel: ")


async def test_pushes_and_the_card_carry_the_name(hass: HomeAssistant):
    coord = await setup_coordinator(hass, {CONF_HOUSE_NAME: "Panorama"})
    assert coord._family_payload("battery", "Door is low.", False)["title"].startswith("Panorama: ")
    created = []
    from homeassistant.components import persistent_notification

    original = persistent_notification.async_create

    def _create(hass_, message, title=None, notification_id=None):
        created.append(title)
        return original(hass_, message, title=title, notification_id=notification_id)

    persistent_notification.async_create = _create
    try:
        coord._card_show("Something to see.")
    finally:
        persistent_notification.async_create = original
    assert created == ["Panorama"]


async def test_the_brief_is_titled_and_headed_with_the_name(hass: HomeAssistant):
    calls = _capture(hass)
    coord = await setup_coordinator(
        hass,
        {
            CONF_REMINDER_MODE: REMINDER_MODE_DAILY,
            CONF_BRIEF_TARGETS: ["notify.brief_mail"],
            CONF_HOUSE_NAME: "Lake <House>",
        },
    )
    await coord._on_brief_time(None)
    await hass.async_block_till_done()
    (sent,) = calls
    assert sent["title"] == "Lake <House> Daily Brief"
    assert sent["message"].startswith("# Lake \\<House\\> Daily Brief")
    html = sent["data"]["html"]
    assert "<title>Lake &lt;House&gt; Daily Brief</title>" in html
    assert "<h1>Lake &lt;House&gt; Daily Brief</h1>" in html


def test_a_name_saved_as_anything_but_text_is_healed():
    healed, changed = heal_settings({CONF_HOUSE_NAME: ["Panorama"]})
    assert CONF_HOUSE_NAME not in healed and changed
    healed, changed = heal_settings({CONF_HOUSE_NAME: "Panorama"})
    assert healed[CONF_HOUSE_NAME] == "Panorama" and not changed


async def test_the_notifications_screen_saves_it_tidied(hass: HomeAssistant):
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "notifications"})
    assert result["type"] is FlowResultType.FORM
    keys = [str(marker) for marker in result["data_schema"].schema]
    assert keys[0] == CONF_HOUSE_NAME
    result = await hass.config_entries.options.async_configure(result["flow_id"], {
        CONF_HOUSE_NAME: "  Panorama  ",
        "instant": {CONF_HIGH_PRIORITY_TARGETS: [], CONF_NORMAL_PRIORITY_TARGETS: [], CONF_PERSISTENT_ENABLED: True},
        "quiet": {CONF_QUIET_ENABLED: False, CONF_QUIET_START: "22:00:00", CONF_QUIET_END: "07:00:00"},
        "brief": {CONF_REMINDER_MODE: "daily", CONF_REMINDER_TIME: "07:00:00", CONF_BRIEF_TARGETS: [],
                  CONF_REPORT_LINKS: REPORT_LINKS_NONE},
    })
    assert entry.options[CONF_HOUSE_NAME] == "Panorama"
