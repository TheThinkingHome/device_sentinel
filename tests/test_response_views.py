# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_views.py, Version: 0.33.2 (2026-12-28)

"""Where response times show: the device page, Signal Trends, the Daily
Brief and the Networks tab (rule SIG-25)."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import DATA_DEVICES, DEV_RESPONSE
from custom_components.device_sentinel.response_days import new_block

from .helpers import register_device, setup_coordinator


def _yesterday() -> str:
    return (dt_util.now().date() - timedelta(days=1)).isoformat()


def _day(back: int) -> str:
    return (dt_util.now().date() - timedelta(days=back)).isoformat()


def _measured(coord, device_id: str, *, slow_yesterday: int = 0, none_yesterday: int = 0, max_ms: float = 5800.0) -> None:
    """Ten ordinary days of 400 ms, then yesterday."""
    rows = [[_day(back), 400.0, 900.0, 6, 6, 0, 0] for back in range(11, 1, -1)]
    rows.append([_yesterday(), 420.0, max_ms, 9, 9 - none_yesterday, slow_yesterday, none_yesterday])
    block = new_block(dt_util.now().date().isoformat())
    block["days"] = rows
    coord.data[DATA_DEVICES][device_id][DEV_RESPONSE] = block


async def test_the_brief_names_a_slow_device(hass: HomeAssistant):
    hall, _ = register_device(hass, "hall", "Hall Light")
    porch, _ = register_device(hass, "porch", "Porch Light")
    calm, _ = register_device(hass, "calm", "Calm Light")
    coord = await setup_coordinator(hass)
    _measured(coord, hall.id, slow_yesterday=6)
    _measured(coord, porch.id, none_yesterday=2)
    _measured(coord, calm.id, slow_yesterday=2)  # two slow: not a slow day
    lines = coord._slow_to_respond_section()
    assert lines[0] == "## Slow to Respond"
    text = "\n".join(lines)
    assert "was slow to respond 6 times yesterday (up to 5.8 s; usually 400 ms)." in text
    assert "did not respond to 2 commands yesterday." in text
    assert "Calm Light" not in text
    assert text.index("Hall Light") < text.index("Porch Light")


async def test_slow_and_missed_on_one_line(hass: HomeAssistant):
    hall, _ = register_device(hass, "hall", "Hall Light")
    coord = await setup_coordinator(hass)
    _measured(coord, hall.id, slow_yesterday=1, none_yesterday=1, max_ms=640.0)
    text = "\n".join(coord._slow_to_respond_section())
    assert "was slow to respond once yesterday (up to 640 ms; usually 400 ms) and did not respond to 1 command." in text


async def test_a_muted_device_is_left_out_of_the_brief(hass: HomeAssistant):
    hall, _ = register_device(hass, "hall", "Hall Light")
    coord = await setup_coordinator(hass)
    _measured(coord, hall.id, slow_yesterday=6)
    coord._muted_devices[hall.id] = "device"
    assert coord._slow_to_respond_section() == []


async def test_no_slow_device_no_section(hass: HomeAssistant):
    hall, _ = register_device(hass, "hall", "Hall Light")
    coord = await setup_coordinator(hass)
    assert coord._slow_to_respond_section() == []
    _measured(coord, hall.id)
    assert coord._slow_to_respond_section() == []


async def test_the_device_page_lays_the_days_out_one_slot_each(hass: HomeAssistant):
    """From the first recorded day to today, a day without a command empty."""
    hall, _ = register_device(hass, "hall", "Hall Light")
    coord = await setup_coordinator(hass)
    assert coord.response_page(hall.id) is None
    block = new_block(dt_util.now().date().isoformat())
    block["days"] = [[_day(5), 400.0, 900.0, 6, 6, 0, 0], [_yesterday(), 410.0, 7000.0, 8, 7, 3, 1]]
    block["today"].update({"n": 2, "ok": 1, "none": 1})
    coord.data[DATA_DEVICES][hall.id][DEV_RESPONSE] = block
    page = coord.response_page(hall.id)
    assert page["first"] == _day(5)
    assert page["commands"] == [6, 0, 0, 0, 8, 2]
    assert page["slowed"] == [0, 0, 0, 0, 3, 0]
    assert page["missed"] == [0, 0, 0, 0, 1, 1]
    assert page["usual"] == [400.0, None, None, None, 410.0, None]
    assert page["window"] == {"commands": 16, "slow": 3, "missed": 2}
    assert page["learning"] is True
    assert page["learned"] == 14


async def test_the_week_ends_today_and_the_days_before_it_are_apart(hass: HomeAssistant):
    hall, _ = register_device(hass, "hall", "Hall Light")
    coord = await setup_coordinator(hass)
    block = new_block(dt_util.now().date().isoformat())
    # Seven days back is outside the week that ends today.
    block["days"] = [[_day(back), 400.0, 900.0, 10, 9, 0, 1] for back in range(9, 0, -1)]
    coord.data[DATA_DEVICES][hall.id][DEV_RESPONSE] = block
    page = coord.response_page(hall.id)
    assert page["window"] == {"commands": 60, "slow": 0, "missed": 6}
    assert page["before"] == {"commands": 30, "slow": 0, "missed": 3}
    assert page["before_days"] == 3


async def test_signal_trends_carries_the_response_column(hass: HomeAssistant):
    hall, _ = register_device(hass, "hall", "Hall Light")
    coord = await setup_coordinator(hass)
    assert coord._trend_response(hall.id) is None
    _measured(coord, hall.id, slow_yesterday=4, none_yesterday=1)
    column = coord._trend_response(hall.id)
    assert column == {"usual_ms": 400.0, "learning": False, "commands": 39, "slow": 4, "missed": 1}


async def test_a_network_says_when_its_devices_are_slow_together(hass: HomeAssistant):
    ids = []
    for index in range(8):
        device, _ = register_device(hass, f"d{index}", f"Device {index}")
        ids.append(device.id)
    coord = await setup_coordinator(hass)
    for device_id in ids:
        _measured(coord, device_id)
    assert coord.network_slow_response(ids) is None
    for device_id in ids[:2]:
        _measured(coord, device_id, slow_yesterday=3)
    assert coord.network_slow_response(ids) is None  # two: fewer than three
    _measured(coord, ids[2], none_yesterday=1)
    assert coord.network_slow_response(ids) == {"day": _yesterday(), "slow": 3, "measured": 8}
    notice = coord._slow_notice(ids)[0]
    assert notice["title"] == "3 of its 8 measured devices were slow to respond yesterday."


async def test_a_quarter_is_needed_on_a_big_network(hass: HomeAssistant):
    ids = []
    for index in range(16):
        device, _ = register_device(hass, f"d{index}", f"Device {index}")
        ids.append(device.id)
    coord = await setup_coordinator(hass)
    for index, device_id in enumerate(ids):
        _measured(coord, device_id, slow_yesterday=3 if index < 3 else 0)
    assert coord.network_slow_response(ids) is None  # three of sixteen
    _measured(coord, ids[3], slow_yesterday=3)
    assert coord.network_slow_response(ids)["slow"] == 4


async def test_with_the_setting_off_nothing_shows(hass: HomeAssistant):
    hall, _ = register_device(hass, "hall", "Hall Light")
    coord = await setup_coordinator(hass, {"measure_response": False})
    _measured(coord, hall.id, slow_yesterday=6)
    assert coord._slow_to_respond_section() == []
    assert coord.response_page(hall.id) is None
    assert coord._trend_response(hall.id) is None
    assert coord.network_slow_response([hall.id]) is None
