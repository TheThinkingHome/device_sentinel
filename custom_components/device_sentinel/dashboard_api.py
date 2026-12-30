# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: dashboard_api.py, Version: 0.33.8 (2026-12-30)

"""The WebSocket commands behind the dashboard, admins only.

`device_sentinel/status` returns the header. `device_sentinel/action`
runs a top-row button through the same coordinator code the device
page's buttons call. `device_sentinel/subscribe_changes` pushes the
change marker whenever it moves, so the Refresh button can change
colour without the dashboard asking on a timer. Each tab's own data
command is added with its tab.

The status reply and every change marker also carry `panel`, the hash
of the dashboard file Home Assistant serves this run, so a tab
left open across an update knows it is out of date (rule DASH-14).
"""

from __future__ import annotations

from datetime import date
from collections.abc import Callable
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .device_actions import MUTE_SOURCES_SAID, NameInUse
from .device_recommendations import NETWORK_RANK
from .device_type import TYPE_CHOICES, TYPE_OTHER
from .network_paths import MapRefused
from .power_source import power_choices
from .report_brief import RECOMMENDATIONS_CLOSING
from .whats_new import WHATS_NEW_FILES
from .study import extended_on, hardware_choices
from .const import (
    DASHBOARD_MODES,
    CONF_SHARE_NAMES,
    CONF_EXTENDED_DIAGNOSTICS,
    CONF_STUDY_HARDWARE,
    DATA_DEVICES,
    DATA_PANEL_FILE,
    DOMAIN,
    LOGGER,
    STACK_MATTER,
    STACK_ZWAVE,
    TODO_DEVICE_ID,
    TODO_KINDS,
    TODO_STATUS,
    TODO_UID,
    WIFI_KEY,
    MAINTENANCE_MINUTES_MAX,
    MAINTENANCE_MINUTES_MIN,
    MAINTENANCE_MINUTES_STEP,
    SET_ASIDE_MEANINGS,
    TODO_KIND_FAMILIES,
    TODO_KIND_FROZEN,
    TODO_KIND_NEVER_REPORTED,
)

_REGISTERED = f"{DOMAIN}_dashboard_api"

# Where a sensor turn-on, a power answer or a type can be pressed: its
# device page or its Recommendations card (rule BRIEF-07).
# Where an act on a device was pressed (rule BRIEF-07): its page, a
# Recommendations card, or a "Not Set" in a tab's list (rule DASH-04).
ACT_SOURCES = list(MUTE_SOURCES_SAID)


def mutes_for_kinds(kinds: Any) -> list[str]:
    """The mutes offered beside a Problem List item, one per kind it has.

    A silence is the freeze mute's; a device gone the unavailable
    mute's; then battery, and signal, short drop-outs among it (rules
    MUTE-06, SIG-17).
    """
    silence = (TODO_KIND_FROZEN, TODO_KIND_NEVER_REPORTED)
    wanted = (
        ("freeze", lambda k: k in silence),
        ("unavailable", lambda k: TODO_KIND_FAMILIES.get(k) == "down" and k not in silence),
        ("battery", lambda k: TODO_KIND_FAMILIES.get(k) == "battery"),
        ("signal", lambda k: TODO_KIND_FAMILIES.get(k) in ("signal", "drop_outs")),
    )
    return [mute for mute, test in wanted if any(test(kind) for kind in kinds)]

ACTION_MAINTENANCE = "maintenance"
# The header's ⋮ menu (rule DASH-20).
ACTION_SEND_BRIEF = "send_brief"
ACTION_REGENERATE = "regenerate_reports"
_MINUTES = list(
    range(
        MAINTENANCE_MINUTES_MIN,
        MAINTENANCE_MINUTES_MAX + 1,
        MAINTENANCE_MINUTES_STEP,
    )
)


@callback
def async_register_dashboard_api(hass: HomeAssistant) -> None:
    """Register the commands once per Home Assistant run."""
    if hass.data.get(_REGISTERED):
        return
    hass.data[_REGISTERED] = True
    websocket_api.async_register_command(hass, ws_status)
    websocket_api.async_register_command(hass, ws_action)
    websocket_api.async_register_command(hass, ws_device_note)
    websocket_api.async_register_command(hass, ws_device_backup_power)
    websocket_api.async_register_command(hass, ws_device_low_at)
    websocket_api.async_register_command(hass, ws_subscribe_changes)
    websocket_api.async_register_command(hass, ws_classification)
    websocket_api.async_register_command(hass, ws_problem_list)
    websocket_api.async_register_command(hass, ws_acknowledge)
    websocket_api.async_register_command(hass, ws_recommendations)
    websocket_api.async_register_command(hass, ws_integrations)
    websocket_api.async_register_command(hass, ws_integration)
    # The Networks tab and each network's page (rule DASH-17).
    websocket_api.async_register_command(hass, ws_networks)
    websocket_api.async_register_command(hass, ws_wifi_adapter_no)
    websocket_api.async_register_command(hass, ws_network)
    websocket_api.async_register_command(hass, ws_network_expected)
    websocket_api.async_register_command(hass, ws_network_map)
    websocket_api.async_register_command(hass, ws_devices)
    websocket_api.async_register_command(hass, ws_device)
    websocket_api.async_register_command(hass, ws_use_trimmed_maximum)
    websocket_api.async_register_command(hass, ws_device_day)
    # The device page's actions (rule DASH-09).
    websocket_api.async_register_command(hass, ws_device_choices)
    websocket_api.async_register_command(hass, ws_device_rename)
    websocket_api.async_register_command(hass, ws_device_area)
    websocket_api.async_register_command(hass, ws_device_label)
    websocket_api.async_register_command(hass, ws_device_new_area)
    websocket_api.async_register_command(hass, ws_device_new_label)
    websocket_api.async_register_command(hass, ws_device_turn_on)
    websocket_api.async_register_command(hass, ws_recommendation_ack)
    websocket_api.async_register_command(hass, ws_recommendation_steps)
    websocket_api.async_register_command(hass, ws_device_battery)
    websocket_api.async_register_command(hass, ws_device_mute)
    websocket_api.async_register_command(hass, ws_device_exclude)
    websocket_api.async_register_command(hass, ws_device_restart)
    websocket_api.async_register_command(hass, ws_device_confirm_back)
    websocket_api.async_register_command(hass, ws_integration_exclude)
    websocket_api.async_register_command(hass, ws_integration_mute)
    websocket_api.async_register_command(hass, ws_dashboard_mode)
    websocket_api.async_register_command(hass, ws_device_power)
    websocket_api.async_register_command(hass, ws_device_type)
    websocket_api.async_register_command(hass, ws_brief)
    websocket_api.async_register_command(hass, ws_battery_trends)
    websocket_api.async_register_command(hass, ws_signal_trends)
    websocket_api.async_register_command(hass, ws_whats_new)
    websocket_api.async_register_command(hass, ws_whats_new_hide)
    websocket_api.async_register_command(hass, ws_whats_new_switch)
    websocket_api.async_register_command(hass, ws_whats_new_file)
    # The Settings page (rule DASH-22).
    websocket_api.async_register_command(hass, ws_settings)
    websocket_api.async_register_command(hass, ws_settings_save)


def _coordinator(hass: HomeAssistant) -> Any | None:
    """The running coordinator, or None when Device Sentinel is not loaded."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return getattr(entry, "runtime_data", None)
    return None


def _not_loaded(connection: websocket_api.ActiveConnection, msg_id: int) -> None:
    connection.send_error(msg_id, "not_loaded", "Device Sentinel is not loaded")


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/status"})
@callback
def ws_status(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the header: each part the house has, and maintenance."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    connection.send_result(
        msg["id"], {**coordinator.dashboard_status(), "panel": hass.data.get(DATA_PANEL_FILE)}
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/action",
        vol.Required("action"): vol.In(
            [ACTION_MAINTENANCE, ACTION_SEND_BRIEF, ACTION_REGENERATE]
        ),
        vol.Optional("minutes"): vol.In(_MINUTES),
        # The person's own clock, from their Home Assistant profile, for
        # Send Brief's title (rule BRIEF-18).
        vol.Optional("hour12"): bool,
    }
)
@websocket_api.async_response
async def ws_action(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Run one top-row button.

    Maintenance takes an optional length, chosen per press within the
    same bounds as the setting; without one it uses the setting, which
    stays the default. It opens the window, or closes an open one.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    if msg["action"] == ACTION_SEND_BRIEF:
        result = await coordinator.async_send_brief_now(hour12=msg.get("hour12", True))
    elif msg["action"] == ACTION_REGENERATE:
        result = await coordinator.async_regenerate_reports()
    else:
        result = await coordinator.async_toggle_maintenance(msg.get("minutes"))
    connection.send_result(msg["id"], result if isinstance(result, dict) else {})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "device_sentinel/subscribe_changes"}
)
@callback
def ws_subscribe_changes(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Push the change marker now and whenever it moves, with the
    dashboard file served (rule DASH-14). Home Assistant's frontend subscribes
    again when it reconnects after a restart, so the first marker after
    an update reaches an open tab without anyone pressing Refresh."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return

    @callback
    def _forward(marker: int) -> None:
        connection.send_message(
            websocket_api.event_message(
                msg["id"], {"marker": marker, "panel": hass.data.get(DATA_PANEL_FILE)}
            )
        )

    connection.subscriptions[msg["id"]] = coordinator.async_subscribe_changes(
        _forward
    )
    connection.send_result(msg["id"])
    _forward(coordinator.change_marker)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/classification"})
@callback
def ws_classification(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return every device's standing, and totals, for the Devices tab.

    The rows come from the same builder as classification.md, so the
    tab and the file can never disagree.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    rows = coordinator.classification_rows()
    # For the Devices tab's Set aside chip: each device's area and labels,
    # read live from the registries here on the event loop, and whether
    # Device Sentinel has a page for it, which only a device it once
    # watched has (rule DASH-12). classification.md has no use for them.
    records = coordinator.data.get(DATA_DEVICES) or {}
    for row in rows:
        if not row["watched"]:
            row.update(coordinator._area_and_labels(row["device_id"]))
            row["page"] = row["device_id"] in records and not coordinator.is_held(row["device_id"])
    connection.send_result(
        msg["id"],
        {
            "rows": rows,
            "watched": sum(1 for row in rows if row["watched"]),
            "set_aside": sum(1 for row in rows if not row["watched"]),
            "deviceless": coordinator.deviceless_count,
            # The key under the table, the same words as the report's.
            "set_aside_meanings": [list(pair) for pair in SET_ASIDE_MEANINGS],
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/problem_list"})
@callback
def ws_problem_list(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the Problem List tab: every to-do item, acknowledged too.

    Read from the to-do items themselves, in their own order: open items
    by device name, then the acknowledged block (rule LIST-04). The
    brief's Now table leaves acknowledged items out; the to-do list
    shows them, and this tab is the to-do list.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    rows = []
    lefts = coordinator.falling_clauses()
    for item in coordinator.todo_items:
        kinds = item[TODO_KINDS]
        # Its reason, its details, and when the problem it names began
        # (rules LIST-10, LIST-15).
        view = coordinator.problem_view(item, lefts)
        since = view["since"]
        rows.append({
            "uid": item[TODO_UID],
            "device_id": item[TODO_DEVICE_ID],
            "name": view["name"],
            "integration": coordinator._watched.get(item[TODO_DEVICE_ID], ""),
            # Its name as shown, Zigbee2MQTT for a Zigbee2MQTT device
            # (rule GEN-07); the domain above still opens its page.
            "integration_name": coordinator._integration_name_of(item[TODO_DEVICE_ID]),
            "reason": view["reason"],
            "tone": view["tone"],
            "rank": view["rank"],
            "details": view["details"],
            # For a page still open from the release before this one.
            "problem": view["reason"],
            "since": dt_util.utc_from_timestamp(since).isoformat() if since is not None else None,
            "acknowledged": item.get(TODO_STATUS) == "completed",
            # So the tab can say "discovered" with the time, in the
            # brief's word for a device that never reported (rule LIST-10).
            "never_reported": TODO_KIND_NEVER_REPORTED in kinds,
            # The mute beside each problem: the one that matches it. A
            # silence is the freeze mute's, a device gone or dropping out
            # the unavailable mute's (rule MUTE-09).
            "mutes": mutes_for_kinds(kinds),
        })
    connection.send_result(msg["id"], {"rows": rows})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/acknowledge",
        vol.Required("uid"): str,
        vol.Required("acknowledged"): bool,
    }
)
@websocket_api.async_response
async def ws_acknowledge(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Acknowledge a problem, or take the acknowledgment back.

    The to-do list's own path, so a tick here is the same act as a tick
    there: same record, same silence, same entry on the timeline.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    if not any(item[TODO_UID] == msg["uid"] for item in coordinator.todo_items):
        connection.send_error(msg["id"], "not_found", "That problem has already cleared")
        return
    await coordinator.async_todo_update(
        uid=msg["uid"],
        status="completed" if msg["acknowledged"] else "needs_action",
    )
    connection.send_result(msg["id"], {})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/recommendations"})
@websocket_api.async_response
async def ws_recommendations(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the Recommendations tab: the brief's own lines and closing.

    The wireless adapter is asked about first, as the brief does before
    it is written, because the Supervisor answers only on the loop.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    # Each part is read on its own: one that fails leaves the rest of
    # the tab to show (rules REC-14, CODE-20).
    def part(name: str, read: Any, empty: Any) -> Any:
        try:
            return read()
        except Exception as err:  # noqa: BLE001 - one part never stops the tab
            LOGGER.warning("Device Sentinel could not read the recommendations' %s: %s", name, err)
            return empty

    # Whether the Networks tab's Wi-Fi adapter card is asking, for the
    # new install's second step (rules DASH-23, REC-16).
    try:
        await coordinator.async_adapter_card()
    except Exception as err:  # noqa: BLE001 - the tab still shows without it
        LOGGER.warning("Device Sentinel could not check the wireless adapter: %s", err)
    # Each network's outage patterns and, for Z-Wave, its radio noise,
    # the cards its own page shows (rule DASH-18).
    networks = part("network cards", coordinator.network_recommendations, [])
    if STACK_ZWAVE in coordinator.network_keys():
        try:
            noise = await coordinator.async_network_noise()
        except Exception as err:  # noqa: BLE001 - the tab still shows without it
            LOGGER.debug("Radio noise not read: %s", err)
            noise = None
        if noise and noise["cards"]:
            row = next((r for r in networks if r["key"] == STACK_ZWAVE), None)
            if row is None:
                row = {"key": STACK_ZWAVE, "name": coordinator.network_name(STACK_ZWAVE), "cards": []}
                networks.append(row)
            row["cards"].extend(coordinator.mark_network_cards(STACK_ZWAVE, noise["cards"]))
    lines = part("written lines", coordinator.recommendation_lines, [])
    devices = part("device cards", coordinator.device_recommendations, [])
    # A new install's steps: what each holds and which are open; a line
    # or card in a step not yet open is marked held (rule REC-16).
    steps = part("steps", lambda: coordinator.mark_held(lines, devices), None)
    part("steps kept", lambda: coordinator.advance_recommendation_steps(lines, devices), None)
    connection.send_result(
        msg["id"],
        {
            "steps": steps,
            "networks": networks,
            # Where the networks' own cards sit among the rest, most
            # severe first (rule REC-01).
            "network_rank": NETWORK_RANK,
            # Each written line with its key, whether Simple shows it,
            # and whether it is acknowledged (rules REC-09, REC-07).
            "lines": lines,
            "closing": RECOMMENDATIONS_CLOSING,
            # Recommendations about single devices, each with its list,
            # and the Power choices to set them from the list.
            "devices": devices,
            "power": power_choices(),
            # The Type choices, to set a type from the list.
            "types": {"choices": list(TYPE_CHOICES), "other": TYPE_OTHER},
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/integrations"})
@callback
def ws_integrations(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the Integrations tab: one row per integration with a device."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    # The outages the person expects, listed with the mutes so each can
    # be taken back (rule DASH-18).
    connection.send_result(msg["id"], {"rows": coordinator.dashboard_integrations(),
                                       "expected": coordinator.expected_list()})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "device_sentinel/integration", vol.Required("domain"): str}
)
@callback
def ws_integration(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return one integration's page."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    page = coordinator.dashboard_integration(msg["domain"])
    if page is None:
        connection.send_error(msg["id"], "not_found", "No device belongs to that integration")
        return
    connection.send_result(msg["id"], page)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/networks"})
@websocket_api.async_response
async def ws_networks(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the Networks tab: one row per network the house has."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    # The Wi-Fi adapter card at the top of the tab; the tab still shows
    # without it (rule DASH-23).
    try:
        card = await coordinator.async_adapter_card()
    except Exception as err:  # noqa: BLE001 - the tab still shows without it
        LOGGER.debug("Wi-Fi adapter card not read: %s", err)
        card = None
    # The radio chart at the top of the tab, in Simple and Advanced (rule DASH-19).
    # The Thread network's counts for the Matter row's Thread line; the
    # network itself is on Matter's page (rule STACK-18).
    connection.send_result(msg["id"], {
        "rows": coordinator.dashboard_networks(), "air": coordinator.air_view_safe(),
        "thread": coordinator.thread_view(), "adapter_card": card,
    })


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/wifi_adapter_no"})
@websocket_api.async_response
async def ws_wifi_adapter_no(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """A person's No to the Wi-Fi adapter card: it folds to one line
    until the adapter is put to use (rule DASH-23). The card is read
    first, so a No pressed on a page drawn before a restart is kept."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        await coordinator.async_adapter_card()
    except Exception as err:  # noqa: BLE001 - answered from what is known
        LOGGER.debug("Wi-Fi adapter card not read: %s", err)
    folded = coordinator.adapter_card_no()
    card = None
    try:
        card = await coordinator.async_adapter_card()
    except Exception as err:  # noqa: BLE001 - the No is kept all the same
        LOGGER.debug("Wi-Fi adapter card not read: %s", err)
    connection.send_result(msg["id"], {"folded": folded, "card": card})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "device_sentinel/network_map", vol.Required("key"): str}
)
@websocket_api.async_response
async def ws_network_map(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """A person pressed Read the Network Map: the one message Device
    Sentinel sends to a network (rules STACK-13, STACK-27)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        await coordinator.network_map_ask(msg["key"])
    except MapRefused as err:
        connection.send_error(msg["id"], "refused", str(err))
        return
    connection.send_result(msg["id"], coordinator.network_routes(msg["key"]))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "device_sentinel/network", vol.Required("key"): str}
)
@websocket_api.async_response
async def ws_network(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return one network's page."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    # A network's key is a few words or a hub's device id; anything
    # longer names no network.
    page = coordinator.dashboard_network(msg["key"]) if len(msg["key"]) <= 80 else None
    if page is None:
        connection.send_error(msg["id"], "not_found", "This house has no such network")
        return
    if msg["key"] == WIFI_KEY and page.get("wifi"):
        # The server's own adapters and what each is connected to.
        page["wifi"]["connections"] = await coordinator.async_server_connections()
    if msg["key"] == STACK_MATTER:
        # The Thread network from the Matter server's map, on Matter's
        # own page (rule STACK-18).
        try:
            page["thread"] = coordinator.thread_view()
        except Exception as err:  # noqa: BLE001 - the page still shows without it
            LOGGER.debug("The Thread network was not read: %s", err)
    if msg["key"] == STACK_ZWAVE:
        # The controller's radio noise, read from Home Assistant's
        # statistics away from the event loop (rule DASH-18).
        try:
            page["noise"] = await coordinator.async_network_noise()
            if page["noise"]:
                coordinator.mark_network_cards(msg["key"], page["noise"]["cards"])
        except Exception as err:  # noqa: BLE001 - the page still shows without it
            LOGGER.debug("Radio noise not read: %s", err)
    connection.send_result(msg["id"], page)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/network_expected",
        vol.Required("key"): vol.All(str, vol.Length(max=80)),
        vol.Required("minute"): vol.All(int, vol.Range(min=0, max=1439)),
        vol.Required("on"): bool,
    }
)
@callback
def ws_network_expected(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Mark a network's outages at one time of day as expected, or stop
    expecting them (rule DASH-18). Admin only."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        coordinator.set_outage_expected(msg["key"], msg["minute"], msg["on"])
    except ValueError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    connection.send_result(msg["id"], {})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/devices"})
@callback
def ws_devices(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the Devices tab: every watched device, and the devices on
    the exclusion lists for its Excluded list (rule DASH-12)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    connection.send_result(msg["id"], {
        "rows": coordinator.dashboard_devices(),
        "excluded": coordinator.dashboard_excluded_devices(),
    })


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "device_sentinel/device", vol.Required("device_id"): str}
)
@callback
def ws_device(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return one device's page. The page asks again every minute."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    page = coordinator.dashboard_device(msg["device_id"])
    if page is None:
        connection.send_error(msg["id"], "not_found", "Device Sentinel has no record of that device")
        return
    connection.send_result(msg["id"], page)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/use_trimmed_maximum",
        vol.Required("device_id"): str,
    }
)
@callback
def ws_use_trimmed_maximum(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """The device page's button: start a device's Log-Normal Percentile
    count again, as a firmware update does (rule FRZ-05). Admin only, as
    every act on the dashboard is."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    if not coordinator.use_trimmed_maximum(msg["device_id"]):
        connection.send_error(msg["id"], "not_found", "Device Sentinel has no record of that device")
        return
    connection.send_result(msg["id"], {})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_day",
        vol.Required("device_id"): str,
        vol.Required("day"): str,
        vol.Required("removed"): bool,
    }
)
@callback
def ws_device_day(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """A bar on the device page's freeze charts pressed: remove that day
    from both rules, or count it again. Admin only, as every act on the
    dashboard is (rule FRZ-25)."""
    _page_act(
        hass, connection, msg,
        lambda c: c.set_day_removed(msg["device_id"], msg["day"], msg["removed"]),
    )


def _page_act(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    act: Callable[[Any], Any],
) -> None:
    """Run one device-page act and answer the page (rule DASH-10).

    An unknown device answers not_found; a name another device shows
    answers name_in_use with the sentence the page shows; anything Home
    Assistant refuses answers refused with its own reason, which the
    page shows under the row, keeping the row's old value.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        result = act(coordinator)
    except KeyError:
        connection.send_error(msg["id"], "not_found", "Device Sentinel has no record of that device")
        return
    except NameInUse as clash:
        where = f" (in the {clash.area})" if clash.area else ""
        connection.send_error(
            msg["id"], "name_in_use", f"Another device is already named {clash.name}{where}."
        )
        return
    except (HomeAssistantError, ValueError) as err:
        connection.send_error(msg["id"], "refused", str(err) or "Home Assistant refused the change")
        return
    connection.send_result(msg["id"], result if isinstance(result, dict) else {})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/device_choices"})
@callback
def ws_device_choices(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The areas and labels a picker offers, each label with its meaning."""
    _page_act(hass, connection, msg, lambda c: c.page_choices())


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_rename",
        vol.Required("device_id"): str,
        vol.Optional("name"): vol.Any(str, None),
        vol.Optional("confirm", default=False): bool,
        vol.Optional("source", default="device_page"): vol.In(ACT_SOURCES),
    }
)
@callback
def ws_device_rename(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Rename a device; an empty name resets it to the integration's.
    Recorded with where it was pressed (rule BRIEF-07)."""
    _page_act(
        hass, connection, msg,
        lambda c: c.page_from(
            msg["source"], lambda: c.page_rename(msg["device_id"], msg.get("name"), msg["confirm"])
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_power",
        vol.Required("device_id"): str,
        vol.Optional("choice"): vol.Any(str, None),
        vol.Optional("quantity"): vol.Any(int, None),
        vol.Optional("other"): vol.Any(str, None),
        # Words typed under Other: a battery or a wired source (rule DEV-08).
        vol.Optional("wired"): vol.Any(bool, None),
        vol.Optional("source", default="device_page"): vol.In(ACT_SOURCES),
    }
)
@callback
def ws_device_power(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set what powers a device, or clear the owner's entry,
    recorded with where it was pressed (rule BRIEF-07)."""
    def act(c: Any) -> dict[str, Any]:
        c.page_from(msg["source"], lambda: c.page_set_power(
            msg["device_id"], msg.get("choice"), msg.get("quantity"), msg.get("other"), msg.get("wired")
        ))
        # Battery Notes' form for a battery type set here, wherever it
        # was set from, the Recommendations tab too (rule DEV-09).
        return {"report_url": c.power_report_url(msg["device_id"]) if msg.get("choice") else None}

    _page_act(hass, connection, msg, act)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_type",
        vol.Required("device_id"): str,
        vol.Optional("choice"): vol.Any(str, None),
        vol.Optional("other"): vol.Any(str, None),
        vol.Optional("whole_model", default=False): bool,
        vol.Optional("source", default="device_page"): vol.In(ACT_SOURCES),
    }
)
@callback
def ws_device_type(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set what a device is, or go back to what its entities say,
    recorded with where it was pressed (rule BRIEF-07)."""
    _page_act(
        hass, connection, msg,
        lambda c: c.page_from(
            msg["source"],
            lambda: c.page_set_type(
                msg["device_id"], msg.get("choice"), msg.get("other"), msg["whole_model"],
            ),
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_area",
        vol.Required("device_id"): str,
        vol.Optional("area_id"): vol.Any(str, None),
        vol.Optional("confirm", default=False): bool,
        vol.Optional("source", default="device_page"): vol.In(ACT_SOURCES),
    }
)
@callback
def ws_device_area(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Move a device to an area, or to none, recorded with where it was
    pressed (rule BRIEF-07). A move that leaves it beside a device of
    the same name is held for a yes (rule DASH-10)."""
    _page_act(
        hass, connection, msg,
        lambda c: c.page_from(
            msg["source"], lambda: c.page_set_area(msg["device_id"], msg.get("area_id"), msg["confirm"])
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_note",
        vol.Required("device_id"): str,
        vol.Optional("note"): vol.Any(str, None),
    }
)
@callback
def ws_device_note(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Write, change or clear a device's note; empty clears it (rule DEV-19)."""
    _page_act(hass, connection, msg, lambda c: c.page_set_note(msg["device_id"], msg.get("note")))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_backup_power",
        vol.Required("device_id"): str,
        vol.Required("on"): bool,
    }
)
@callback
def ws_device_backup_power(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Tick or untick UPS or Battery Backup for one wired device (rule DEV-20)."""
    _page_act(hass, connection, msg, lambda c: c.page_set_backup(msg["device_id"], msg["on"]))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_low_at",
        vol.Required("device_id"): str,
        vol.Optional("percent"): vol.Any(int, None),
    }
)
@callback
def ws_device_low_at(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set or clear a device's own low battery line; none clears it (rule BAT-03)."""
    _page_act(hass, connection, msg, lambda c: c.page_set_low_at(msg["device_id"], msg.get("percent")))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_label",
        vol.Required("device_id"): str,
        vol.Required("label_id"): str,
        vol.Required("add"): bool,
    }
)
@callback
def ws_device_label(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Put a label on a device or take it off; never deletes the label."""
    _page_act(
        hass, connection, msg,
        lambda c: c.page_label(msg["device_id"], msg["label_id"], msg["add"]),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_new_area",
        vol.Required("device_id"): str,
        vol.Required("name"): str,
        vol.Optional("confirm", default=False): bool,
        vol.Optional("source", default="device_page"): vol.In(ACT_SOURCES),
    }
)
@callback
def ws_device_new_area(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Make an area and move a device into it."""
    _page_act(
        hass, connection, msg,
        lambda c: c.page_from(
            msg["source"], lambda: c.page_new_area(msg["device_id"], msg["name"], msg["confirm"])
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_new_label",
        vol.Required("device_id"): str,
        vol.Required("name"): str,
    }
)
@callback
def ws_device_new_label(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Make a label and put it on a device."""
    _page_act(hass, connection, msg, lambda c: c.page_new_label(msg["device_id"], msg["name"]))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_battery",
        vol.Required("device_id"): str,
        vol.Required("action"): vol.In(["date", "yes", "no"]),
        vol.Optional("day"): str,
    }
)
@callback
def ws_device_battery(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set the day of a battery replacement (rule BAT-07), or answer
    Device Sentinel's question about a rise (rule BAT-06)."""
    _page_act(
        hass, connection, msg,
        lambda c: c.battery_answer(msg["device_id"], msg["action"], msg.get("day")),
    )


# One device on a card, a whole card, one written line, or a whole step:
# one of the four, never two (rules REC-07, REC-16).
_ACK_SCHEMA: dict[Any, Any] = {
    vol.Required("type"): "device_sentinel/recommendation_ack",
    vol.Required("on"): bool,
    vol.Exclusive("step", "which"): vol.All(int, vol.Range(min=1, max=9)),
    vol.Exclusive("line", "which"): str,
    vol.Exclusive("kind", "which"): str,
    vol.Exclusive("card", "which"): str,
    vol.Optional("device_id"): str,
}


@websocket_api.require_admin
@websocket_api.websocket_command(_ACK_SCHEMA)
@callback
def ws_recommendation_ack(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Tick or untick one device on one card, a whole card, one written
    line, or a whole step (rules REC-07, REC-16)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        if "step" in msg:
            coordinator.set_recommendation_step_ack(msg["step"], msg["on"])
            connection.send_result(msg["id"], {})
            return
        coordinator.set_recommendation_ack(
            msg["on"], kind=msg.get("kind"), device_id=msg.get("device_id"), line=msg.get("line"),
            card=msg.get("card"),
        )
    except ValueError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    connection.send_result(msg["id"], {})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "device_sentinel/recommendation_steps", vol.Required("all"): bool}
)
@callback
def ws_recommendation_steps(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Show every recommendation at once, or go back to the steps
    (rule REC-16)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        coordinator.set_recommendation_steps_all(msg["all"])
    except ValueError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    connection.send_result(msg["id"], {})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_turn_on",
        vol.Required("device_id"): str,
        vol.Required("kind"): vol.In(
            ["last_seen", "node_status", "battery", "signal", "voltage", "firmware", "hub_link", "watch"]
        ),
        vol.Optional("source", default="device_page"): vol.In(ACT_SOURCES),
    }
)
@callback
def ws_device_turn_on(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Switch on one device's own entities of one kind (rule REC-05).

    Admin only, one device and one kind, since nothing switches on a
    whole kind at once. Recorded with where it was pressed, its device
    page or a Recommendations card (rule BRIEF-07).
    """
    _page_act(
        hass, connection, msg,
        lambda c: c.page_from(
            msg["source"],
            lambda: {"enabled": c.page_turn_on(msg["device_id"], msg["kind"])},
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_mute",
        vol.Required("device_id"): str,
        vol.Required("kind"): vol.In(["everything", "freeze", "unavailable", "battery", "signal"]),
        vol.Required("on"): bool,
        # Where the press was made, for the brief's line (rule BRIEF-07).
        vol.Optional("source", default="device_page"): vol.In(list(MUTE_SOURCES_SAID)),
    }
)
@callback
def ws_device_mute(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set or lift one kind of mute on a device, as Settings does."""
    _page_act(
        hass, connection, msg,
        lambda c: c.page_set_mute(msg["device_id"], msg["kind"], msg["on"], msg["source"]),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_restart",
        vol.Required("device_id"): str,
        # "live", "cached", or "same" for its integration's setting.
        vol.Required("mode"): vol.In(["same", "live", "cached"]),
        vol.Optional("source", default="device_page"): vol.In(["device_page", "recommendations"]),
    }
)
@callback
def ws_device_restart(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set how the device's model is read after a restart (rule WATCH-12)."""
    mode = None if msg["mode"] == "same" else msg["mode"]
    _page_act(
        hass, connection, msg,
        lambda c: c.page_from(
            msg["source"], lambda: c.page_set_restart(msg["device_id"], mode)
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_confirm_back",
        vol.Required("device_id"): str,
        # Also set its model to report live.
        vol.Optional("live", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_device_confirm_back(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """It's Back: a person says the device is working (rule WATCH-12).

    The Home Assistant user who pressed it is named in the alert and
    the Daily Brief; a press with no user is told as made on the
    dashboard.
    """
    who = None
    user = connection.user
    if user is not None and not user.system_generated and user.name:
        who = str(user.name)
    _page_act(
        hass, connection, msg,
        lambda c: c.page_confirm_back(msg["device_id"], who, msg["live"]),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/device_exclude",
        vol.Required("device_id"): str,
        vol.Required("on"): bool,
        # Where it was pressed, for the brief's row (rule BRIEF-07): the
        # Never Reported card offers it too (rule REC-15).
        vol.Optional("source", default="device_page"): vol.In(["device_page", "devices_tab", "recommendations"]),
    }
)
@callback
def ws_device_exclude(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Exclude one device, or take it back, as Settings does (rule MUTE-03)."""
    _page_act(
        hass, connection, msg,
        lambda c: c.page_set_excluded(msg["device_id"], msg["on"], msg["source"]),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/dashboard_mode",
        vol.Required("mode"): vol.In(list(DASHBOARD_MODES)),
    }
)
@callback
def ws_dashboard_mode(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Keep the view pressed on the dashboard, Simple or Advanced, as the
    setting the next visit opens with (rule DASH-03)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    coordinator.page_set_dashboard_mode(msg["mode"])
    connection.send_result(msg["id"], {})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/integration_exclude",
        vol.Required("domain"): str,
        vol.Required("on"): bool,
        # Where it was pressed, for the brief's row (rule BRIEF-07).
        vol.Optional("source", default="integration_page"): vol.In(["integration_page", "integrations_tab", "recommendations_tab"]),
    }
)
@callback
def ws_integration_exclude(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Exclude an integration, or take it back, from its page (rule MUTE-03).

    Only an integration that owns a device has a page that offers it."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    if coordinator.dashboard_integration(msg["domain"]) is None:
        connection.send_error(msg["id"], "not_found", "No device belongs to that integration")
        return
    try:
        coordinator.page_set_integration_excluded(msg["domain"], msg["on"], msg["source"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "refused", str(err) or "Home Assistant refused the change")
        return
    connection.send_result(msg["id"], {})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/integration_mute",
        vol.Required("domain"): str,
        vol.Required("kind"): vol.In(["everything", "freeze", "battery", "signal"]),
        vol.Required("on"): bool,
        vol.Optional("source", default="integrations_tab"): vol.In(["integrations_tab", "integration_page"]),
    }
)
@callback
def ws_integration_mute(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Mute a whole integration for one kind, or lift it, from the
    Integrations tab or the integration's page (rule MUTE-03)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    if coordinator.dashboard_integration(msg["domain"]) is None:
        connection.send_error(msg["id"], "not_found", "No device belongs to that integration")
        return
    try:
        coordinator.page_set_integration_mute(msg["domain"], msg["kind"], msg["on"], msg["source"])
    except ValueError as err:
        connection.send_error(msg["id"], "refused", str(err))
        return
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "refused", str(err) or "Home Assistant refused the change")
        return
    connection.send_result(msg["id"], {})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "device_sentinel/brief", vol.Optional("day"): str}
)
@callback
def ws_brief(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return one day of the brief. Without a day, today."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    asked = msg.get("day")
    if asked is None:
        day = dt_util.now().date()
    else:
        try:
            day = date.fromisoformat(asked)
        except ValueError:
            connection.send_error(msg["id"], "not_found", "That is not a day")
            return
    page = coordinator.dashboard_brief(day)
    if page is None:
        connection.send_error(msg["id"], "not_found", "That day is no longer kept")
        return
    connection.send_result(msg["id"], page)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/battery_trends"})
@websocket_api.async_response
async def ws_battery_trends(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the Battery Trends tab, built in the executor as Signal
    Trends is, so that Home Assistant does not wait for it."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        page = await hass.async_add_executor_job(coordinator.battery_trends)
    except RuntimeError:
        # A device was added or removed while it read them: once more,
        # where nothing can change underneath.
        page = coordinator.battery_trends()
    connection.send_result(msg["id"], page)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "device_sentinel/signal_trends"})
@websocket_api.async_response
async def ws_signal_trends(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the Signal Trends tab.

    Built in the executor, as the reports are, because the tab judges
    every stored day of every device, about 100 ms, and on the event
    loop all of Home Assistant would wait while it did.
    It reads the same records the report writer reads from the
    executor, and its list of watched records is a copy taken when it
    starts.
    """
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    page = await hass.async_add_executor_job(coordinator.signal_trends)
    connection.send_result(msg["id"], page)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/whats_new",
        # The page opened: what it shows is told (rule DASH-21).
        vol.Optional("seen", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_whats_new(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The What's New tab (rule DASH-21)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    lines = await coordinator.async_whats_new_lines()
    view = coordinator.whats_new_view(lines)
    view["files"] = await coordinator.async_whats_new_files()
    if msg["seen"]:
        coordinator.whats_new_seen()
    connection.send_result(msg["id"], view)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "device_sentinel/whats_new_hide", vol.Required("hidden"): bool}
)
@callback
def ws_whats_new_hide(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The tick: the tab is hidden until the installed version changes
    (rule DASH-21)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    coordinator.whats_new_hide(msg["hidden"])
    connection.send_result(msg["id"], {"shown": coordinator.whats_new_shown()})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/whats_new_switch",
        # A Hardware to Study choice by its label, or Share Names.
        vol.Optional("study"): str,
        vol.Optional("share_names"): bool,
        vol.Optional("extended"): bool,
        vol.Optional("on"): bool,
    }
)
@callback
def ws_whats_new_switch(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A switch on the What's New tab: it writes the same setting as the
    Extended Diagnostics screen, at once (rule DASH-21)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        if "extended" in msg:
            coordinator.whats_new_set_option(CONF_EXTENDED_DIAGNOSTICS, bool(msg["extended"]))
        elif "share_names" in msg:
            coordinator.whats_new_set_option(CONF_SHARE_NAMES, bool(msg["share_names"]))
        elif "study" in msg:
            from .config_flow import _studiable  # noqa: PLC0415 - the Settings screen's own list

            label = msg["study"]
            chosen = hardware_choices(coordinator.entry.options)
            if label not in set(_studiable(hass)) | set(chosen):
                connection.send_error(msg["id"], "not_found", "This house has no such hardware to study")
                return
            if msg.get("on") and not extended_on(coordinator.entry.options):
                # Off, no box can be ticked (rule STACK-11).
                connection.send_error(msg["id"], "refused", "Turn on Extended Diagnostics first")
                return
            if msg.get("on") and label not in chosen:
                chosen.append(label)
            elif not msg.get("on") and label in chosen:
                chosen.remove(label)
            coordinator.whats_new_set_option(CONF_STUDY_HARDWARE, sorted(chosen))
        else:
            connection.send_error(msg["id"], "invalid", "Nothing to switch")
            return
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "refused", str(err) or "Home Assistant refused the change")
        return
    connection.send_result(msg["id"], {})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/whats_new_file",
        vol.Required("name"): vol.In(WHATS_NEW_FILES),
    }
)
@websocket_api.async_response
async def ws_whats_new_file(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """One file a GitHub form asks for, from Device Sentinel's own folder,
    for the page to download through the browser (rule DASH-21)."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    text = await coordinator.async_whats_new_file(msg["name"])
    if text is None:
        connection.send_error(msg["id"], "not_found", f"{msg['name']} is not there yet")
        return
    connection.send_result(msg["id"], {"name": msg["name"], "text": text})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/settings",
        vol.Optional("language"): str,
    }
)
@websocket_api.async_response
async def ws_settings(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The Settings page: Configure's screens under six headings
    (rule DASH-22)."""
    from .settings_tab import SettingsError, async_settings_page  # noqa: PLC0415 - loaded with the page

    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        page = await async_settings_page(hass, coordinator.entry, msg.get("language"))
    except SettingsError as err:
        connection.send_error(msg["id"], "refused", str(err))
        return
    connection.send_result(msg["id"], page)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "device_sentinel/settings_save",
        vol.Required("values"): dict,
        vol.Optional("language"): str,
    }
)
@websocket_api.async_response
async def ws_settings_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Save the Settings page through Configure itself (rule DASH-22)."""
    from .settings_tab import SettingsError, async_save_settings  # noqa: PLC0415 - loaded with the page

    coordinator = _coordinator(hass)
    if coordinator is None:
        _not_loaded(connection, msg["id"])
        return
    try:
        result = await async_save_settings(hass, coordinator.entry, msg["values"], msg.get("language"))
    except SettingsError as err:
        connection.send_error(msg["id"], "refused", str(err))
        return
    connection.send_result(msg["id"], result)
