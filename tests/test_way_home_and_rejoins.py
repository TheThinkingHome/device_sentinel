# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_way_home_and_rejoins.py, Version: 0.33.14 (2026-12-31)

"""What Its Way Home says of each device on a route (rule DEV-21), and
the devices that keep rejoining, in the Daily Brief (rule BRIEF-20)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_INCIDENTS,
    DATA_SHORT_DROPS,
    REJOIN_HELP,
    REJOINED_OFTEN,
    STACK_Z2M,
)

from .test_network_hours import _event, _house

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
HALL = "0x00bb"


def _drop(device_id: str, went: float, length: float = 400.0) -> dict:
    return {"device_id": device_id, "went": went, "length": length, "window": 1800.0, "signal_went": None, "signal_back": None, "signal_usual": None}


def _frozen(device_id: str, when: float, event: str = "opened", **more) -> dict:
    return {"device_id": device_id, "name": "Hall Light", "kind": "frozen", "event": event, "when": when, "cause": None,
            "superseded": False, "duration": None, "since": when, "signal": None, "windows": None, "volts": None, **more}


async def test_a_route_says_what_each_device_is_and_what_went_wrong(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    hall, now = house.hall.id, dt_util.utcnow().timestamp()
    house.coord._paths_keep(STACK_Z2M, now, {HALL: [["", 132]]})
    route = house.coord.device_route(hall)
    assert route["self"] == {
        "name": "Hall Light", "type": house.coord.type_words(hall), "now": [], "drops": 0, "stopped": 0, "rejoined": 0}
    assert route["days"] == 7 and route["path"][-1]["home"] and "type" not in route["path"][-1]

    house.coord.data[DATA_SHORT_DROPS] = [
        _drop(hall, now - 3600), _drop(hall, now - 6 * 86400, 9000.0), _drop(hall, now - 8 * 86400), _drop("another", now), {"device_id": hall, "went": "?"}, None]
    house.coord.data[DATA_INCIDENTS] = [
        _frozen(hall, now - 9 * 86400), _frozen(hall, now - 86400), _frozen(hall, now - 80000, "resolved"),
        _frozen(hall, now - 7200, superseded=True), {**_frozen(hall, now - 60), "kind": "unavailable"}]
    for _ in range(3):
        _event(house, "device_announce")
    said = house.coord.device_route(hall)["self"]
    assert (said["drops"], said["stopped"], said["rejoined"]) == (2, 1, 3)


async def test_a_count_that_cannot_be_read_costs_only_itself(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    house = await _house(hass, freezer)
    hall, now = house.hall.id, dt_util.utcnow().timestamp()
    house.coord._paths_keep(STACK_Z2M, now, {HALL: [["", 132]]})
    house.coord.data[DATA_SHORT_DROPS] = [_drop(hall, now - 3600)]

    def broken(*_args):
        raise ValueError("odd")

    for name in ("incident_rows", "type_words", "_problem_groups_by_device", "_way_rejoined"):
        monkeypatch.setattr(house.coord, name, broken)
    said = house.coord.device_route(hall)["self"]
    assert said["drops"] == 1 and said["type"] is None and said["stopped"] == said["rejoined"] == 0 and said["now"] == []


async def test_a_device_that_keeps_rejoining_is_in_the_brief(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    today = dt_util.now().date()
    for _ in range(REJOINED_OFTEN - 1):
        _event(house, "device_announce")
    assert house.coord.rejoin_rows() == []
    _event(house, "device_announce")
    (row,) = house.coord.rejoin_rows()
    assert row == {"device_id": house.hall.id, "name": "Hall Light", "network": "Zigbee2MQTT", "times": REJOINED_OFTEN, "before": 0}
    section = house.coord._rejoining_section()
    assert section[0] == "## Devices That Keep Rejoining" and REJOIN_HELP in section
    assert any(f"| Zigbee2MQTT | 0 | {REJOINED_OFTEN} |" in line and "Hall Light" in line for line in section)
    assert house.coord.dashboard_brief(today)["rejoins"] == {"rows": [row], "help": REJOIN_HELP}

    # The day after, it is yesterday's; the day after that, gone.
    freezer.tick(timedelta(days=1))
    (row,) = house.coord.rejoin_rows()
    assert (row["before"], row["times"]) == (REJOINED_OFTEN, 0)
    assert house.coord.dashboard_brief(today)["rejoins"]["rows"][0]["times"] == REJOINED_OFTEN, "a day gone by keeps its own"
    freezer.tick(timedelta(days=1))
    assert house.coord.rejoin_rows() == [] and house.coord._rejoining_section() == []


async def test_muted_or_switched_off_it_is_left_out(hass: HomeAssistant, mqtt_mock, freezer, monkeypatch):
    house = await _house(hass, freezer)
    for _ in range(REJOINED_OFTEN):
        _event(house, "device_announce")
    assert house.coord.rejoin_rows()
    monkeypatch.setattr(house.coord, "_signal_muted", lambda _device: True)
    assert house.coord.rejoin_rows() == []
    monkeypatch.undo()
    monkeypatch.setattr(house.coord, "_muted_devices", {house.hall.id})
    assert house.coord.rejoin_rows() == []
    monkeypatch.undo()
    monkeypatch.setattr(house.coord, "network_health_on", lambda: False)
    assert house.coord.rejoin_rows() == [] and house.coord.device_route(house.hall.id) is None


async def test_the_written_brief_has_the_section_after_the_short_drop_outs(hass: HomeAssistant, mqtt_mock, freezer, tmp_path):
    from pathlib import Path

    from .helpers import write_reports

    house = await _house(hass, freezer)
    for _ in range(REJOINED_OFTEN):
        _event(house, "device_announce")
    await write_reports(hass, house.coord)
    text = next(Path(hass.config.config_dir).rglob("daily_brief*")).read_text()
    assert "Devices That Keep Rejoining" in text and text.index("Devices That Keep Rejoining") < text.index("Last 24 Hours")
