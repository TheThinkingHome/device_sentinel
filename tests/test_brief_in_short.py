# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_brief_in_short.py, Version: 0.31.3 (2026-12-10)

"""In Short is set aside from the Daily Brief (rule BRIEF-02).

Two testers called it a wall of text: its sentences, written to be read
aloud, run together in an email. Until it reads well there, the brief,
emailed and saved, goes from its scope line to Now. A restore notice,
which In Short led with, still leads the brief.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    CONF_BRIEF_TARGETS,
    CONF_REMINDER_MODE,
    REMINDER_MODE_DAILY,
)
from tests.helpers import setup_coordinator
from tests.test_brief_email import _capture

from .helpers import write_reports


async def test_the_emailed_brief_has_no_in_short(hass: HomeAssistant):
    calls = _capture(hass)
    coord = await setup_coordinator(
        hass, {CONF_REMINDER_MODE: REMINDER_MODE_DAILY, CONF_BRIEF_TARGETS: ["notify.brief_mail"]},
    )
    await coord._on_brief_time(None)
    await hass.async_block_till_done()
    sent = calls[0]
    assert "In Short" not in sent["message"]
    assert "In Short" not in sent["data"]["html"]
    assert sent["message"].index("## Now") < sent["message"].index("## Last 24 Hours")


async def test_a_restore_still_leads_the_brief(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    coord._restored_from = dt_util.utcnow().timestamp() - 200000.0
    await coord._announce_restore()
    await write_reports(hass, coord, "test")
    path = coord.hass.config.path("device_sentinel", "daily_brief.html")
    page = await hass.async_add_executor_job(_read, path)
    assert "could not read its storage file" in page
    assert page.index("could not read its storage file") < page.index("<h2>Now</h2>")
    assert "In Short" not in page


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()
