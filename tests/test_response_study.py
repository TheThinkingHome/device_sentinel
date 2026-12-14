# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_study.py, Version: 0.31.9 (2026-12-14)

"""The Response Times study (rule STACK-24): each command step by step
in the diagnostics download, and a count a day of what was followed
and what was not, and why.
"""

from __future__ import annotations

import json

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.device_sentinel.const import (
    CONF_MEASURE_RESPONSE,
    DATA_DEVICES,
    DATA_RESPONSE_STUDY,
    DEV_RESPONSE,
    RESPONSE_STUDY_PER_INTEGRATION,
    RESPONSE_STUDY_STATES,
    RESPONSE_STUDY_TOTAL,
)
from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics
from custom_components.device_sentinel.response_study import clean_study, trim_study

from .response_house import STUDY, answer, command, response_house, study_counts, study_log, zha_not_proven  # noqa: F401


@pytest.mark.usefixtures("zha_not_proven")
async def test_a_network_not_proven_is_followed_only_for_the_study(hass: HomeAssistant, freezer):
    """A ZHA light: no event and no count, but every step in the log."""
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light, "brightness": 128})
    freezer.tick(0.3)
    # ZHA writes the state only once the device has answered.
    answer(hass, house, house.porch_light, "on", brightness=128)
    await hass.async_block_till_done()
    assert house.events == []
    assert house.coord.data[DATA_DEVICES].get(house.porch.id, {}).get(DEV_RESPONSE) is None
    (entry,) = study_log(house)
    assert entry["integration"] == "zha"
    assert (entry["proven"], entry["counted"]) == (False, False)
    assert entry["outcome"] == "confirmed"
    assert entry["ms"] == 300.0
    assert entry["limit_s"] == 120.0
    assert entry["set_message"] is None
    assert entry["want"]["states"] == ["on"]
    (state,) = entry["states"]
    assert state["state"] == "on" and state["from_command"] is True
    assert state["values"] == {"brightness": 128}
    assert entry["service"] == "light.turn_on"


@pytest.mark.usefixtures("zha_not_proven")
async def test_without_the_study_a_network_not_proven_is_not_followed(hass: HomeAssistant):
    house = await response_house(hass)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    await hass.async_block_till_done()
    assert house.coord._resp_state()["pending"] == {}
    assert DATA_RESPONSE_STUDY not in house.coord.data


async def test_a_proven_network_is_timed_and_kept_for_the_study(hass: HomeAssistant, freezer):
    """Zigbee2MQTT: the event and the count, as before, and the log."""
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(0.2)
    answer(hass, house, house.hall_light, "on")
    await hass.async_block_till_done()
    assert len(house.events) == 1
    assert house.coord.data[DATA_DEVICES][house.hall.id][DEV_RESPONSE]["today"]["ok"] == 1
    (entry,) = study_log(house)
    assert (entry["integration"], entry["proven"], entry["counted"]) == ("mqtt", True, True)
    assert entry["sent"] == house.events[0]["sent"]
    assert entry["reported"] == house.events[0]["reported"]


async def test_with_measuring_off_the_study_still_follows(hass: HomeAssistant, freezer):
    """Measure Response Times off: no event, no count, the log still kept."""
    house = await response_house(hass, {**STUDY, CONF_MEASURE_RESPONSE: False})
    await command(hass, "light", "turn_on", {"entity_id": house.hall_light})
    freezer.tick(0.2)
    answer(hass, house, house.hall_light, "on")
    await hass.async_block_till_done()
    assert house.events == []
    assert house.coord.data[DATA_DEVICES].get(house.hall.id, {}).get(DEV_RESPONSE) is None
    (entry,) = study_log(house)
    assert (entry["proven"], entry["counted"]) == (True, False)
    # The page shows nothing with measuring off.
    assert house.coord.response_view(house.hall.id) is None


async def test_each_command_is_counted_by_what_happened(hass: HomeAssistant, freezer):
    house = await response_house(hass, STUDY)
    # Followed and answered.
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    answer(hass, house, house.porch_light, "on")
    # Nothing to change: the light is already on.
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    # Superseded, then no response.
    await command(hass, "switch", "turn_on", {"entity_id": house.office_plug})
    await command(hass, "switch", "turn_on", {"entity_id": house.office_plug})
    freezer.tick(61)
    async_fire_time_changed(hass)
    # A network that is not listed.
    await command(hass, "light", "turn_on", {"entity_id": house.lamp_light})
    await hass.async_block_till_done()
    counts = study_counts(house)
    assert counts["zha"] == {
        "seen": 2, "followed": 1, "confirmed": 1, "no_response": 0, "superseded": 0,
        "skipped": {"nothing_to_change": 1},
    }
    assert counts["matter"] == {
        "seen": 2, "followed": 2, "confirmed": 0, "no_response": 1, "superseded": 1, "skipped": {},
    }
    assert counts["hue"]["skipped"] == {"integration_not_listed": 1}
    outcomes = [(e["integration"], e["outcome"]) for e in study_log(house)]
    assert outcomes == [("zha", "confirmed"), ("matter", "superseded"), ("matter", "no_response")]


async def test_a_device_not_watched_and_an_entity_switched_off_are_counted(hass: HomeAssistant):
    from homeassistant.helpers import entity_registry as er

    house = await response_house(hass, STUDY)
    er.async_get(hass).async_update_entity(house.porch_light, disabled_by=er.RegistryEntryDisabler.USER)
    hass.states.async_set(house.porch_light, "off")
    await hass.async_block_till_done()
    house.coord._watched.pop(house.office.id)
    await command(hass, "switch", "turn_on", {"entity_id": house.office_plug})
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    await hass.async_block_till_done()
    counts = study_counts(house)
    assert counts["matter"]["skipped"] == {"device_not_watched": 1}
    assert counts["zha"]["skipped"] == {"entity_disabled": 1}


async def test_a_lock_code_is_never_kept(hass: HomeAssistant, freezer):
    """Only what the command asks the device to become is kept."""
    house = await response_house(hass, STUDY)
    await command(hass, "lock", "unlock", {"entity_id": house.door_lock, "code": "4417"})
    freezer.tick(1.0)
    answer(hass, house, house.door_lock, "unlocked")
    await hass.async_block_till_done()
    (entry,) = study_log(house)
    assert entry["outcome"] == "confirmed"
    text = json.dumps(house.coord.response_study_download())
    assert "4417" not in text
    assert "user_id" not in text
    diagnostics = json.dumps(await async_get_config_entry_diagnostics(hass, house.entry), default=str)
    assert "4417" not in diagnostics
    assert '"response_times"' in diagnostics


async def test_only_the_first_states_are_kept(hass: HomeAssistant, freezer):
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light, "brightness": 200})
    for step in range(10):
        freezer.tick(0.1)
        # Old values first, as a device that reports before it moves.
        answer(hass, house, house.porch_light, "on", brightness=10 + step)
    freezer.tick(0.1)
    answer(hass, house, house.porch_light, "on", brightness=200)
    await hass.async_block_till_done()
    (entry,) = study_log(house)
    assert len(entry["states"]) == RESPONSE_STUDY_STATES
    assert [s["values"]["brightness"] for s in entry["states"]] == [10, 11, 12, 13, 14, 15]
    assert entry["outcome"] == "confirmed" and entry["ms"] == 1100.0


async def test_a_state_from_something_else_is_marked(hass: HomeAssistant, freezer):
    """A wall switch pressed after the command: kept, and not from it."""
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    freezer.tick(1.0)
    hass.states.async_set(house.porch_light, "on")
    await hass.async_block_till_done()
    assert study_log(house) == []  # inside five seconds, not the answer
    freezer.tick(6.0)
    hass.states.async_set(house.porch_light, "off")
    hass.states.async_set(house.porch_light, "on")
    await hass.async_block_till_done()
    (entry,) = study_log(house)
    assert [s["from_command"] for s in entry["states"]] == [False, False, False]


def test_the_log_keeps_twenty_an_integration_and_two_hundred_in_all():
    day = "2026-12-13"
    log = [
        {"integration": f"net{n % 12}", "sent": f"{day}T08:{n // 60 % 60:02d}:{n % 60:02d}.000000-05:00", "n": n}
        for n in range(600)
    ]
    record = {"log": log, "days": {}}
    trim_study(record, day)
    assert len(record["log"]) == RESPONSE_STUDY_TOTAL
    per = {}
    for entry in record["log"]:
        per[entry["integration"]] = per.get(entry["integration"], 0) + 1
    assert max(per.values()) <= RESPONSE_STUDY_PER_INTEGRATION
    # The newest are kept, in order.
    assert record["log"][-1]["n"] == 599
    assert [e["n"] for e in record["log"]] == sorted(e["n"] for e in record["log"])


def test_the_log_keeps_fourteen_days():
    record = {
        "log": [
            {"integration": "zha", "sent": "2026-11-29T23:59:59.000000-05:00"},
            {"integration": "zha", "sent": "2026-11-30T00:00:01.000000-05:00"},
        ],
        "days": {"2026-11-29": {}, "2026-11-30": {}, "2026-12-13": {}},
    }
    trim_study(record, "2026-12-13")
    assert [e["sent"][:10] for e in record["log"]] == ["2026-11-30"]
    assert sorted(record["days"]) == ["2026-11-30", "2026-12-13"]


def test_a_damaged_study_is_read_with_care():
    record = clean_study({
        "log": [{"integration": "zha", "sent": "2026-12-13T08:00:00"}, "junk", {"integration": 5}, None],
        "days": {
            "2026-12-13": {"zha": {"seen": 3, "followed": -1, "confirmed": "x", "skipped": {"a": 1, "b": "2"}}},
            "not a day": {"zha": {}},
            "2026-12-12": "junk",
        },
    })
    assert record["log"] == [{"integration": "zha", "sent": "2026-12-13T08:00:00"}]
    assert record["days"] == {"2026-12-13": {"zha": {
        "seen": 3, "followed": 0, "confirmed": 0, "no_response": 0, "superseded": 0, "skipped": {"a": 1},
    }}}
    assert clean_study("junk") == {"log": [], "days": {}}


async def test_the_study_is_kept_across_a_restart(hass: HomeAssistant):
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    answer(hass, house, house.porch_light, "on")
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(house.entry.entry_id)
    await hass.async_block_till_done()
    coord = house.entry.runtime_data
    assert coord is not house.coord
    (entry,) = coord.response_study_download()["commands"]
    assert entry["integration"] == "zha" and entry["outcome"] == "confirmed"


@pytest.mark.usefixtures("zha_not_proven")
async def test_the_study_goes_when_its_choice_is_taken_off(hass: HomeAssistant):
    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    answer(hass, house, house.porch_light, "on")
    await hass.async_block_till_done()
    assert DATA_RESPONSE_STUDY in house.coord.data
    hass.config_entries.async_update_entry(house.entry, options={})
    await hass.async_block_till_done()
    await house.coord.async_options_updated()
    assert DATA_RESPONSE_STUDY not in house.coord.data
    # Measuring is still on for Zigbee2MQTT, so the follower still listens.
    assert house.coord._resp_state()["listening"] is True
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light, "brightness": 3})
    await hass.async_block_till_done()
    assert house.coord._resp_state()["pending"] == {}


async def test_the_study_alone_starts_the_follower(hass: HomeAssistant):
    house = await response_house(hass, {CONF_MEASURE_RESPONSE: False})
    assert house.coord._resp_state()["listening"] is False
    hass.config_entries.async_update_entry(house.entry, options={**STUDY, CONF_MEASURE_RESPONSE: False})
    await hass.async_block_till_done()
    await house.coord.async_options_updated()
    assert house.coord._resp_state()["listening"] is True


async def test_the_study_is_offered_where_a_listed_network_runs(hass: HomeAssistant):
    from custom_components.device_sentinel.config_flow import _studiable

    assert "Response Times" not in _studiable(hass)
    await response_house(hass)
    assert "Response Times" in _studiable(hass)


async def test_a_day_old_study_is_trimmed_at_midnight(hass: HomeAssistant, freezer):
    house = await response_house(hass, STUDY)
    house.coord.data[DATA_RESPONSE_STUDY] = {
        "log": [{"integration": "zha", "sent": "2020-01-01T00:00:00.000000-05:00"}],
        "days": {"2020-01-01": {"zha": {"seen": 1}}},
    }
    house.coord.response_study_fold()
    assert house.coord.data[DATA_RESPONSE_STUDY] == {"log": [], "days": {}}


async def test_names_are_hidden_from_the_log_when_not_shared(hass: HomeAssistant):
    """With Share Names in Diagnostics off, the log names no entity or
    device (rule STOR-21)."""
    from .helpers import share_names_off

    house = await response_house(hass, STUDY)
    await command(hass, "light", "turn_on", {"entity_id": house.porch_light})
    answer(hass, house, house.porch_light, "on")
    await hass.async_block_till_done()
    share_names_off(hass, house.entry)
    await hass.async_block_till_done()
    diagnostics = await async_get_config_entry_diagnostics(hass, house.entry)
    log = diagnostics_log(diagnostics)
    assert len(log) == 1
    text = json.dumps(diagnostics, default=str)
    assert "porch_light" not in text and "Porch Light" not in text


def diagnostics_log(diagnostics: dict) -> list:
    """The study's commands, wherever the download puts them."""
    found: list = []

    def walk(value):
        if isinstance(value, dict):
            if "response_times" in value and isinstance(value["response_times"], dict):
                found.extend(value["response_times"].get("commands") or [])
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(diagnostics)
    return found
