# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_problem_list_saves.py, Version: 0.33.4 (2026-12-28)

"""What makes a Problem List change write the files at once (rule STOR-02).

A problem that opens, closes or changes is written at once. Its words
alone are not: they are said again after a restart, so they wait for the
routine save. An item that counted the minutes since ZHA last heard a
frozen device would change its words every minute, and both files would
be written every minute for as long as it stood.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    DATA_TODO_ITEMS,
    TODO_DESCRIPTION,
    TODO_DEVICE_ID,
    TODO_KINDS,
)

from .helpers import setup_coordinator
from .outage_helpers import PIN

IEEE = "00:15:8d:00:01:02:03:04"


def _now() -> float:
    return dt_util.utcnow().timestamp()


async def _frozen(hass: HomeAssistant, freezer, domain: str, mains: bool = False):
    """A house with one device, frozen and listed, and a count of the
    times both files are written at once."""
    freezer.move_to(PIN)
    source = MockConfigEntry(domain=domain)
    source.add_to_hass(hass)
    source.mock_state(hass, ConfigEntryState.LOADED)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={(domain, IEEE)}, name="Door Hall",
    )
    entity = er.async_get(hass).async_get_or_create(
        "binary_sensor", domain, f"{IEEE}-1", device_id=device.id, config_entry=source,
    ).entity_id
    hass.states.async_set(entity, "off")
    coord = await setup_coordinator(hass)
    await hass.async_block_till_done()
    coord._grace_until = 0.0
    radio = SimpleNamespace(available=True, is_mains_powered=mains, last_seen=_now() - 120)
    if domain == "zha":
        hass.data["zha"] = SimpleNamespace(gateway_proxy=SimpleNamespace(
            device_proxies={IEEE: SimpleNamespace(device=radio)}))
    record = coord.data["devices"][device.id]
    record["daily_max"] = [3600.0] * 20
    record["last_activity"] = _now() - 40000
    writes: list[int] = []
    real = coord._save_now

    async def _counted(*args, **kwargs):
        writes.append(1)
        return await real(*args, **kwargs)

    coord._save_now = _counted
    await coord._on_render_tick(None)
    await coord._on_render_tick(None)
    assert record["frozen_category"] == "frozen"
    return coord, device, entity, radio, writes


def _item(coord, device):
    return next(i for i in coord.data[DATA_TODO_ITEMS] if i[TODO_DEVICE_ID] == device.id)


@pytest.mark.parametrize(
    ("domain", "mains", "heard_every"),
    [("mqtt", False, None), ("zha", False, None), ("zha", False, 50), ("zha", True, 3), ("zha", False, 1)],
)
async def test_a_frozen_device_writes_nothing_while_nothing_changes(
    hass: HomeAssistant, freezer, domain, mains, heard_every,
):
    coord, device, _, radio, writes = await _frozen(hass, freezer, domain, mains)
    assert writes, "the new problem is written at once"
    writes.clear()
    kinds = dict(_item(coord, device)[TODO_KINDS])
    for minute in range(180):
        freezer.tick(60)
        if heard_every and minute % heard_every == 0:
            radio.last_seen = _now()
        await coord._on_render_tick(None)
    assert _item(coord, device)[TODO_KINDS] == kinds
    assert writes == []


async def test_the_item_says_when_zha_last_heard_the_device(hass: HomeAssistant, freezer):
    coord, device, _, radio, writes = await _frozen(hass, freezer, "zha")
    said = f"last heard from it on {coord._plausible_time(radio.last_seen)}."
    first = _item(coord, device)[TODO_DESCRIPTION]
    assert said in first and " ago" not in first
    writes.clear()
    freezer.tick(60)
    await coord._on_render_tick(None)
    assert _item(coord, device)[TODO_DESCRIPTION] == first, "a minute alone changes no words"
    # ZHA hears it: the item says so within the minute, and the main file
    # goes with the next routine save.
    coord._cold_dirty = coord._critical = False
    coord._next_routine_save = hass.loop.time() + 900
    radio.last_seen = _now()
    freezer.tick(60)
    await coord._on_render_tick(None)
    assert f"on {coord._plausible_time(radio.last_seen)}." in _item(coord, device)[TODO_DESCRIPTION]
    assert writes == []
    assert coord._cold_dirty
    main = []
    real = coord._save_routine_main

    async def _main():
        main.append(1)
        return await real()

    coord._save_routine_main = _main
    coord._next_routine_save = 0.0
    coord._dirty = True
    await coord._on_render_tick(None)
    assert main == [1] and writes == []


async def test_a_problem_that_changes_or_ends_is_written_at_once(hass: HomeAssistant, freezer):
    coord, device, entity, _, writes = await _frozen(hass, freezer, "zha")
    writes.clear()
    # It gets worse: unavailable takes the place of frozen.
    hass.states.async_set(entity, "unavailable")
    await hass.async_block_till_done()
    for _ in range(6):
        freezer.tick(60)
        await coord._on_render_tick(None)
    assert "unavailable" in _item(coord, device)[TODO_KINDS]
    assert len(writes) >= 1
    writes.clear()
    # It comes back, and the item goes.
    hass.states.async_set(entity, "on")
    await hass.async_block_till_done()
    for _ in range(4):
        freezer.tick(60)
        await coord._on_render_tick(None)
    assert not [i for i in coord.data[DATA_TODO_ITEMS] if i[TODO_DEVICE_ID] == device.id]
    assert writes


async def test_old_words_in_the_file_are_put_right_within_a_minute(hass: HomeAssistant, freezer):
    """What makes it safe to let the words wait: words a stop lost, or an
    older release left counting minutes, are said again at the next look."""
    coord, device, _, _, writes = await _frozen(hass, freezer, "zha")
    right = _item(coord, device)[TODO_DESCRIPTION]
    _item(coord, device)[TODO_DESCRIPTION] = (
        "ZHA reads it as available and last heard from it 3 minutes ago."
    )
    writes.clear()
    freezer.tick(60)
    await coord._on_render_tick(None)
    assert _item(coord, device)[TODO_DESCRIPTION] == right
    assert writes == []
