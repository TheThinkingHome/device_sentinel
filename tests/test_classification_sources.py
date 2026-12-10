# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_classification_sources.py, Version: 0.31.3 (2026-12-10)

"""Classification says why: the source of every mute and exclusion
(rules MUTE-10, DASH-16).

A MUTED cell that names only the level of a global mute, "Global
(label)", never which label, leaves a person guessing, and so does an
excluded device that reads "excluded" without saying what was
excluded. So the cell names the source, shows every family mute in the
same cell broadest first, and a key under the table gives the set-aside
reasons. The tab and classification.md are built by one function, so
each assertion is made on both.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr, label_registry as lr

from custom_components.device_sentinel.const import (
    CONF_BATTERY_MUTED_DEVICES,
    CONF_EXCLUDED_INTEGRATIONS,
    CONF_FREEZE_MUTED_INTEGRATIONS,
    CONF_MUTED_DEVICES,
    CONF_MUTED_INTEGRATIONS,
    CONF_MUTED_LABELS,
    CONF_SIGNAL_MUTED_LABELS,
    DATA_DEVICES,
    SET_ASIDE_MEANINGS,
)

from tests.helpers import register_device, setup_coordinator

from .helpers import write_reports


def _label(hass: HomeAssistant, device, name: str) -> str:
    """Create a label, put it on the device, return its id."""
    label = lr.async_get(hass).async_create(name)
    dr.async_get(hass).async_update_device(device.id, labels={label.label_id})
    return label.label_id


def _row(coord, name: str) -> dict:
    return next(row for row in coord.classification_rows() if row["name"] == name)


def _md(hass: HomeAssistant) -> str:
    with open(hass.config.path("device_sentinel/classification.md"), encoding="utf-8") as handle:
        return handle.read()


def _md_row(hass: HomeAssistant, name: str) -> str:
    return next(line for line in _md(hass).splitlines() if line.startswith(f"| {name} |"))


async def _write(hass: HomeAssistant, coord) -> None:
    await write_reports(hass, coord, "manual")


async def test_a_global_mute_by_integration_names_the_integration(hass: HomeAssistant):
    register_device(hass, "a", name="Alpha Plug")
    coord = await setup_coordinator(hass, {CONF_MUTED_INTEGRATIONS: ["test"]})
    assert _row(coord, "Alpha Plug")["muted"] == "Global (integration: test)"


async def test_a_global_mute_by_label_names_the_label(hass: HomeAssistant):
    device, _ = register_device(hass, "b", name="Bravo Plug")
    label_id = _label(hass, device, "Garage spares")
    coord = await setup_coordinator(hass, {CONF_MUTED_LABELS: [label_id]})
    assert _row(coord, "Bravo Plug")["muted"] == "Global (label: Garage spares)"


async def test_a_global_mute_by_device_needs_no_source(hass: HomeAssistant):
    device, _ = register_device(hass, "c", name="Charlie Plug")
    coord = await setup_coordinator(hass, {CONF_MUTED_DEVICES: [device.id]})
    assert _row(coord, "Charlie Plug")["muted"] == "Global (device)"


async def test_a_family_mute_shows_in_the_same_cell(hass: HomeAssistant):
    """A battery mute alone shows on the tab, not as an empty cell."""
    device, _ = register_device(hass, "d", name="Delta Phone")
    coord = await setup_coordinator(hass, {CONF_BATTERY_MUTED_DEVICES: [device.id]})
    assert _row(coord, "Delta Phone")["muted"] == "battery (device)"


async def test_every_mute_broadest_first_each_with_its_source(hass: HomeAssistant):
    device, _ = register_device(hass, "e", name="Echo Sensor")
    label_id = _label(hass, device, "Noisy links")
    coord = await setup_coordinator(hass, {
        CONF_MUTED_DEVICES: [device.id],
        CONF_BATTERY_MUTED_DEVICES: [device.id],
        CONF_SIGNAL_MUTED_LABELS: [label_id],
        CONF_FREEZE_MUTED_INTEGRATIONS: ["test"],
    })
    # The order: global, freeze, battery, signal (rule MUTE-10).
    assert _row(coord, "Echo Sensor")["muted"] == (
        "Global (device); freeze (integration: test); battery (device); "
        "signal (label: Noisy links)"
    )


async def test_an_unmuted_device_has_an_empty_cell(hass: HomeAssistant):
    register_device(hass, "f", name="Foxtrot Plug")
    coord = await setup_coordinator(hass)
    assert _row(coord, "Foxtrot Plug")["muted"] == ""


async def test_an_exclusion_names_the_integration(hass: HomeAssistant):
    register_device(hass, "g", name="Golf TV")
    coord = await setup_coordinator(hass, {CONF_EXCLUDED_INTEGRATIONS: ["test"]})
    row = _row(coord, "Golf TV")
    assert row["watched"] is False
    assert row["set_aside"] == "excluded (integration: test)"


async def test_the_report_carries_the_same_cells(hass: HomeAssistant):
    """One builder behind the tab and the file, so they never disagree."""
    device, _ = register_device(hass, "h", name="Hotel Panel")
    coord = await setup_coordinator(hass, {
        CONF_MUTED_DEVICES: [device.id],
        CONF_BATTERY_MUTED_DEVICES: [device.id],
    })
    await _write(hass, coord)
    assert "| Global (device); battery (device) |" in _md_row(hass, "Hotel Panel")


async def test_the_report_names_an_exclusion_too(hass: HomeAssistant):
    register_device(hass, "i", name="India TV")
    coord = await setup_coordinator(hass, {CONF_EXCLUDED_INTEGRATIONS: ["test"]})
    await _write(hass, coord)
    assert "excluded (integration: test)" in _md_row(hass, "India TV")


async def test_the_integrations_tab_counts_only_global_mutes(hass: HomeAssistant):
    """A battery-only mute is not the integration's device muted.

    The family mutes fill the row's cell too, so the count reads the
    global mute alone, and a phone muted for battery alone does not read
    as a muted device (rule DASH-16).
    """
    device, _ = register_device(hass, "j", name="Juliet Phone")
    coord = await setup_coordinator(hass, {CONF_BATTERY_MUTED_DEVICES: [device.id]})
    counts = next(row for row in coord.dashboard_integrations() if row["domain"] == "test")
    assert counts["muted"] == 0


async def test_the_integration_page_shows_every_mute(hass: HomeAssistant):
    """Every surface that names a device's mutes names all of them, in the
    same order. Only the Integrations tab's count stays on the global
    mute (rule MUTE-10)."""
    device, _ = register_device(hass, "k", name="Kilo Panel")
    coord = await setup_coordinator(hass, {
        CONF_MUTED_DEVICES: [device.id],
        CONF_BATTERY_MUTED_DEVICES: [device.id],
    })
    page = coord.dashboard_integration("test")
    listed = next(d for d in page["devices"] if d["name"] == "Kilo Panel")
    assert listed["muted"] == "Global (device); battery (device)"


async def test_the_device_page_shows_every_mute(hass: HomeAssistant):
    """A device muted for battery alone says so on its own page (rule
    MUTE-10)."""
    device, _ = register_device(hass, "m", name="Mike Phone")
    coord = await setup_coordinator(hass, {CONF_BATTERY_MUTED_DEVICES: [device.id]})
    page = coord.dashboard_device(device.id)
    assert page["identity"]["muted"] == "battery (device)"


async def test_the_devices_tab_shows_every_mute(hass: HomeAssistant):
    device, _ = register_device(hass, "n", name="November Phone")
    coord = await setup_coordinator(hass, {
        CONF_MUTED_DEVICES: [device.id],
        CONF_FREEZE_MUTED_INTEGRATIONS: ["test"],
    })
    row = next(r for r in coord.dashboard_devices() if r["name"] == "November Phone")
    assert row["muted"] == "Global (device); freeze (integration: test)"


async def test_a_device_muted_for_nothing_reads_empty_everywhere(hass: HomeAssistant):
    device, _ = register_device(hass, "o", name="Oscar Plug")
    coord = await setup_coordinator(hass)
    assert coord.dashboard_device(device.id)["identity"]["muted"] == ""
    assert next(r for r in coord.dashboard_devices() if r["name"] == "Oscar Plug")["muted"] == ""


async def test_the_report_keys_every_set_aside_reason(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    await _write(hass, coord)
    text = _md(hass)
    for reason, meaning in SET_ASIDE_MEANINGS:
        assert f"- {reason}: {meaning}" in text
    assert [reason for reason, _ in SET_ASIDE_MEANINGS] == [
        "excluded", "service", "disabled", "duplicate coordinator", "clone",
        "nothing switched on that can report",
        "no entities",
    ]


async def test_the_summary_names_all_five_reasons_and_not_deviceless(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    await _write(hass, coord)
    text = _md(hass)
    assert "duplicate coordinators" in text
    assert "deviceless" not in text
    assert "entity level" not in text


async def test_the_tab_receives_the_same_key(hass: HomeAssistant, hass_ws_client):
    await setup_coordinator(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "device_sentinel/classification"})
    reply = await client.receive_json()
    assert reply["result"]["set_aside_meanings"] == [
        [reason, meaning] for reason, meaning in SET_ASIDE_MEANINGS
    ]


async def test_the_disabled_entities_advice_is_gone(hass: HomeAssistant):
    """The brief's line does not send a person to retired Enable buttons or
    a Repairs card; a switched-off sensor is a Recommendations card of its
    own (rule REC-05)."""
    coord = await setup_coordinator(hass)
    assert not [
        item for item in coord._recommendation_items()
        if "disabled: Device Sentinel requires" in item or "Enable buttons" in item
    ]


async def test_a_renamed_label_is_named_by_its_new_name(hass: HomeAssistant):
    """Renaming a label moves nothing in the device or entity registry.

    So the label registry has a listener of its own, or the cell would
    keep the old name until something else rebuilt the view (rule
    WATCH-11).
    """
    device, _ = register_device(hass, "l", name="Lima Plug")
    label_id = _label(hass, device, "Garage spares")
    coord = await setup_coordinator(hass, {CONF_MUTED_LABELS: [label_id]})
    lr.async_get(hass).async_update(label_id, name="Shed spares")
    await hass.async_block_till_done()
    assert _row(coord, "Lima Plug")["muted"] == "Global (label: Shed spares)"


async def test_a_muted_label_on_one_entity_mutes_nothing(hass: HomeAssistant):
    """Devices are muted, never entities: a muted label on one of a
    device's entities leaves the device watched and judged, and the entity
    still speaks for it (rule MUTE-05)."""
    from homeassistant.helpers import entity_registry as er

    device, (eid,) = register_device(hass, "f", name="Foxtrot Sensor")
    label = lr.async_get(hass).async_create("Dashboard only")
    er.async_get(hass).async_update_entity(eid, labels={label.label_id})
    coord = await setup_coordinator(hass, {CONF_MUTED_LABELS: [label.label_id]})
    assert device.id not in coord._muted_devices
    assert not hasattr(coord, "_muted_entities")
    assert _row(coord, "Foxtrot Sensor")["muted"] == ""
    hass.states.async_set(eid, "21.5")
    await hass.async_block_till_done()
    assert coord.data["devices"][device.id]["last_activity"] is not None


async def test_a_set_aside_device_carries_its_area_labels_and_page(hass: HomeAssistant, hass_ws_client):
    """The Devices tab's Set aside chip filters by area and label, and
    opens Device Sentinel's own page only for a device it once watched,
    which is the one it keeps a record for (rule DASH-12). The tab's
    reply carries them; the report's rows need none of it."""
    tv, _ = register_device(hass, "h", name="Hotel TV")
    old, _ = register_device(hass, "i", name="India Plug")
    hall = ar.async_get(hass).async_create("Hall")
    dr.async_get(hass).async_update_device(tv.id, area_id=hall.id)
    _label(hass, tv, "Spare")
    coord = await setup_coordinator(hass, {CONF_EXCLUDED_INTEGRATIONS: ["test"]})
    coord.data[DATA_DEVICES][old.id] = {}
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "device_sentinel/classification"})
    reply = await client.receive_json()
    rows = {row["name"]: row for row in reply["result"]["rows"]}
    tv_row, old_row = rows["Hotel TV"], rows["India Plug"]
    assert (tv_row["area"], tv_row["labels"], tv_row["page"]) == ("Hall", ["Spare"], False)
    assert (old_row["area"], old_row["page"]) == (None, True)
    assert "page" not in _row(coord, "Hotel TV")


async def test_the_report_is_unchanged_by_the_tab_fields(hass: HomeAssistant):
    """classification.md keeps its six columns (rule DASH-12)."""
    register_device(hass, "j", name="Juliet TV")
    coord = await setup_coordinator(hass, {CONF_EXCLUDED_INTEGRATIONS: ["test"]})
    await _write(hass, coord)
    assert _md_row(hass, "Juliet TV").count("|") == 7
