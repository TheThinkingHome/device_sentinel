# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_child_devices.py, Version: 0.33.4 (2026-12-28)

"""Child devices are watched like any other device (rules WATCH-01, GEN-07).

Home Assistant 2026.9 added child devices: a device filed under
another, such as a boiler's pump beneath the boiler. The registry keeps
them apart from ordinary devices, and the lookup by config entry
returns ordinary devices only, so a registry walk using it never
watches a child. An integration can also convert an existing device
into a child after a restart, keeping its id, and a watched device
converted that way must not drop out of watch.

A child carries a name, an area, labels, a config entry and a disabled
flag, and none of the fields an ordinary device adds (manufacturer,
model, connections and the rest). Home Assistant answers a custom
integration that reads one of those from a child with an empty value
and a deprecation line, and the read breaks in 2027.9. The autouse
guard in conftest fails any test here that logs one, so rendering
every surface with a child present proves no such read was missed.

Every test skips on a Home Assistant without child devices, which is
the 2026.5.0 floor harness.
"""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel import diagnostics
from custom_components.device_sentinel.device_actions import NameInUse
from custom_components.device_sentinel.const import (
    CONF_EXCLUDED_INTEGRATIONS,
    CONF_MUTED_DEVICES,
    DEV_DAILY_MAX,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    FREEZE_ARMING_DAYS,
    FREEZE_CATEGORY_FROZEN,
)

from .helpers import flat_schema, setup_entry
from tests.helpers import share_names_off

pytestmark = pytest.mark.skipif(
    not hasattr(dr.DeviceRegistry, "async_get_or_create_child"),
    reason="child devices arrived in Home Assistant 2026.9",
)

SOURCE = "guntamatic"


def _boiler(hass: HomeAssistant):
    """A boiler with one entity of its own, the parent of what follows."""
    source = MockConfigEntry(domain=SOURCE, title="Boiler")
    source.add_to_hass(hass)
    registry = dr.async_get(hass)
    entities = er.async_get(hass)
    parent = registry.async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={(SOURCE, "boiler")},
        name="Boiler",
        manufacturer="Guntamatic",
        model="Biostar",
    )
    entities.async_get_or_create(
        "sensor", SOURCE, "boiler_temperature",
        device_id=parent.id, config_entry=source,
    )
    return source, registry, entities, parent


def _child(hass, source, registry, entities, parent, uid="pump", name="Pump"):
    """A child device with a plain entity and a battery entity."""
    child = registry.async_get_or_create_child(
        config_entry_id=source.entry_id,
        identifiers={(SOURCE, uid)},
        name=name,
        parent_device_id=parent.id,
    )
    plain = entities.async_get_or_create(
        "sensor", SOURCE, f"{uid}_temperature",
        device_id=child.id, config_entry=source,
    )
    battery = entities.async_get_or_create(
        "sensor", SOURCE, f"{uid}_battery",
        device_id=child.id, config_entry=source,
        original_device_class="battery",
    )
    return child, plain.entity_id, battery.entity_id


async def test_a_child_device_is_watched(hass: HomeAssistant, hass_storage):
    source, registry, entities, parent = _boiler(hass)
    child, _, _ = _child(hass, source, registry, entities, parent)
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    assert coordinator._watched.get(child.id) == SOURCE
    assert child.id in coordinator.data["devices"]
    # Named as Home Assistant shows it: a child with no area of its own
    # after its parent (rule DEV-18).
    assert coordinator._device_names[child.id] == "Boiler Pump"


async def test_a_child_device_is_heard(hass: HomeAssistant, hass_storage):
    """Its own entity's report reaches its own clock."""
    source, registry, entities, parent = _boiler(hass)
    child, plain, _ = _child(hass, source, registry, entities, parent)
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    assert coordinator._entity_map[plain][0] == child.id
    hass.states.async_set(plain, "41.0")
    await hass.async_block_till_done()
    hass.states.async_set(plain, "42.0")
    await hass.async_block_till_done()
    assert coordinator.data["devices"][child.id]["event_count"] >= 1


async def test_a_watched_device_converted_to_a_child_stays_watched(
    hass: HomeAssistant, hass_storage
):
    """The conversion keeps the id, so the device keeps its record."""
    source, registry, entities, parent = _boiler(hass)
    pump = registry.async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={(SOURCE, "pump")},
        name="Pump",
    )
    entities.async_get_or_create(
        "sensor", SOURCE, "pump_temperature",
        device_id=pump.id, config_entry=source,
    )
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    assert pump.id in coordinator._watched
    record = coordinator.data["devices"][pump.id]
    record[DEV_DAILY_MAX] = [1800.0] * (FREEZE_ARMING_DAYS + 3)

    # As after a restart: the device came from the stored registry, so
    # the integration registering it as a child converts it in place.
    registry._live_device_ids.clear()
    child = registry.async_get_or_create_child(
        config_entry_id=source.entry_id,
        identifiers={(SOURCE, "pump")},
        name="Pump",
        parent_device_id=parent.id,
    )
    assert child.id == pump.id
    await hass.async_block_till_done()
    coordinator._rebuild_registry_view()

    assert coordinator._watched.get(pump.id) == SOURCE
    kept = coordinator.data["devices"][pump.id]
    assert kept[DEV_DAILY_MAX] == [1800.0] * (FREEZE_ARMING_DAYS + 3)


async def test_a_child_device_follows_exclusion_and_muting(
    hass: HomeAssistant, hass_storage
):
    source, registry, entities, parent = _boiler(hass)
    child, _, _ = _child(hass, source, registry, entities, parent)
    entry = await setup_entry(
        hass,
        {CONF_EXCLUDED_INTEGRATIONS: [], CONF_MUTED_DEVICES: [child.id]},
    )
    coordinator = entry.runtime_data
    assert coordinator._muted_devices.get(child.id) == "device"

    await hass.config_entries.async_unload(entry.entry_id)
    await hass.config_entries.async_remove(entry.entry_id)
    entry = await setup_entry(hass, {CONF_EXCLUDED_INTEGRATIONS: [SOURCE]})
    coordinator = entry.runtime_data
    assert child.id not in coordinator._watched
    assert coordinator._set_aside[child.id][1] == SOURCE


async def test_a_disabled_child_device_is_set_aside(
    hass: HomeAssistant, hass_storage
):
    source, registry, entities, parent = _boiler(hass)
    child = registry.async_get_or_create_child(
        config_entry_id=source.entry_id,
        identifiers={(SOURCE, "pump")},
        name="Pump",
        parent_device_id=parent.id,
        disabled_by=dr.DeviceEntryDisabler.USER,
    )
    entities.async_get_or_create(
        "sensor", SOURCE, "pump_temperature",
        device_id=child.id, config_entry=source,
    )
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    assert child.id not in coordinator._watched
    assert child.id in coordinator._set_aside


async def test_the_muting_picker_offers_a_child_device(
    hass: HomeAssistant, hass_storage
):
    source, registry, entities, parent = _boiler(hass)
    _child(hass, source, registry, entities, parent)
    entry = await setup_entry(hass, {CONF_EXCLUDED_INTEGRATIONS: []})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "exclusions"}
    )
    labels = []
    schema = flat_schema(result["data_schema"].schema)
    for key in schema:
        config = getattr(schema[key], "config", {})
        for option in config.get("options", []):
            if isinstance(option, dict):
                labels.append(option["label"])
    # Named after its parent, as Home Assistant shows it (rule DEV-18).
    assert any(label.startswith("Boiler Pump") for label in labels), labels


async def test_every_surface_renders_a_child_without_a_deprecated_read(
    hass: HomeAssistant, hass_storage, hass_ws_client
):
    """A named child, a nameless child and an area, through every
    surface a person or a maintainer reads: the reports, the diagnostics,
    each dashboard reply and each settings screen. The autouse guard
    fails this test on any read of a field a child does not carry."""
    source, registry, entities, parent = _boiler(hass)
    child, plain, battery = _child(hass, source, registry, entities, parent)
    nameless, _, _ = _child(
        hass, source, registry, entities, parent, uid="valve", name=None
    )
    area = ar.async_get(hass).async_create("Basement")
    registry.async_update_child_device(child.id, area_id=area.id)
    hass.states.async_set(plain, "41.0")
    hass.states.async_set(battery, "9", {"device_class": "battery", "unit_of_measurement": "%"})

    entry = await setup_entry(hass, {CONF_EXCLUDED_INTEGRATIONS: []})
    coordinator = entry.runtime_data
    assert nameless.id in coordinator._watched
    record = coordinator.data["devices"][child.id]
    record[DEV_DAILY_MAX] = [3600.0] * (FREEZE_ARMING_DAYS + 2)
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_FROZEN
    record[DEV_FROZEN_SINCE] = dt_util.utcnow().timestamp() - 4 * 3600
    coordinator._sync_problem_list()

    await coordinator.async_regenerate_reports()
    await hass.async_block_till_done()
    assert "Pump" in coordinator._last_brief_text

    dump = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
    assert child.id in dump["devices"]
    assert dump["devices"][child.id]["manufacturer"] is None

    client = await hass_ws_client(hass)
    for kind in (
        "status", "classification", "problem_list", "recommendations",
        "integrations", "devices", "brief", "battery_trends",
        "signal_trends",
    ):
        await client.send_json_auto_id({"type": f"device_sentinel/{kind}"})
        reply = await client.receive_json()
        assert reply["success"], (kind, reply)
    for device_id in (child.id, nameless.id):
        await client.send_json_auto_id(
            {"type": "device_sentinel/device", "device_id": device_id}
        )
        reply = await client.receive_json()
        assert reply["success"], reply
    await client.send_json_auto_id(
        {"type": "device_sentinel/integration", "domain": SOURCE}
    )
    reply = await client.receive_json()
    assert reply["success"], reply

    for step in ("notifications", "exclusions", "battery", "signal", "freeze"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": step}
        )
        assert result["step_id"] == step
        hass.config_entries.options.async_abort(result["flow_id"])



async def test_a_child_device_keeps_its_integrations_name(hass: HomeAssistant, hass_storage):
    """A child device carries no identifiers of its own, so the Zigbee2MQTT
    naming never asks about it: the Devices tab and its page name its
    own integration, without a deprecation line (rule GEN-07)."""
    source, registry, entities, parent = _boiler(hass)
    child, _, _ = _child(hass, source, registry, entities, parent)
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    title = coordinator._integration_title(SOURCE)
    assert coordinator._integration_name_of(child.id) == title
    tab = {row["device_id"]: row for row in coordinator.dashboard_devices()}
    assert tab[child.id]["integration_name"] == title
    assert coordinator.dashboard_device(child.id)["identity"]["integration_name"] == title


# ------------------------------------------------- its name and its area


async def test_a_child_without_an_area_is_in_its_parents_area(hass: HomeAssistant, hass_storage):
    """As Home Assistant places it, so it is not on No Area Assigned and
    its notifications and rows name the parent's room (rule DEV-18)."""
    source, registry, entities, parent = _boiler(hass)
    cellar = ar.async_get(hass).async_create("Cellar")
    registry.async_update_device(parent.id, area_id=cellar.id)
    child, _, _ = _child(hass, source, registry, entities, parent)
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    assert coordinator._area_of(child.id) == "Cellar"
    cards = {card["kind"]: card for card in coordinator.device_recommendations()}
    no_area = {row["device_id"] for row in cards.get("area", {}).get("devices", [])}
    assert child.id not in no_area


async def test_a_child_in_an_area_of_its_own_is_named_alone(hass: HomeAssistant, hass_storage):
    """Home Assistant names a child in its own area by its own name, and
    the area is its own (rule DEV-18)."""
    source, registry, entities, parent = _boiler(hass)
    areas = ar.async_get(hass)
    cellar = areas.async_create("Cellar")
    garden = areas.async_create("Garden")
    registry.async_update_device(parent.id, area_id=cellar.id)
    child, _, _ = _child(hass, source, registry, entities, parent)
    registry.async_update_child_device(child.id, area_id=garden.id)
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    assert coordinator._device_name(child.id) == "Pump"
    assert coordinator._area_of(child.id) == "Garden"


async def test_two_children_of_one_name_under_two_parents_are_told_apart(hass: HomeAssistant, hass_storage):
    """Socket 1 on two power strips reads "Strip A Socket 1" and "Strip
    B Socket 1", so they are not on Devices Sharing A Name (rule REC-04)."""
    source = MockConfigEntry(domain=SOURCE, title="Strips")
    source.add_to_hass(hass)
    registry = dr.async_get(hass)
    entities = er.async_get(hass)
    office = ar.async_get(hass).async_create("Office")
    children = []
    for uid in ("a", "b"):
        strip = registry.async_get_or_create(
            config_entry_id=source.entry_id, identifiers={(SOURCE, f"strip_{uid}")},
            name=f"Strip {uid.upper()}", manufacturer="Maker", model="Strip",
        )
        registry.async_update_device(strip.id, area_id=office.id)
        entities.async_get_or_create("sensor", SOURCE, f"strip_{uid}_power", device_id=strip.id, config_entry=source)
        child, _, _ = _child(hass, source, registry, entities, strip, uid=f"socket_{uid}", name="Socket 1")
        children.append(child.id)
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    assert sorted(coordinator._device_name(c) for c in children) == ["Strip A Socket 1", "Strip B Socket 1"]
    cards = {card["kind"]: card for card in coordinator.device_recommendations()}
    named = {row["device_id"] for row in cards.get("names", {}).get("devices", [])}
    assert not named & set(children)



# ------------------------------------------------- renaming a child, and its page


def test_the_parents_name_is_matched_as_whole_words():
    """A parent "Lamp" does not swallow a child "Lampshade sensor"."""
    from custom_components.device_sentinel.naming import with_parent, without_parent

    assert with_parent("Lampshade sensor", "Lamp") == "Lamp Lampshade sensor"
    assert with_parent("Lamp socket", "Lamp") == "Lamp socket"
    assert with_parent("Socket 1", None) == "Socket 1"
    assert without_parent("Boiler Pump", "Boiler") == "Pump"
    assert without_parent("Boilerhouse pump", "Boiler") == "Boilerhouse pump"
    assert without_parent("Boiler", "Boiler") == "Boiler"


async def test_a_child_renamed_with_its_parents_name_keeps_its_own(hass: HomeAssistant, hass_storage):
    """Home Assistant adds the parent's name itself, so a name typed with
    it in front is saved without it, never shown twice (rule DEV-18)."""
    source, registry, entities, parent = _boiler(hass)
    cellar = ar.async_get(hass).async_create("Cellar")
    registry.async_update_device(parent.id, area_id=cellar.id)
    child, _, _ = _child(hass, source, registry, entities, parent)
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    coordinator.page_rename(child.id, "Boiler Circulation pump")
    assert registry.async_get(child.id).name_by_user == "Circulation pump"
    assert coordinator._device_name(child.id) == "Boiler Circulation pump"


async def test_a_childs_page_says_whose_area_it_is_in(hass: HomeAssistant, hass_storage):
    source, registry, entities, parent = _boiler(hass)
    cellar = ar.async_get(hass).async_create("Cellar")
    registry.async_update_device(parent.id, area_id=cellar.id)
    child, _, _ = _child(hass, source, registry, entities, parent)
    entry = await setup_entry(hass)
    acts = entry.runtime_data.page_actions(child.id)
    assert acts["area_id"] is None and acts["area_from"] == "Boiler"
    # A device in an area of its own names no other device's.
    assert entry.runtime_data.page_actions(parent.id)["area_from"] is None


async def test_a_childs_area_and_labels_are_set_from_its_page(hass: HomeAssistant, hass_storage):
    """Home Assistant refuses its ordinary-device call for a child, so
    each write from the page goes through the child's own (rule DEV-18)."""
    source, registry, entities, parent = _boiler(hass)
    child, _, _ = _child(hass, source, registry, entities, parent)
    garden = ar.async_get(hass).async_create("Garden")
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    coordinator.page_set_area(child.id, garden.id)
    assert registry.async_get(child.id).area_id == garden.id
    coordinator.page_rename(child.id, "Pump 2")
    assert registry.async_get(child.id).name_by_user == "Pump 2"


async def test_a_child_in_its_own_area_can_go_back_to_its_parents(hass: HomeAssistant, hass_storage):
    """Its page names the parent's area as the first choice, and choosing
    it is said as that, never as "area removed" (rule DEV-18)."""
    source, registry, entities, parent = _boiler(hass)
    areas = ar.async_get(hass)
    cellar, garden = areas.async_create("Cellar"), areas.async_create("Garden")
    registry.async_update_device(parent.id, area_id=cellar.id)
    child, _, _ = _child(hass, source, registry, entities, parent)
    registry.async_update_child_device(child.id, area_id=garden.id)
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    acts = coordinator.page_actions(child.id)
    assert (acts["area_from"], acts["area_from_area"]) == ("Boiler", "Cellar")
    coordinator.page_set_area(child.id, None)
    assert registry.async_get(child.id).area_id is None
    assert coordinator._area_of(child.id) == "Cellar"
    said = [e.get("detail") for e in coordinator.data.get("system_events", []) if e.get("device_id") == child.id]
    assert any("set to its parent's area, Cellar" in str(d) for d in said), said


def test_a_name_whose_letters_fold_longer_is_kept_whole():
    """"ß" folds to "ss", so cutting by the folded length would cut in
    the wrong place; such a name is kept as typed."""
    from custom_components.device_sentinel.naming import without_parent

    assert without_parent("STRASSE Lampe", "Straße") == "STRASSE Lampe"
    assert without_parent("boiler  Pump", "Boiler") == "Pump"


# ------------------------------------------------- names a move or rename makes


async def test_renaming_a_parent_checks_its_childrens_new_names(hass: HomeAssistant):
    """A child with no area of its own is shown after its parent's name,
    so renaming the parent renames the child as people see it; a name a
    device beside it already shows is held for a yes (rules REC-04,
    DEV-18)."""
    source, registry, entities, parent = _boiler(hass)
    _child(hass, source, registry, entities, parent)
    # Another device already shown as the child would be: "Furnace Pump",
    # with no area.
    registry.async_get_or_create(config_entry_id=source.entry_id, identifiers={(SOURCE, "other")}, name="Furnace Pump")
    entry = await setup_entry(hass)
    with pytest.raises(NameInUse) as held:
        entry.runtime_data.page_rename(parent.id, "Furnace")
    assert held.value.name == "Furnace Pump"
    entry.runtime_data.page_rename(parent.id, "Furnace", confirm=True)
    assert registry.async_get(parent.id).name_by_user == "Furnace"


async def test_a_child_moved_into_a_room_is_checked_by_its_own_name(hass: HomeAssistant):
    """In an area of its own the child is named alone, so it is compared
    as "Pump", not "Boiler Pump" (rule DEV-18)."""
    source, registry, entities, parent = _boiler(hass)
    child, _plain, _battery = _child(hass, source, registry, entities, parent)
    cellar = ar.async_get(hass).async_create("Cellar").id
    other = registry.async_get_or_create(config_entry_id=source.entry_id, identifiers={(SOURCE, "other")}, name="Pump")
    registry.async_update_device(other.id, area_id=cellar)
    entry = await setup_entry(hass)
    with pytest.raises(NameInUse) as held:
        entry.runtime_data.page_set_area(child.id, cellar)
    assert held.value.area == "Cellar"


async def test_a_parent_moved_takes_its_childrens_names_with_it(hass: HomeAssistant):
    """The children with no area of their own move with their parent, so
    each is checked in the new room under its shown name."""
    source, registry, entities, parent = _boiler(hass)
    _child(hass, source, registry, entities, parent)
    cellar = ar.async_get(hass).async_create("Cellar").id
    other = registry.async_get_or_create(config_entry_id=source.entry_id, identifiers={(SOURCE, "other")}, name="Boiler Pump")
    registry.async_update_device(other.id, area_id=cellar)
    entry = await setup_entry(hass)
    with pytest.raises(NameInUse) as held:
        entry.runtime_data.page_set_area(parent.id, cellar)
    assert held.value.name == "Boiler Pump"


async def test_a_parent_moved_with_a_child_of_its_own_name_is_not_held(hass: HomeAssistant):
    """A child shown under its parent's name moves with it: a name the two
    already share is not one the move makes (rule DASH-10)."""
    source, registry, entities, parent = _boiler(hass)
    _child(hass, source, registry, entities, parent, uid="twin", name=parent.name)
    cellar = ar.async_get(hass).async_create("Cellar").id
    entry = await setup_entry(hass)
    entry.runtime_data.page_set_area(parent.id, cellar)
    assert registry.async_get(parent.id).area_id == cellar


async def test_a_child_in_its_parents_area_says_so_in_the_download(hass: HomeAssistant, hass_storage):
    """The download's row gives a child with no area of its own its
    parent's, as a stand-in, so the two read as one room (rule STOR-21)."""
    from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

    source, registry, entities, parent = _boiler(hass)
    cellar = ar.async_get(hass).async_create("Cellar")
    registry.async_update_device(parent.id, area_id=cellar.id)
    child, _, _ = _child(hass, source, registry, entities, parent)
    entry = await setup_entry(hass)
    # Stand-ins, as with Share Names in Diagnostics off (rule STOR-21).
    share_names_off(hass, entry)
    rows = (await async_get_config_entry_diagnostics(hass, entry))["devices"]
    assert rows[child.id]["area"] == rows[parent.id]["area"] == "Area 1"


@pytest.mark.parametrize("how", ["excluded", "disabled"])
async def test_a_child_set_aside_is_in_the_download_without_a_deprecated_read(
    hass: HomeAssistant, hass_storage, how,
):
    """The download lists each device set aside with its model, which a
    child device has none of. Read straight from the child, Home Assistant
    logs a deprecation line naming Device Sentinel (the guard in conftest
    fails this test on one)."""
    source, registry, entities, parent = _boiler(hass)
    child, _, _ = _child(hass, source, registry, entities, parent)
    if how == "disabled":
        registry.async_update_child_device(child.id, disabled_by=dr.DeviceEntryDisabler.USER)
        entry = await setup_entry(hass)
    else:
        entry = await setup_entry(hass, {CONF_EXCLUDED_INTEGRATIONS: [SOURCE]})
    dump = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
    rows = {row["device_id"]: row for row in dump["set_aside_devices"]}
    assert rows[child.id]["model"] is None
    if how == "excluded":
        assert rows[parent.id]["model"] == "Biostar", "an ordinary device keeps its model"
