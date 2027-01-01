# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/settings_tab.py, Version: 0.33.14 (2026-12-31)

"""The dashboard's Settings page (rule DASH-22).

The page draws Configure's own screens, regrouped under six headings,
and saves through them. Every field it shows is read from the real
options flow: the flow builds each screen, its defaults are the values
the page starts from, and a save submits each screen that changed, so
Configure's checks, its tidying of the mute lists and its storage are
the page's too, and nothing is written twice.

A field Configure keeps and the page leaves out (the tuning and the
Data Trim tool) is submitted with the value the screen already holds,
exactly as pressing Submit on Configure without touching it would.

The page opens and saves the screens with the Wi-Fi screen offering the
networks Device Sentinel's own last scan heard: a live scan waits about
five seconds for the Supervisor, and the page opens every screen.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.data_entry_flow import FlowResultType, section
from homeassistant.helpers import label_registry as lr
from homeassistant.helpers import selector
from homeassistant.helpers.translation import async_get_translations

from .const import DOMAIN
from .wifi import LAST_SCAN_ONLY

# Each heading, and each field it shows as (screen, section, field).
# A section's name is said above its fields; a field of no section
# stands under the heading itself.
LAYOUT: tuple[tuple[str, str, tuple[tuple[str, str | None, str], ...]], ...] = (
    ("notifications", "Notifications and Daily Brief", (
        ("notifications", None, "house_name"),
        ("notifications", "instant", "high_priority_targets"),
        ("notifications", "instant", "normal_priority_targets"),
        ("notifications", "instant", "persistent_enabled"),
        ("notifications", "quiet", "quiet_hours_enabled"),
        ("notifications", "quiet", "quiet_hours_start"),
        ("notifications", "quiet", "quiet_hours_end"),
        ("notifications", "brief", "daily_reminder_time"),
        ("notifications", "brief", "daily_reminder_mode"),
        ("notifications", "brief", "brief_document_targets"),
        ("notifications", "brief", "report_link_address"),
    )),
    ("muting", "Exclusions and Muting", (
        ("exclusions", "exclude", "excluded_integrations"),
        ("exclusions", "exclude", "devices_to_exclude"),
        ("exclusions", "muting", "muted_integrations"),
        ("exclusions", "muting", "muted_labels"),
        ("exclusions", "muting", "muted_devices"),
        ("freeze", "freeze_muting", "freeze_muted_integrations"),
        ("freeze", "freeze_muting", "freeze_muted_labels"),
        ("freeze", "freeze_muting", "freeze_muted_devices"),
        ("freeze", "unavailable_muting", "unavailable_muted_labels"),
        ("freeze", "unavailable_muting", "unavailable_muted_devices"),
        ("signal", "signal_muting", "signal_muted_integrations"),
        ("signal", "signal_muting", "signal_muted_labels"),
        ("signal", "signal_muting", "signal_muted_devices"),
        ("battery", "battery_muting", "battery_muted_integrations"),
        ("battery", "battery_muting", "battery_muted_labels"),
        ("battery", "battery_muting", "battery_muted_devices"),
    )),
    ("battery", "Low Battery", (
        ("battery", None, "low_threshold_alkaline"),
        ("battery", None, "low_threshold_lithium"),
        ("battery", None, "low_threshold_rechargeable"),
        ("battery", None, "battery_days_till_empty"),
    )),
    ("wifi", "Wi-Fi", (
        ("wifi", None, "wifi_networks"),
    )),
    ("internet", "Internet", (
        ("internet", None, "internet_sensors"),
        ("internet", None, "internet_when"),
    )),
    ("advanced", "Advanced", (
        ("advanced", None, "dashboard_mode"),
        ("advanced", None, "whats_new"),
        ("advanced", None, "measure_response"),
        ("advanced", None, "measure_network_health"),
        ("advanced", None, "history_days"),
        ("advanced", None, "maintenance_minutes"),
        ("advanced", None, "cached_integrations"),
        ("signal", None, "short_drop_limit"),
        ("signal", None, "short_drop_alert"),
    )),
    ("extended", "Extended Diagnostics", (
        ("extended", None, "extended_diagnostics"),
        ("extended", None, "share_names"),
        ("extended", None, "study_hardware"),
    )),
)

# The screens, in Configure's own order, so a save runs them as a
# person working down the menu would.
SCREENS = ("notifications", "exclusions", "battery", "signal", "freeze", "wifi", "internet", "advanced", "extended")

# Never shown and never submitted with anything but the screen's own
# empty value: the Data Trim tool erases what it names (rule CFG-10).
NEVER_SET = frozenset({"data_trim"})


class SettingsError(Exception):
    """A screen could not be opened or read."""


def field_id(screen: str, part: str | None, name: str) -> str:
    """The name the page and the save use for one field."""
    return f"{screen}.{part}.{name}" if part else f"{screen}.{name}"


def _default(key: Any) -> Any:
    value = key.default() if callable(getattr(key, "default", None)) else vol.UNDEFINED
    return None if value is vol.UNDEFINED else value


def _fields(schema: vol.Schema) -> dict[tuple[str | None, str], tuple[Any, Any]]:
    """Each field of a screen as (section, name): (key, its selector)."""
    found: dict[tuple[str | None, str], tuple[Any, Any]] = {}
    for key, value in schema.schema.items():
        if isinstance(value, section):
            for inner, field in value.schema.schema.items():
                found[(str(key), str(inner))] = (inner, field)
        else:
            found[(None, str(key))] = (key, value)
    return found


async def _open_screen(hass: Any, entry: Any, screen: str) -> dict[str, Any]:
    """Open one Configure screen in a flow of its own; the caller ends it."""
    flows = hass.config_entries.options
    result = await flows.async_init(entry.entry_id)
    try:
        result = await flows.async_configure(result["flow_id"], {"next_step_id": screen})
    except Exception:
        _end(hass, result.get("flow_id"))
        raise
    if result.get("type") is not FlowResultType.FORM:
        _end(hass, result.get("flow_id"))
        raise SettingsError(f"The {screen} screen did not open")
    return result


def _end(hass: Any, flow_id: str | None) -> None:
    """Close a flow left open, whatever it is showing."""
    if not flow_id:
        return
    try:
        hass.config_entries.options.async_abort(flow_id)
    except Exception:  # noqa: BLE001 - a flow already ended has nothing to close
        return


def _options(field: Any, words: Mapping[str, str], labels: list[dict[str, str]]) -> list[dict[str, str]]:
    if isinstance(field, selector.LabelSelector):
        return labels
    config = getattr(field, "config", {}) or {}
    key = config.get("translation_key")
    shown: list[dict[str, str]] = []
    for option in config.get("options") or []:
        if isinstance(option, Mapping):
            value = str(option.get("value"))
            shown.append({"value": value, "label": str(option.get("label") or value)})
            continue
        value = str(option)
        said = words.get(f"component.{DOMAIN}.selector.{key}.options.{value}") if key else None
        shown.append({"value": value, "label": said or value})
    return shown


def _describe(field: Any, words: Mapping[str, str], labels: list[dict[str, str]]) -> dict[str, Any]:
    """The selector as the page draws it: its kind and its limits."""
    serialized = field.serialize()["selector"] if hasattr(field, "serialize") else {}
    kind = next(iter(serialized), "text")
    config = dict(serialized.get(kind) or {})
    described: dict[str, Any] = {"type": kind}
    if kind in ("select", "label"):
        described["options"] = _options(field, words, labels)
        described["multiple"] = bool(config.get("multiple"))
        described["custom_value"] = bool(config.get("custom_value"))
    elif kind == "number":
        for name in ("min", "max", "step", "unit_of_measurement"):
            if name in config:
                described[name] = config[name]
    return described


def _offered(field: Any, value: Any) -> Any:
    """A pick list's value without what the screen no longer offers.

    A screen saved earlier in the same save can settle a pick away: a
    device muted everywhere leaves the freeze list's offer, as Configure
    prunes it (rule MUTE-04). Dropping it here is that same prune.
    """
    config = getattr(field, "config", None)
    if not isinstance(field, selector.SelectSelector) or not isinstance(value, list) or not config:
        return value
    if config.get("custom_value"):
        return value
    offered = {
        str(option.get("value")) if isinstance(option, Mapping) else str(option)
        for option in config.get("options") or []
    }
    return [item for item in value if str(item) in offered]


def _fill(text: str, placeholders: Mapping[str, Any] | None) -> str:
    """A help line with the screen's own placeholders put in."""
    for name, value in (placeholders or {}).items():
        text = text.replace("{" + str(name) + "}", str(value))
    return text


async def async_settings_page(hass: Any, entry: Any, language: str | None = None) -> dict[str, Any]:
    """Every heading of the page, its fields and their values now."""
    words = await async_get_translations(hass, language or hass.config.language, "options", {DOMAIN})
    words = {**words, **await async_get_translations(hass, language or hass.config.language, "selector", {DOMAIN})}
    labels = sorted(
        ({"value": label.label_id, "label": label.name} for label in lr.async_get(hass).async_list_labels()),
        key=lambda option: option["label"].casefold(),
    )
    screens: dict[str, dict[str, Any]] = {}
    quiet = LAST_SCAN_ONLY.set(True)
    try:
        for screen in SCREENS:
            result = await _open_screen(hass, entry, screen)
            _end(hass, result["flow_id"])
            screens[screen] = result
    finally:
        LAST_SCAN_ONLY.reset(quiet)
    headings = []
    for heading, title, rows in LAYOUT:
        groups: list[dict[str, Any]] = []
        for screen, part, name in rows:
            result = screens[screen]
            key, field = _fields(result["data_schema"])[(part, name)]
            base = f"component.{DOMAIN}.options.step.{screen}"
            where = f"{base}.sections.{part}" if part else base
            group = words.get(f"{base}.sections.{part}.name") if part else None
            if not groups or groups[-1]["title"] != group:
                # What Configure says above the section, or above the
                # screen when the heading is the screen's own: the
                # warnings live there, such as what excluding deletes.
                if part:
                    said = words.get(f"{base}.sections.{part}.description")
                elif screen == heading and not groups:
                    said = words.get(f"{base}.description")
                else:
                    said = None
                groups.append({
                    "title": group,
                    "description": _fill(said or "", result.get("description_placeholders")),
                    "fields": [],
                })
            groups[-1]["fields"].append({
                "id": field_id(screen, part, name),
                "label": words.get(f"{where}.data.{name}") or name,
                "help": _fill(words.get(f"{where}.data_description.{name}") or "", result.get("description_placeholders")),
                "selector": _describe(field, words, labels),
                "value": _default(key),
            })
        headings.append({"id": heading, "title": title, "groups": groups})
    return {"headings": headings}


async def async_save_settings(hass: Any, entry: Any, values: Mapping[str, Any], language: str | None = None) -> dict[str, Any]:
    """Save every changed screen through Configure itself.

    Each screen whose fields the page changed is opened, filled with
    the values it shows now, changed as the page asks and submitted. A
    screen Configure refuses keeps its stored values and says why; the
    others save. Returns the screens saved and each refusal by heading.
    """
    words = await async_get_translations(hass, language or hass.config.language, "options", {DOMAIN})
    wanted: dict[str, dict[tuple[str | None, str], Any]] = {}
    for _heading, _title, rows in LAYOUT:
        for screen, part, name in rows:
            fid = field_id(screen, part, name)
            if fid in values:
                wanted.setdefault(screen, {})[(part, name)] = values[fid]
    quiet = LAST_SCAN_ONLY.set(True)
    try:
        return await _save_screens(hass, entry, wanted, words)
    finally:
        LAST_SCAN_ONLY.reset(quiet)


async def _save_screens(
    hass: Any, entry: Any, wanted: Mapping[str, Mapping[tuple[str | None, str], Any]], words: Mapping[str, str]
) -> dict[str, Any]:
    saved: list[str] = []
    refused: dict[str, str] = {}
    for screen in SCREENS:
        if screen not in wanted:
            continue
        result = await _open_screen(hass, entry, screen)
        flow_id = result["flow_id"]
        try:
            fields = _fields(result["data_schema"])
            now = {where: _default(key) for where, (key, _field) in fields.items()}
            changed = {
                where: _offered(fields[where][1], value)
                for where, value in wanted[screen].items()
                if where in now and now[where] != value
            }
            if not changed:
                continue
            submitted: dict[str, Any] = {}
            for (part, name), value in {**now, **changed}.items():
                if part in NEVER_SET:
                    value = []
                if value is None:
                    continue
                if part:
                    submitted.setdefault(part, {})[name] = value
                else:
                    submitted[name] = value
            heading = _heading_of(screen, changed)
            try:
                after = await hass.config_entries.options.async_configure(flow_id, submitted)
            except Exception as err:  # noqa: BLE001 - Home Assistant's own refusal of a value, said to the person
                refused[heading] = _refusal(screen, err, words)
                continue
            if after.get("type") is FlowResultType.FORM and after.get("errors"):
                said = [
                    words.get(f"component.{DOMAIN}.options.error.{code}") or UNNAMED_REFUSAL
                    for code in after["errors"].values()
                ]
                refused[heading] = " ".join(dict.fromkeys(said))
                continue
            saved.append(screen)
        finally:
            _end(hass, flow_id)
    return {"saved": saved, "refused": refused}


def _heading_of(screen: str, changed: Mapping[tuple[str | None, str], Any]) -> str:
    """The heading that shows the first field the save changed."""
    for heading, _title, rows in LAYOUT:
        if any(row[0] == screen and (row[1], row[2]) in changed for row in rows):
            return heading
    return screen


UNNAMED_REFUSAL = "A setting under this heading has a value that is not allowed, so nothing under it was saved."


def _label(screen: str, parts: list[str], words: Mapping[str, str]) -> str | None:
    """A field's name in Configure's words, or None for none it shows."""
    base = f"component.{DOMAIN}.options.step.{screen}"
    name = parts[-1]
    if len(parts) > 1:
        said = words.get(f"{base}.sections.{parts[0]}.data.{name}")
        if said:
            return said
    return words.get(f"{base}.data.{name}")


def _refusal(screen: str, err: Exception, words: Mapping[str, str]) -> str:
    """Home Assistant's refusal, naming the setting in Configure's words.

    A refusal that names no field shown, such as one Home Assistant
    files under "base", says so in a sentence rather than in its code.
    """
    where = getattr(err, "schema_errors", None)
    paths: list[list[str]] = []
    if isinstance(where, Mapping) and where:
        paths = [
            [str(part) for part in (path if isinstance(path, (list, tuple)) else str(path).split("."))]
            for path in where
        ]
    elif getattr(err, "path", None):
        paths = [[str(part) for part in err.path]]  # type: ignore[attr-defined]
    names = [label for label in (_label(screen, parts, words) for parts in paths if parts) if label]
    if names:
        return f"{', '.join(dict.fromkeys(names))}: this value is not allowed, so it was not saved."
    return UNNAMED_REFUSAL
