# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_battery_low_at.py, Version: 0.31.3 (2026-12-10)

"""A device's own low battery line, the Low at row (rule BAT-03).

Set with the pencil on the device page, it decides that device alone,
over its battery type's line; clearing it puts the device back on its
type's line. It lives in the answers file and goes with its device.
"""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import DEV_BATTERY_LOW

from .helpers import registry_settled, setup_coordinator


async def _cell(hass: HomeAssistant, uid: str, binary: bool = False):
    source = MockConfigEntry(domain="test", title="Source")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("test", uid)}, name=uid,
    )
    domain = "binary_sensor" if binary else "sensor"
    entity = er.async_get(hass).async_get_or_create(
        domain, "test", f"{uid}_battery", device_id=device.id, config_entry=source,
        original_device_class="battery", suggested_object_id=f"{uid}_battery",
    ).entity_id
    if binary:
        hass.states.async_set(entity, "off", {"device_class": "battery"})
    else:
        hass.states.async_set(entity, "90", {"device_class": "battery", "unit_of_measurement": "%"})
    return device, entity


async def _read(hass, coord, device, entity, level):
    hass.states.async_set(entity, str(level), {"device_class": "battery", "unit_of_measurement": "%"})
    await hass.async_block_till_done()
    return bool(coord.data["devices"][device.id].get(DEV_BATTERY_LOW))


async def _house(hass: HomeAssistant, *uids: str):
    cells = [await _cell(hass, uid) for uid in uids]
    coord = await setup_coordinator(hass)
    await registry_settled(hass)
    coord._grace_until = 0.0
    return coord, cells


async def test_a_device_is_judged_by_its_own_line_and_its_twin_by_its_type(hass: HomeAssistant):
    coord, [(door, d_eid), (twin, t_eid)] = await _house(hass, "door", "twin")
    coord.page_set_power(door.id, "AAA", 2)
    coord.page_set_power(twin.id, "AAA", 2)
    coord.page_set_low_at(door.id, 30)
    assert coord.threshold_for(door.id) == 30.0
    assert coord.threshold_for(twin.id) == 10.0, "the line decides this device alone"
    assert await _read(hass, coord, door, d_eid, 28)
    assert not await _read(hass, coord, twin, t_eid, 28)


async def test_a_line_raised_over_the_level_makes_it_low_at_once(hass: HomeAssistant):
    coord, [(door, eid)] = await _house(hass, "door_up")
    coord.page_set_power(door.id, "AAA", 2)
    assert not await _read(hass, coord, door, eid, 25)
    coord.page_set_low_at(door.id, 30)
    await hass.async_block_till_done()
    assert coord.data["devices"][door.id].get(DEV_BATTERY_LOW), "judged again at once, not at its next report"


async def test_a_line_lowered_under_a_low_cell_clears_it_at_once(hass: HomeAssistant):
    """A cell low at 18% as a type not known (20%) is not low once its own
    line is 15%: the lower line judges it alone, at once, as a line lowered
    in settings does (rule BAT-03)."""
    coord, [(door, eid)] = await _house(hass, "door_down")
    assert await _read(hass, coord, door, eid, 18)
    coord.page_set_low_at(door.id, 15)
    await hass.async_block_till_done()
    assert not coord.data["devices"][door.id].get(DEV_BATTERY_LOW)
    assert await _read(hass, coord, door, eid, 15)
    assert await _read(hass, coord, door, eid, 18), "back to the sticky rule under its own line"


async def test_clearing_the_line_puts_it_back_on_its_type(hass: HomeAssistant):
    coord, [(door, _)] = await _house(hass, "door_clear")
    coord.page_set_power(door.id, "AAA", 2)
    coord.page_set_low_at(door.id, 30)
    coord.page_set_low_at(door.id, None)
    assert coord.device_low_at(door.id) is None
    assert coord.threshold_for(door.id) == 10.0
    view = coord.low_at_view(door.id)
    assert view == {"percent": 10.0, "own": False, "type_line": 10.0, "group": "alkaline"}


async def test_the_page_shows_its_own_line_beside_its_type(hass: HomeAssistant):
    coord, [(door, _)] = await _house(hass, "door_page")
    coord.page_set_power(door.id, "AAA", 2)
    coord.page_set_low_at(door.id, 15)
    page = coord.dashboard_device(door.id)
    assert page["identity"]["low_at"] == {"percent": 15, "own": True, "type_line": 10.0, "group": "alkaline"}


@pytest.mark.parametrize("bad", [0, 100, -1, 12.5, True, "15", float("nan")])
async def test_a_line_outside_1_to_99_or_not_whole_is_refused(hass: HomeAssistant, bad):
    coord, [(door, _)] = await _house(hass, f"door_bad_{abs(hash(str(bad)))}")
    with pytest.raises(ValueError):
        coord.page_set_low_at(door.id, bad)
    assert coord.device_low_at(door.id) is None


async def test_a_device_without_a_battery_percentage_takes_no_line(hass: HomeAssistant):
    lamp, _ = await _cell(hass, "lamp_on_off", binary=True)
    source = MockConfigEntry(domain="test", title="Plain")
    source.add_to_hass(hass)
    plug = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("test", "plug")}, name="plug",
    )
    coord = await setup_coordinator(hass)
    await registry_settled(hass)
    for device in (lamp, plug):
        assert coord.low_at_view(device.id) is None, "no Low at row"
        with pytest.raises(ValueError):
            coord.page_set_low_at(device.id, 20)


async def test_the_line_is_saved_read_back_and_a_bad_one_dropped(hass: HomeAssistant):
    coord, [(door, _)] = await _house(hass, "door_file")
    coord.page_set_low_at(door.id, 25)
    payload = coord._answers_payload()
    assert payload["low_at"][door.id]["percent"] == 25
    when = "2026-12-10T12:00:00+00:00"
    dropped = coord._low_at_read({
        "a": {"percent": 15, "set": when},
        "b": {"percent": 0, "set": when}, "c": {"percent": 100, "set": when},
        "d": {"percent": True, "set": when}, "e": {"percent": 12.5, "set": when},
        "f": {"percent": 15}, "g": "15",
    })
    assert dropped == 6
    assert coord.device_low_at("a") == 15 and coord.device_low_at("b") is None
    assert coord._low_at_read("not a table") == 1 and coord.device_low_at("a") is None
    assert coord._low_at_read(None) == 0


async def test_a_house_with_no_line_keeps_the_file_an_older_release_wrote(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    assert "low_at" not in coord._answers_payload()


async def test_the_line_goes_with_its_device(hass: HomeAssistant):
    coord, [(door, _)] = await _house(hass, "door_gone")
    coord.page_set_low_at(door.id, 25)
    coord.data["devices"].pop(door.id, None)
    dr.async_get(hass).async_remove_device(door.id)
    coord._settle_low_at()
    assert coord.device_low_at(door.id) is None
