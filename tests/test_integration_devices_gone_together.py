# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_integration_devices_gone_together.py, Version: 0.33.14 (2026-12-31)

"""An integration that loses its devices while Home Assistant keeps it
loaded is one outage (rule UP-23).

A tester's network controller restarted. Home Assistant kept its
integration loaded while its updates failed, so nothing said it was down,
and its nine devices were listed one by one."""

from __future__ import annotations

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    DATA_SYSTEM_EVENTS,
    DATA_TODO_ITEMS,
    STARTUP_GRACE_SECONDS,
    SYS_DETAIL,
    SYS_INTEGRATION_DOWN,
    SYS_INTEGRATION_UP,
    SYS_KIND,
    TODO_SUMMARY,
)
from custom_components.device_sentinel.interventions import went_together
from custom_components.device_sentinel.outage_detail import EMPTIED, parse_detail

from .helpers import register_fleet, setup_coordinator

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])
DOMAIN = "tplink_omada"


async def _house(hass: HomeAssistant, freezer, devices: int = 10, domain: str = DOMAIN):
    source = MockConfigEntry(domain=domain, title="Omada")
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    fleet = register_fleet(hass, source, devices, prefix="switch")
    coord = await setup_coordinator(hass)
    for number, (_device, entity) in enumerate(fleet):
        hass.states.async_set(entity, str(number))
    await hass.async_block_till_done()
    freezer.tick(STARTUP_GRACE_SECONDS + 60)
    await _minute(hass, coord, freezer, 1)
    return source, fleet, coord


async def _minute(hass, coord, freezer, times: int = 1):
    for _ in range(times):
        freezer.tick(60)
        await coord._on_render_tick(None)
        await hass.async_block_till_done()


async def _set(hass, fleet, value: str):
    for number, (_device, entity) in enumerate(fleet):
        hass.states.async_set(entity, value if value == "unavailable" else f"{value}{number}")
    await hass.async_block_till_done()


def _rows(coord, kind):
    return [row for row in coord.data[DATA_SYSTEM_EVENTS] if row[SYS_KIND] == kind]


def _listed(coord):
    return [(row["name"], row["problem"]) for row in coord.dashboard_brief(dt_util.now().date())["now"]]


async def test_nine_of_ten_devices_gone_are_one_problem(hass: HomeAssistant, freezer):
    source, fleet, coord = await _house(hass, freezer)
    went = dt_util.utcnow().timestamp()
    await _set(hass, fleet[:6], "unavailable")
    freezer.tick(50)
    await _set(hass, fleet[6:9], "unavailable")
    await _minute(hass, coord, freezer, 6)
    (down,) = _rows(coord, SYS_INTEGRATION_DOWN)
    assert parse_detail(down[SYS_DETAIL]) == (source.entry_id, None, EMPTIED)
    assert down["when"] == pytest.approx(went, abs=1), "dated from when the first went"
    (row,) = _listed(coord)
    assert row == (DOMAIN, "Integration down")
    (item,) = coord.data[DATA_TODO_ITEMS]
    assert item[TODO_SUMMARY].endswith("9 of 10 total devices unavailable"), item
    assert not [i for i in coord.incident_rows() if i["event"] == "opened"], "none is listed on its own"
    assert coord._system_event_sentence(down).startswith("The ")

    await _set(hass, fleet[:9], "back")
    await _minute(hass, coord, freezer, 1)
    (up,) = _rows(coord, SYS_INTEGRATION_UP)
    await _minute(hass, coord, freezer, 5)
    assert _listed(coord) == [] and len(_rows(coord, SYS_INTEGRATION_DOWN)) == 1
    # What the outage took is not a drop-out of each device's own.
    assert coord.data.get("short_drops") in (None, [])


async def test_a_device_that_stays_away_is_listed_after_it(hass: HomeAssistant, freezer):
    _source, fleet, coord = await _house(hass, freezer)
    await _set(hass, fleet, "unavailable")
    await _minute(hass, coord, freezer, 4)
    await _set(hass, fleet[1:], "back")
    await _minute(hass, coord, freezer, 6)
    assert len(_rows(coord, SYS_INTEGRATION_UP)) == 1
    (row,) = _listed(coord)
    assert row[0] == "switch 0", row


async def test_a_few_of_many_are_each_their_own(hass: HomeAssistant, freezer):
    """A power strip switched off takes three of ten."""
    _source, fleet, coord = await _house(hass, freezer)
    await _set(hass, fleet[:3], "unavailable")
    await _minute(hass, coord, freezer, 6)
    assert _rows(coord, SYS_INTEGRATION_DOWN) == []
    assert sorted(name for name, _problem in _listed(coord)) == ["switch 0", "switch 1", "switch 2"]


async def test_devices_away_for_long_do_not_make_an_outage_or_hold_one_open(hass: HomeAssistant, freezer):
    _source, fleet, coord = await _house(hass, freezer)
    for gone in fleet[:6]:
        await _set(hass, [gone], "unavailable")
        await _minute(hass, coord, freezer, 6)
    assert _rows(coord, SYS_INTEGRATION_DOWN) == [], "one at a time is not together"
    await _minute(hass, coord, freezer, 30)
    await _set(hass, fleet[6:], "unavailable")
    await _minute(hass, coord, freezer, 4)
    assert len(_rows(coord, SYS_INTEGRATION_DOWN)) == 1, "the four that were up went together"
    await _set(hass, fleet[6:], "back")
    await _minute(hass, coord, freezer, 5)
    assert len(_rows(coord, SYS_INTEGRATION_UP)) == 1, "the six away before it do not keep it open"
    assert len(_listed(coord)) == 6


async def test_a_short_loss_says_nothing(hass: HomeAssistant, freezer):
    _source, fleet, coord = await _house(hass, freezer)
    await _set(hass, fleet, "unavailable")
    freezer.tick(40)
    await coord._on_render_tick(None)
    await _set(hass, fleet, "back")
    await _minute(hass, coord, freezer, 5)
    assert _rows(coord, SYS_INTEGRATION_DOWN) == [] and _listed(coord) == []


async def test_it_becomes_a_failure_when_the_integration_fails(hass: HomeAssistant, freezer):
    source, fleet, coord = await _house(hass, freezer)
    await _set(hass, fleet, "unavailable")
    await _minute(hass, coord, freezer, 3)
    source.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    await _minute(hass, coord, freezer, 3)
    (down,) = _rows(coord, SYS_INTEGRATION_DOWN)
    assert parse_detail(down[SYS_DETAIL])[2] == "failed"
    source.mock_state(hass, ConfigEntryState.LOADED)
    await _set(hass, fleet, "back")
    await _minute(hass, coord, freezer, 5)
    assert len(_rows(coord, SYS_INTEGRATION_UP)) == 1 and _listed(coord) == []


async def test_a_restart_in_the_middle_keeps_the_one_outage(hass: HomeAssistant, freezer):
    _source, fleet, coord = await _house(hass, freezer)
    await _set(hass, fleet, "unavailable")
    await _minute(hass, coord, freezer, 4)
    assert len(_rows(coord, SYS_INTEGRATION_DOWN)) == 1
    for held in (coord._integration_told, coord._integration_detail, coord._entry_down_at, coord._entry_seen_loaded):
        held.clear()
    coord._integration_resumed = False
    coord._started_at = dt_util.utcnow().timestamp()
    await _minute(hass, coord, freezer, 8)
    assert len(_rows(coord, SYS_INTEGRATION_DOWN)) == 1 and _rows(coord, SYS_INTEGRATION_UP) == []
    await _set(hass, fleet, "back")
    await _minute(hass, coord, freezer, 5)
    assert len(_rows(coord, SYS_INTEGRATION_UP)) == 1


@pytest.mark.parametrize("domain, one_problem", [("esphome", False), ("synology_dsm", False), ("tplink_omada", True)])
async def test_an_entry_that_is_one_device_is_named_as_its_device(hass: HomeAssistant, freezer, domain, one_problem):
    """Home Assistant marks an integration whose entry is one device. An
    ESPHome device with three parts that is unplugged is not ESPHome down."""
    from homeassistant.loader import async_get_integration

    await async_get_integration(hass, domain)
    _source, fleet, coord = await _house(hass, freezer, 4, domain=domain)
    await _set(hass, fleet, "unavailable")
    await _minute(hass, coord, freezer, 8)
    assert len(_rows(coord, SYS_INTEGRATION_DOWN)) == int(one_problem)
    assert len(_listed(coord)) == (1 if one_problem else 4)


@pytest.mark.skipif(
    not hasattr(dr.DeviceRegistry, "async_get_or_create_child"), reason="child devices arrived in Home Assistant 2026.9")
@pytest.mark.parametrize("others, one_problem", [(0, False), (2, True)])
async def test_a_power_strip_and_its_sockets_are_one_device(hass: HomeAssistant, freezer, others, one_problem):
    """Its sockets are child devices: the strip is one device that went,
    and two more make three."""
    from homeassistant.helpers import entity_registry as er

    source, fleet, coord = await _house(hass, freezer, 1 + others)
    registry, sockets = dr.async_get(hass), []
    for number in range(4):
        child = registry.async_get_or_create_child(
            config_entry_id=source.entry_id, identifiers={(DOMAIN, f"socket{number}")}, name=f"Socket {number}",
            parent_device_id=fleet[0][0].id)
        entity = er.async_get(hass).async_get_or_create(
            "sensor", DOMAIN, f"socket{number}", device_id=child.id, config_entry=source).entity_id
        hass.states.async_set(entity, "1")
        sockets.append((child, entity))
    await hass.async_block_till_done()
    await _minute(hass, coord, freezer, 3)
    assert all(child.id in coord._watched for child, _entity in sockets)
    await _set(hass, fleet + sockets, "unavailable")
    await _minute(hass, coord, freezer, 8)
    assert len(_rows(coord, SYS_INTEGRATION_DOWN)) == int(one_problem)


@pytest.mark.parametrize(("moments", "total", "expected"), [
    ([], 5, None),
    ([0, 1], 2, None),
    ([0, 1, 56], 3, (0, 56)),
    ([0, 1, 56], 4, None),
    ([0, 0, 0, 0], 5, (0, 0)),
    # Two away for a day and one that fails now.
    ([0, 0, 86400], 3, None),
    # Three away for a day, four go now.
    ([0, 0, 0, 86400, 86400, 86400, 86410], 7, (86400, 86410)),
    # One that goes later on its own does not hide the loss before it.
    ([1000, 1001, 1002, 1003, 2000], 5, (1000, 1003)),
    # Spread over more than five minutes.
    ([0, 200, 400], 3, None),
])
def test_what_going_together_means(moments, total, expected, expected_lingering_timers):
    assert went_together([float(at) for at in moments], total) == expected
