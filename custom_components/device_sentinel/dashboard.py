# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: dashboard.py, Version: 0.33.14 (2026-12-31)

"""What the dashboard reads from the coordinator.

Two things, both small. The change marker is a counter that moves when
something a person would want to see has happened: a problem opened,
closed or changed, a system event was recorded, or midnight folded a
new day. The dashboard's Refresh button changes colour when the marker
has moved past the snapshot on screen. The header status is the same
facts the bridge, broker and Wi-Fi sensors show, read from the same
coordinator properties, so the dashboard and the entities can never
disagree.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import label_registry as lr
from homeassistant.loader import async_get_loaded_integration
from homeassistant.util import dt as dt_util

import math
from datetime import date, timedelta

from .daily_dates import FAMILY_GAP, FAMILY_SIGNAL, dates_for, on_calendar
from .device_addresses import addresses, shown
from .battery_projection import battery_projection
from .detect_battery import battery_today, volts_coarse
from .detect_signal import signal_start
from .report_battery import (
    battery_calendar,
    battery_heard_days,
    battery_month_drop,
    battery_quiet,
    battery_sentence,
    battery_stopped,
    battery_words,
    battery_trend,
)
from . import stacks
from .removed_days import counted_gaps, gap_dates, is_counted, removed_dates
from .response_views import windows
from .const import (
    REJOIN_HELP,
    SHORT_DROP_HELP,
    AUTO_EXCLUDED_INTEGRATIONS,
    CONF_BATTERY_MUTED_INTEGRATIONS,
    CONF_FREEZE_MUTED_INTEGRATIONS,
    CONF_SIGNAL_MUTED_INTEGRATIONS,
    EXCLUDE_GROUP_COPIES,
    EXCLUDE_GROUP_REASONS,
    EXCLUDE_GROUPS,
    EXCLUDE_MEDIA_MORE,
    EXCLUSION_OFFER_REASONS,
    LIBRARY_FALSE_ALERTS,
    LOGGER,
    RECOMMENDATION_LIBRARY,
    ROUTER_INTEGRATIONS,
    TODO_KIND_SEVERITY,
    BATTERY_STEPS_COARSE,
    BATTERY_MODEL_PACE_MIN_OTHERS,
    BATTERY_FIT_MIN_DAYS,
    CLIP_START_DAYS,
    CONF_DASHBOARD_MODE,
    DASHBOARD_MODES,
    DEFAULT_DASHBOARD_MODE,
    SET_ASIDE_NO_ENTITIES,
    SET_ASIDE_NOTICES_ONLY,
    STANDING_NOTICES_ONLY,
    SET_ASIDE_EXCLUDED,
    RULE_LOGNORMAL,
    STACK_DISPLAY_NAMES,
    DEV_LOGNORMAL_DAYS,
    DEV_LOGNORMAL_REASON,
    LOGNORMAL_RESTART_REASONS,
    CONNECTS_WORDS,
    BATTERY_STEPS_SMOOTH,
    BATTERY_WEEK_DAYS,
    TODO_KIND_FLAPPING,
    BATTERY_STEPS_WORDS,
    BROKER_RIDER_DOMAINS,
    SYS_DETAIL,
    SIGNAL_LQI_FULL,
    SIGNAL_SCALE_LQI,
    SIGNAL_TREND_MIN_DAYS,
    DATA_INCIDENTS,
    INC_DEVICE_ID,
    INC_EVENT,
    INC_KIND,
    INC_NAME,
    INC_WHEN,
    INCIDENT_KEEP_DAYS,
    INCIDENT_OPENED,
    INCIDENT_RESOLVED,
    REPEAT_WINDOW_DAYS,
    TODO_KINDS,
    TODO_KIND_FAMILIES,
    TODO_KIND_FROZEN,
    TODO_KIND_NEVER_REPORTED,
    TODO_KIND_UNAVAILABLE,
    TODO_KIND_UNKNOWN,
    TODO_UID,
    BATTERY_READABLE_MAX,
    DEV_SIGNAL_DAILY_COUNT,
    STARTUP_GRACE_SECONDS,
    SYS_MAINTENANCE_CLOSED,
    SYS_MAINTENANCE_OPEN,
    SYS_RESTART,
    SYS_STORM_CLOSED,
    SYS_UNCLEAN_RESTART,
    DAILY_MAX_KEEP,
    DATA_DEVICES,
    DEV_BATTERY_VOLTS_FALLING_SINCE,
    DEV_BATTERY_VOLTS_TODAY_HIGH,
    DATA_EPISODES,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_LOW,
    DEV_BATTERY_RAW_SCALE,
    DEV_BATTERY_VALUE,
    DEV_DAILY_DATES,
    DEV_DAILY_MAX,
    DEV_EVENT_COUNT,
    DEV_FIRMWARE_HISTORY,
    DEV_CONTROLLER_STATUS,
    DEV_RESTARTS,
    DEV_FIRST_OBSERVED,
    DEV_DOWN_FROM,
    DEV_FROZEN_CATEGORY,
    DEV_DOWN_BEGAN_AS,
    FREEZE_CATEGORY_FROZEN,
    FREEZE_CATEGORY_UNAVAILABLE,
    FREEZE_CATEGORY_UNKNOWN,
    DEV_LAST_ACTIVITY,
    DEV_SIGNAL_DAILY_P5,
    DEV_SIGNAL_DAILY_P50,
    DEV_SIGNAL_DAILY_RAIL,
    DEV_SIGNAL_SCALE,
    DEV_SIGNAL_VALUE,
    EP_AT,
    EP_BASIS,
    EP_DEVICE_ID,
    EP_ENDED,
    EP_LAG,
    EP_LEARNED,
    EPISODE_ENDED_RESUMED,
    EP_SINCE,
    EP_WINDOW,
    EPISODE_KEEP_DAYS,
    CONF_MUTED_INTEGRATIONS,
    STANDING_HELPER,
    STATUS_NEVER_REPORTED,
    STATUS_REPORTING,
    STATUS_SET_ASIDE,
    STANDING_NO_HARDWARE,
    DATA_ROUTERS_SEEN,
    DATA_STORM_DAYS,
    DATA_SYSTEM_EVENTS,
    FLOOD_WINDOW_DAYS,
    STACK_Z2M,
    STACK_ZHA,
    STORM_DAY_COUNT,
    STORM_DAY_DATE,
    STORM_DAY_DOMAIN,
    NC_LOST_COORDINATOR,
    SYS_BRIDGE_DOWN,
    SYS_BRIDGE_UP,
    SYS_BROKER_DOWN,
    SYS_BROKER_UP,
    SYS_DEVICES,
    SYS_DURATION,
    SYS_INTEGRATION_DOWN,
    SYS_INTEGRATION_UP,
    SYS_KIND,
    SYS_SCOPE,
    SYS_WHEN,
    SYS_INTERNET_DOWN,
    SYS_INTERNET_UP,
    SYS_WIFI_DOWN,
    SYS_WIFI_UP,
    SYS_WORST,
    TODO_DEVICE_ID,
    TODO_SORT_NAME,
    TODO_STATUS,
    BRIDGE_DOWN,
    BRIDGE_RUNNING,
    BRIDGE_UNKNOWN,
    BROKER_SCOPE,
    BROKER_SENSOR_NAME,
    INTERNET_NAME,
    WIFI_KEY,
    WIFI_BAND_NAME,
    READING_ACCELERATING,
    RELEASE_NOTES_URL,
)
from .escalation import fold, withdrawals_once
from .networks import problem_groups
from .outage_detail import STALLED, pair_key, parse_detail
from .report_brief import REPEAT_PARAGRAPH
from .device_fields import area_name_of, device_field, firmware_field
from .power_source import stands_for_none
from .poller_gaps import gap_step, gap_words, step_words, steps_up_to, steps_words
from .stacks import bridge_name, devices_words, from_cloud, judged_by_clock, poll_gap_floor, shows_status_row



def _good_pair(pair: Any) -> bool:
    """A [reading, moment] pair as the record keeps them."""
    return (
        isinstance(pair, list)
        and len(pair) == 2
        and isinstance(pair[0], str)
        and isinstance(pair[1], (int, float))
        and not isinstance(pair[1], bool)
    )


def _latest_pair(pairs: Any) -> dict[str, Any] | None:
    """The newest reading and when it began, or None (rule STACK-15)."""
    if not isinstance(pairs, list):
        return None
    good = [pair for pair in pairs if _good_pair(pair)]
    if not good:
        return None
    # The first reading is dated when Device Sentinel first read it, at
    # an install or an upgrade, not when it began, so the page says "first
    # read" for it.
    return {
        "value": good[-1][0],
        "since": dt_util.utc_from_timestamp(good[-1][1]).isoformat(),
        "first": len(good) == 1,
    }


def _newest_pairs(pairs: Any) -> list[dict[str, Any]]:
    """Every recorded reading, newest first (rule DEV-17)."""
    if not isinstance(pairs, list):
        return []
    return [
        {"value": pair[0], "at": dt_util.utc_from_timestamp(pair[1]).isoformat()}
        for pair in reversed(pairs)
        if _good_pair(pair)
    ]

class DashboardMixin:
    """The change marker and the header status."""

    def same_hardware(self, device_id: str) -> dict[str, Any] | None:
        """The device's copies, if it is one piece of hardware shown as
        several devices: which copy is watched, and the rest, each with
        its integration. None for a device with no copies (rule WATCH-06)."""
        groups = getattr(self, "_hardware_groups", None) or []
        members = next((g for g in groups if device_id in g), None)
        if not members:
            return None
        copy_of = getattr(self, "_copy_of", None) or {}
        kept = [d for d in members if d in copy_of.values()]
        watching = sorted(d for d in members if d in self._watched)  # type: ignore[attr-defined]
        # The device the hardware is watched through: the one kept when
        # copies are set aside, or the only watched member. With two
        # watched (restart grace, or one whose entities are all
        # disabled) or none, there is no single answer, so the page
        # words its line from each row instead.
        watched_through = copy_of.get(device_id) or (kept[0] if kept else None) or (
            watching[0] if len(watching) == 1 else None
        )
        records = (self.data or {}).get(DATA_DEVICES, {})  # type: ignore[attr-defined]
        registry = dr.async_get(self.hass)  # type: ignore[attr-defined]

        def row(other: str) -> dict[str, Any]:
            device = registry.async_get(other)
            domain = self._primary_domain(device) if device is not None else None  # type: ignore[attr-defined]
            return {
                "device_id": other,
                "name": self._device_name(other),  # type: ignore[attr-defined]
                # The name shown elsewhere on the page, "UniFi Network",
                # not the domain "unifi".
                "integration": self._integration_name_of(other, domain) if domain else None,
                "domain": domain,
                "watched": other in self._watched,  # type: ignore[attr-defined]
                # Why a clone is not watched: "clone", or the reason it
                # would be set aside anyway, such as an exclusion.
                "set_aside": (self._set_aside.get(other) or (None, None, None))[2],  # type: ignore[attr-defined]
                # A device never watched has no page, so the panel shows
                # its name without a link.
                "has_page": other in records,
            }

        return {
            "watched_through": watched_through,
            "devices": [row(d) for d in sorted(members, key=lambda d: (d != watched_through, d))],
        }

    def iot_class_of(self, domain: str | None) -> str | None:
        """How an integration talks to its devices: its manifest's
        iot_class, read through Home Assistant's public loader, with
        nothing added to Device Sentinel's own manifest."""
        if not domain:
            return None
        try:
            return async_get_loaded_integration(self.hass, domain).iot_class  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - not loaded, or no manifest
            return None

    _change_marker: int
    _change_listeners: list[Callable[[int], None]]

    @property
    def change_marker(self) -> int:
        """The count of changes a person would want to see."""
        return self._change_marker

    @callback
    def _mark_changed(self) -> None:
        """Move the marker and tell every subscriber."""
        self._change_marker += 1
        for listener in list(self._change_listeners):
            listener(self._change_marker)

    @callback
    def async_subscribe_changes(
        self, listener: Callable[[int], None]
    ) -> Callable[[], None]:
        """Call `listener` with the new marker whenever it moves."""
        self._change_listeners.append(listener)

        @callback
        def _remove() -> None:
            if listener in self._change_listeners:
                self._change_listeners.remove(listener)

        return _remove

    def dashboard_status(self) -> dict[str, Any]:
        """Return the header: each part the house has, and maintenance.

        A part appears only where the house has it, the way its sensor
        does: a bridge per stack with a reader, the broker where a
        broker reader runs, Wi-Fi where detection is possible.
        """
        parts: list[dict[str, str]] = []
        for stack in self.bridge_stacks:
            reader = self.bridge_reader(stack)
            state = self.bridge_state(stack) or BRIDGE_UNKNOWN
            # The default topic is probed for compatibility. Until it
            # identifies a bridge or reports a state, it is not a status card.
            if (
                stack == STACK_Z2M
                and state == BRIDGE_UNKNOWN
                and getattr(reader, "bridge_device_id", None) is None
            ):
                continue
            parts.append({
                "key": stack,
                "name": bridge_name(stack, reader),
                "state": state,
            })
        # The broker watch runs in every house and reads unknown where
        # there is no MQTT, so the header shows it only where an MQTT
        # integration is configured (rule UP-02).
        if self._broker_reader is not None and self.hass.config_entries.async_entries(
            BROKER_SCOPE
        ):
            parts.append({
                "key": BROKER_SCOPE,
                "name": BROKER_SENSOR_NAME,
                "state": self.broker_state,
            })
        # Also while the router integration has not answered since a
        # restart, so the tile does not come and go with it (rule DASH-16).
        waiting = bool(self.wifi_waiting_for)
        if self.wifi_capable or waiting:
            parts.append({
                "key": WIFI_KEY,
                # "Wi-Fi" in the band; the sensor keeps its entity name,
                # so no automation reading it breaks (rule DASH-16).
                "name": WIFI_BAND_NAME,
                "state": (
                    BRIDGE_DOWN if self.wifi_down_at is not None
                    else BRIDGE_UNKNOWN if waiting and not self.wifi_scan_configured
                    else BRIDGE_RUNNING
                ),
            })
        now = dt_util.utcnow().timestamp()
        until = self._maintenance_until
        is_open = until is not None and now < until
        return {
            "parts": parts,
            "maintenance": {
                "open": is_open,
                "until": dt_util.utc_from_timestamp(until).isoformat() if is_open else None,
                "default_minutes": self.maintenance_minutes,
            },
            "marker": self._change_marker,
            # How many Daily Brief targets a brief can go to now: none greys
            # out the menu's Send Brief (rule DASH-20).
            "brief_targets": len(self.brief_targets_usable()),  # type: ignore[attr-defined]
            # The view the dashboard opens in (rule DASH-03).
            "dashboard": self.dashboard_mode,
            # The release running, for the dashboard's foot (rule DASH-15).
            "release": self.dashboard_release(),
            # Whether the What's New tab is on the row (rule DASH-21).
            "whats_new": self.whats_new_shown(),  # type: ignore[attr-defined]
            # How many batteries it is asking about, for the name of a tab
            # that is read only when it is opened (rule DASH-01).
            "battery_asking": len(self.battery_question_rows()),  # type: ignore[attr-defined]
        }

    def dashboard_release(self) -> dict[str, str | None]:
        """The release running: its name, and a link to its notes.

        The link only where the version reads as a release tag, digits
        and dots, so an odd manifest value prints plain rather than
        building an address from it.
        """
        version = self.version if isinstance(self.version, str) else ""
        tagged = re.fullmatch(r"\d+(?:\.\d+){1,3}", version) is not None
        return {
            "words": f"Device Sentinel {version}".strip(),
            "url": RELEASE_NOTES_URL.format(version=version) if tagged else None,
        }

    @property
    def dashboard_mode(self) -> str:
        """Simple or Advanced, as the Advanced settings screen holds it."""
        mode = self.entry.options.get(CONF_DASHBOARD_MODE, DEFAULT_DASHBOARD_MODE)
        return mode if mode in DASHBOARD_MODES else DEFAULT_DASHBOARD_MODE


# A bridge's outage belongs to the integration that carries it.
_STACK_DOMAIN = {STACK_Z2M: "mqtt", STACK_ZHA: "zha"}
_OPENERS = {
    SYS_BRIDGE_DOWN: SYS_BRIDGE_UP,
    SYS_BROKER_DOWN: SYS_BROKER_UP,
    SYS_INTEGRATION_DOWN: SYS_INTEGRATION_UP,
    # Wi-Fi belongs to no integration; its outages show on the Networks
    # tab only (rule DASH-17).
    SYS_WIFI_DOWN: SYS_WIFI_UP,
    SYS_INTERNET_DOWN: SYS_INTERNET_UP,
}
_CLOSERS = {closer: opener for opener, closer in _OPENERS.items()}
OUTAGE_WINDOW_DAYS = 14


def _why_down(opened: dict[str, Any] | None) -> str:
    """Why a bridge went down, where Zigbee2MQTT said so (rule STACK-29)."""
    if opened is None or opened.get(SYS_DETAIL) != NC_LOST_COORDINATOR:
        return ""
    return ", which lost its connection to the coordinator"


class IntegrationViewMixin:
    """The Integrations tab and each integration's page."""

    def _outage_owner(self, kind: str, scope: Any) -> str | None:
        if kind in (SYS_BRIDGE_DOWN, SYS_BRIDGE_UP):
            return _STACK_DOMAIN.get(scope, scope)
        if kind in (SYS_BROKER_DOWN, SYS_BROKER_UP):
            return BROKER_SCOPE
        if kind in (SYS_INTEGRATION_DOWN, SYS_INTEGRATION_UP):
            return scope
        return None

    def _outage_label(self, kind: str, scope: Any, detail: Any = None) -> str:
        if kind in (SYS_BRIDGE_DOWN, SYS_BRIDGE_UP):
            return bridge_name(str(scope), self.bridge_reader(scope))  # type: ignore[attr-defined]
        if kind in (SYS_BROKER_DOWN, SYS_BROKER_UP):
            return BROKER_SENSOR_NAME
        if kind in (SYS_WIFI_DOWN, SYS_WIFI_UP):
            return WIFI_BAND_NAME
        if kind in (SYS_INTERNET_DOWN, SYS_INTERNET_UP):
            return INTERNET_NAME
        # One device's own entry: named by the device, whose connection
        # it is, rather than as the whole integration.
        device = self.outage_device_name(detail)
        if device is not None:
            return f"{device} ({self._integration_title(str(scope))} connection)"
        # A poller that stopped updating while loaded (rule UP-17).
        if parse_detail(detail)[2] == STALLED:
            return f"{self._integration_title(str(scope))} stopped updating"
        return f"{self._integration_title(str(scope))} integration"

    def integration_outages(self) -> dict[str, list[dict[str, Any]]]:
        """Every outage of the last fourteen days, by owning integration.

        Each down is paired with its own return by kind and scope. The
        return carries the length and how many devices the outage took;
        an outage with no return yet is open. Newest first (rule UP-11).
        """
        by_owner: dict[str, list[dict[str, Any]]] = {}
        for kind, scope, outage in self.paired_outages(OUTAGE_WINDOW_DAYS):
            owner = self._outage_owner(kind, scope)
            if owner is not None:
                by_owner.setdefault(owner, []).append(outage)
        return by_owner

    def paired_outages(self, days: int) -> list[tuple[str, Any, dict[str, Any]]]:
        """Every outage that began in the last `days` days, newest first,
        each with the kind of its down and its scope.

        Bridges, the broker, integrations and Wi-Fi. Each down is paired
        with its own return by kind, scope and entry (rule UP-11).
        """
        now = dt_util.utcnow().timestamp()
        since = now - days * 86400.0
        rows = sorted(
            (row for row in self.data.get(DATA_SYSTEM_EVENTS) or [] if isinstance(row, dict)),
            key=lambda row: row.get(SYS_WHEN) or 0,
        )
        open_rows: dict[tuple[str, Any, Any], dict[str, Any]] = {}
        found: list[tuple[str, Any, dict[str, Any]]] = []
        for row in rows:
            kind, scope, when = row.get(SYS_KIND), row.get(SYS_SCOPE), row.get(SYS_WHEN)
            if not isinstance(when, (int, float)) or isinstance(when, bool):
                continue
            if not isinstance(kind, str) or not (kind in _OPENERS or kind in _CLOSERS):
                continue
            # Paired by entry too, so two entries of one integration
            # are two outages.
            entry = pair_key(kind, scope, row.get(SYS_DETAIL))[2]
            if kind in _OPENERS:
                open_rows[(kind, scope, entry)] = row
                continue
            opener = _CLOSERS[kind]
            opened = open_rows.pop((opener, scope, entry), None)
            duration = row.get(SYS_DURATION)
            if isinstance(duration, bool):
                duration = None
            went_down = (
                opened[SYS_WHEN] if opened is not None
                else when - duration if isinstance(duration, (int, float))
                else when
            )
            if went_down < since:
                continue
            found.append((opener, scope, {
                "went_down": dt_util.utc_from_timestamp(went_down).isoformat(),
                "what": self._outage_label(kind, scope, row.get(SYS_DETAIL)) + _why_down(opened),
                "duration": duration if isinstance(duration, (int, float)) else None,
                "devices": row.get(SYS_DEVICES),
                "worst": row.get(SYS_WORST),
                "open": False,
            }))
        for (kind, scope, entry), row in open_rows.items():
            if row[SYS_WHEN] < since:
                continue
            # An older integration outage names no entry and never meets
            # its return, so it would read "still down" while its devices
            # report. It is left off, because the entry-named rows tell
            # its outages (rule UP-05).
            if kind == SYS_INTEGRATION_DOWN and entry is None:
                continue
            # A Wi-Fi outage is open only while one stands: a down left
            # without its return by a restart is not still down.
            if kind == SYS_WIFI_DOWN and self.wifi_down_at is None:  # type: ignore[attr-defined]
                continue
            if kind == SYS_INTERNET_DOWN and self.internet_down_at is None:  # type: ignore[attr-defined]
                continue
            found.append((kind, scope, {
                "went_down": dt_util.utc_from_timestamp(row[SYS_WHEN]).isoformat(),
                "what": self._outage_label(kind, scope, row.get(SYS_DETAIL)) + _why_down(row),
                "duration": None,
                # Wi-Fi's down carries the devices it watches; the
                # others say how many went only with their return.
                "devices": row.get(SYS_DEVICES) if kind == SYS_WIFI_DOWN else None,
                "worst": None,
                "open": True,
            }))
        found.sort(key=lambda item: item[2]["went_down"], reverse=True)
        return found

    def _is_helper(self, domain: str) -> bool:
        """Return whether Home Assistant marks this integration a helper.

        Read from the integration's own manifest, so no list of helpers
        is kept here and one added next year is told apart too. An
        integration not loaded, or unknown, reads as no helper.
        """
        try:
            integration = async_get_loaded_integration(self.hass, domain)
        except Exception:  # noqa: BLE001 - an unknown domain is not a helper
            return False
        return getattr(integration, "integration_type", None) == "helper"

    def _rider_devices(self, domain: str) -> list[dict[str, Any]]:
        """The watched devices an integration with no hardware adds
        entities to, each with its area and those entities."""
        devices = dr.async_get(self.hass)
        listed = []
        for device_id, by_platform in self._foreign_ids.items():
            entities = by_platform.get(domain)
            if not entities or device_id not in self._watched:
                continue
            device = devices.async_get(device_id)
            area_name = area_name_of(self.hass, device)
            listed.append({
                "device_id": device_id,
                "name": self._device_name(device_id),
                "area": area_name,
                "entities": sorted(entities),
            })
        listed.sort(key=lambda row: str(row["name"]).lower())
        return listed

    def _integration_standing(self, domain: str, watched: int) -> str:
        if domain in self.excluded_integrations:
            return "excluded"
        if domain in set(self.entry.options.get(CONF_MUTED_INTEGRATIONS, [])):
            return "muted"
        if not watched and domain in self._no_hardware_integrations:
            return STANDING_HELPER if self._is_helper(domain) else STANDING_NO_HARDWARE
        if not watched:
            # Every one of its devices excluded on its own reads
            # excluded, not service only (rule MUTE-03).
            reasons = {
                reason for _name, owner, reason in self._set_aside.values()  # type: ignore[attr-defined]
                if owner == domain
            }
            if reasons == {SET_ASIDE_EXCLUDED}:
                return "excluded"
            # Every device set aside for having nothing but firmware
            # notices or command buttons switched on, which "service
            # only" would misdescribe (rule WATCH-04).
            if reasons and reasons <= {SET_ASIDE_NOTICES_ONLY, SET_ASIDE_NO_ENTITIES}:
                # Either reason, alone or together.
                return STANDING_NOTICES_ONLY
        return "watched" if watched else "service"

    def _problem_text(self, item: dict[str, Any]) -> str:
        """One device's reasons, worst first, each with its own age where
        it has more than one, so a short outage on a device with an old
        battery fault does not take the battery's age (rule LIST-10)."""
        kinds = item.get(TODO_KINDS) or {}
        reasons = self.problem_reasons(item.get(TODO_DEVICE_ID), kinds)  # type: ignore[attr-defined]
        if len(reasons) < 2:
            return reasons[0][0] if reasons else self.problem_view(item, {})["reason"]  # type: ignore[attr-defined]
        now = dt_util.utcnow().timestamp()
        return ", ".join(
            f"{reason} {self._human_span(now - since)}"
            if (since := self._began_of({kind: kinds.get(kind)}, kind)) is not None  # type: ignore[attr-defined]
            else reason
            for reason, kind in reasons
        )

    def _problems_by_device(self) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for item in self.todo_items:
            found[item[TODO_DEVICE_ID]] = {
                "problem": self._problem_text(item),
                "acknowledged": item.get(TODO_STATUS) == "completed",
                # Its problem groups, for the Devices tab's Problem
                # filter (rule DASH-17).
                "groups": problem_groups(item.get(TODO_KINDS)),
            }
        return found

    def gap_section(self, domain: str, name: str) -> dict[str, Any] | None:
        """The Reporting Gaps section of an integration's page: its two
        charts and what they decide, for an integration that reports on
        a schedule or whose speed is known (rule UP-20). None for any
        other."""
        known = self.is_known_poller(domain)  # type: ignore[attr-defined]
        if not known and poll_gap_floor(domain) is None:
            return None
        reading = self.poller_gap_reading(domain)  # type: ignore[attr-defined]
        long, short = reading["long"], reading["short"]
        floor = reading["floor"]
        floor_step = gap_step(floor) if floor is not None else None
        source = from_cloud(domain) and f"{name}'s cloud" or name
        seen = [step for window in (long, short) for step, _count in window["counts"]]
        if floor_step is not None:
            seen.append(floor_step)
        axis = [step for step in steps_up_to(max(seen)) if step >= min(seen)] if seen else []
        # Each integration names the steps its own chart uses, so Tado's
        # reads in 5-minute steps (rule UP-20).
        steps = steps_words(axis)
        intro = [
            f"These charts are for {name}'s integration, not its devices. {source} sends updates on a "
            f"schedule, so Device Sentinel learns {name}'s normal reporting interval. When no {name} "
            f"device has updated for twice that learned interval (gap), {name} is listed as Stopped Updating.",
            f"Each bar is a gap between updates{f', {steps}' if steps else ''}. Its height is the number of "
            "days that gap was seen. A gap is regular when its bar reaches the dashed line.",
        ]

        def chart(window: dict[str, Any]) -> dict[str, Any]:
            days, need, recorded = window["days"], window["need"], window["recorded"]
            title = f"Last {days} Days"
            detail = (
                f"Learning: {recorded} of {need} days recorded" if recorded < need
                else f"{recorded} days recorded · regular at {need} days"
            )
            counts = dict(window["counts"])
            return {
                "title": title,
                "detail": detail,
                "need": need,
                "regular": window["regular"],
                "bars": [{"step": step, "label": step_words(step), "days": counts.get(step, 0)} for step in axis],
            }

        lines: list[str] = []
        long_step, short_step = long["regular"], short["regular"]
        if long_step is not None and short_step is not None:
            lines.append(
                f"{name}'s gap measured {gap_words(long_step)} from the last {long['days']} days and "
                f"{gap_words(short_step)} from the last {short['days']} days. In order to eliminate false "
                "detection, the larger of the two measurements will be used."
            )
        elif long_step is not None or short_step is not None:
            have, lack = (long, short) if long_step is not None else (short, long)
            lines.append(
                f"{name}'s gap measured {gap_words(have['regular'])} from the last {have['days']} days. "
                f"The last {lack['days']} days have no regular gap yet."
            )
        if reading["source"] == "floor" and floor_step is not None:
            lines.append(f"{name}'s known polling gap is {gap_words(floor_step)}, so a shorter measurement is not used.")
        elif reading["source"] == "known" and floor_step is not None:
            lines.append(
                f"{name}'s gap has not been measured yet. {name}'s known polling gap of "
                f"{gap_words(floor_step)} is used until it is."
            )
        elif reading["source"] == "earlier":
            earlier = gap_step(reading["gap"])
            lines.append(
                f"{name}'s gap has not been measured yet, so the gap Device Sentinel found earlier, "
                f"{gap_words(earlier if earlier is not None else 0)}, is used until it is."
            )
        elif reading["source"] is None:
            lines.append("No gap is regular yet, so Stopped Updating is not checked until one is.")
        stop = reading["stop_after"]
        if stop is not None and not known:
            lines.append(
                f"Stopped Updating is checked once Device Sentinel has seen {name}'s devices update together."
            )
        elif stop is not None:
            minutes = int(round(stop / 60.0))
            after = (
                f"{minutes} minutes" if minutes < 120
                else f"{minutes // 60} hours" + (f" {minutes % 60} minutes" if minutes % 60 else "")
            )
            if reading["gap"] is not None and reading["gap"] * 2 < stop:
                lines.append(
                    f"Stopped Updating is never checked sooner than 10 minutes, so {name} is listed as "
                    f"Stopped Updating after 10 minutes with no update from any {name} device."
                )
            else:
                lines.append(f"{name} is listed as Stopped Updating after {after} with no update from any {name} device.")
        return {
            "intro": intro,
            "charts": [chart(long), chart(short)],
            "floor": floor_step,
            "floor_words": f"{name}'s known gap" if floor_step is not None else None,
            "lines": lines,
        }

    def _bursts(self, domain: str) -> int:
        earliest = (dt_util.now().date() - timedelta(days=FLOOD_WINDOW_DAYS)).isoformat()
        total = 0
        for row in self.data.get(DATA_STORM_DAYS) or []:
            if (
                isinstance(row, dict)
                and row.get(STORM_DAY_DOMAIN) == domain
                and str(row.get(STORM_DAY_DATE) or "") >= earliest
            ):
                total += int(row.get(STORM_DAY_COUNT) or 0)
        return total

    def exclusion_reason(self, domain: str, noisy: set[str] | None = None) -> str | None:
        """Why Device Sentinel recommends excluding this integration, or
        None: one reason, from the one list the Recommendations tab
        reads too (rule MUTE-02). A poller is never recommended for
        exclusion: it is watched as a whole, and its line on the
        Recommendations tab says what that covers (rule UP-18)."""
        if domain in ROUTER_INTEGRATIONS:
            return EXCLUSION_OFFER_REASONS["router"]
        if domain in EXCLUSION_OFFER_REASONS:
            return EXCLUSION_OFFER_REASONS[domain]
        for group, members in EXCLUDE_GROUPS.items():
            if domain in members:
                return EXCLUDE_GROUP_REASONS[group]
        if (
            domain in AUTO_EXCLUDED_INTEGRATIONS
            or domain in RECOMMENDATION_LIBRARY[LIBRARY_FALSE_ALERTS]
            or domain in EXCLUDE_MEDIA_MORE
        ):
            return EXCLUSION_OFFER_REASONS["media"]
        if self._is_helper(domain):
            return EXCLUDE_GROUP_REASONS[EXCLUDE_GROUP_COPIES]
        return None

    def recommended_exclusions(self) -> dict[str, str]:
        """Each integration with its own card on the Recommendations tab,
        and why: one Device Sentinel recommends excluding, with a
        watched device, neither excluded nor muted for everything. A
        poller has its own line instead. Worked out each time, so an
        exclusion taken back brings the card back; only its tick keeps
        it quiet (rules MUTE-02, REC-03)."""
        excluded = self.excluded_integrations
        muted = set(self.entry.options.get(CONF_MUTED_INTEGRATIONS, []) or [])
        found: dict[str, str] = {}
        for domain in sorted(set(self._watched.values())):  # type: ignore[attr-defined]
            if domain in excluded or domain in muted:
                continue
            why = self.exclusion_reason(domain, noisy=set())
            if why is not None:
                found[domain] = why
        return found

    def _exclusion_settled(self) -> set[str]:
        """The integrations whose exclusion the person has answered:
        muted for everything, or kept watching with the tick on their
        card or line. The Integrations tab does not recommend them
        (rules MUTE-02, REC-03)."""
        settled = set(self.entry.options.get(CONF_MUTED_INTEGRATIONS, []) or [])
        ticked = {line["key"] for line in self.recommendation_lines() if line.get("acknowledged")}  # type: ignore[attr-defined]
        settled |= {key.split(":", 1)[1] for key in ticked if key.startswith(("noisy:", "offer:"))}
        return settled

    def poller_notes(self) -> dict[str, str]:
        """What Device Sentinel can and cannot see through each polling
        integration, by domain: a note on its row of the Integrations
        tab and on its own page, never a recommendation, since there is
        nothing to act on (rule UP-18)."""
        return {
            key.split(":", 1)[1]: text
            for key, text in self._noisy_integration_entries()  # type: ignore[attr-defined]
            if key.startswith("noisy:")
        }

    def _noisy_domains(self) -> set[str]:
        return {
            key.split(":", 1)[1]
            for key, _text in self._noisy_integration_entries()  # type: ignore[attr-defined]
            if key.startswith("noisy:")
        }

    def _integration_trouble(self) -> dict[str, dict[str, int]]:
        """What is wrong now on each integration's devices: each item
        not ticked, counted by its worst kind (rule DASH-16)."""
        found: dict[str, dict[str, int]] = {}
        for item in self.todo_items:
            if item.get(TODO_STATUS) == "completed":
                continue
            domain = self._watched.get(item.get(TODO_DEVICE_ID))  # type: ignore[attr-defined]
            kinds = item.get(TODO_KINDS) or {}
            worst = next((kind for kind in TODO_KIND_SEVERITY if kind in kinds), None)
            if domain is None or worst is None:
                continue
            counts = found.setdefault(domain, {})
            counts[worst] = counts.get(worst, 0) + 1
        return found

    def dashboard_integrations(self) -> list[dict[str, Any]]:
        """One row per integration that owns a device, by name. Each row
        carries its exclusion and its four mutes, so the tab's buttons
        show what is on, the reason Device Sentinel recommends excluding
        it, and what is wrong now (rules MUTE-02, MUTE-03)."""
        rows = self.classification_rows()
        problems = self._problems_by_device()
        outages = self.integration_outages()
        # Excluded by Device Sentinel when first seen, not by the person
        # from a card.
        seen_routers = set(self.data.get(DATA_ROUTERS_SEEN) or []) - set(self.exclusion_offers())
        domains: dict[str, dict[str, int]] = {}
        for row in rows:
            count = domains.setdefault(row["integration"], {
                "watched": 0, "muted": 0, "set_aside": 0, "problems": 0, "acknowledged": 0,
            })
            if row["watched"]:
                count["watched"] += 1
            else:
                count["set_aside"] += 1
            # The global mute alone: the MUTED cell also carries the
            # battery, signal and freeze mutes, and a phone muted for
            # battery only is not a muted device.
            if row["muted_global"]:
                count["muted"] += 1
            problem = problems.get(row["device_id"])
            if problem is not None:
                count["acknowledged" if problem["acknowledged"] else "problems"] += 1
        result = []
        options = self.entry.options
        muted_lists = {
            kind: set(options.get(key, []) or [])
            for kind, key in (
                ("everything", CONF_MUTED_INTEGRATIONS),
                ("freeze", CONF_FREEZE_MUTED_INTEGRATIONS),
                ("battery", CONF_BATTERY_MUTED_INTEGRATIONS),
                ("signal", CONF_SIGNAL_MUTED_INTEGRATIONS),
            )
        }
        excluded = self.excluded_integrations
        notes = self.poller_notes()
        noisy = set(notes)
        trouble = self._integration_trouble()
        settled = self._exclusion_settled()
        for domain, count in domains.items():
            standing = self._integration_standing(domain, count["watched"])
            down = next((row for row in outages.get(domain, []) if row["open"]), None)
            result.append({
                "domain": domain,
                "name": self._integration_title(domain),
                "standing": standing,
                "first_seen": standing == "excluded" and domain in seen_routers,
                **count,
                "outages": len(outages.get(domain, [])),
                "devices": count["watched"] + count["set_aside"],
                "excluded": domain in excluded,
                "mutes": {kind: domain in listed for kind, listed in muted_lists.items()},
                "recommended": (
                    None if domain in excluded or domain in settled
                    else self.exclusion_reason(domain, noisy)
                ),
                "trouble": trouble.get(domain, {}),
                "down_since": down["went_down"] if down else None,
                "note": notes.get(domain),
            })
        # An integration with no hardware owns no row above; it is
        # listed so a person can see it and why its entities are not
        # counted. "adds_to" is how many watched devices carry its
        # entities.
        for domain in sorted(self._no_hardware_integrations - set(domains)):
            adds_to = len([
                device_id
                for device_id, counts in self._foreign_by_device.items()
                if domain in counts and device_id in self._watched
            ])
            result.append({
                "domain": domain,
                "name": self._integration_title(domain),
                "standing": self._integration_standing(domain, 0),
                "first_seen": False,
                "watched": 0, "muted": 0, "set_aside": 0,
                "problems": 0, "acknowledged": 0, "outages": 0,
                "adds_to": adds_to,
            })
        result.sort(key=lambda row: row["name"].lower())
        return result

    def dashboard_integration(self, domain: str) -> dict[str, Any] | None:
        """One integration's page, or None if no device belongs to it.

        An integration with no hardware of its own owns no device, so
        its page is the devices it adds entities to, and those entities
        by id, for a person to open.
        """
        devices = [row for row in self.classification_rows() if row["integration"] == domain]
        if not devices and domain in self._no_hardware_integrations:
            return {
                "domain": domain,
                "name": self._integration_title(domain),
                "standing": self._integration_standing(domain, 0),
                "rider": True,
                "devices": self._rider_devices(domain),
            }
        if not devices:
            return None
        problems = self._problems_by_device()
        records = self.data.get(DATA_DEVICES) or {}
        listed = []
        for row in devices:
            problem = problems.get(row["device_id"])
            listed.append({
                "device_id": row["device_id"],
                "name": row["name"],
                "watched": row["watched"],
                # Whether Device Sentinel has a page for it: a watched
                # device, or one it once watched and keeps a record for
                # (rule DASH-12).
                "page": row["watched"] or (row["device_id"] in records and not self.is_held(row["device_id"])),  # type: ignore[attr-defined]
                "muted": row["muted"],
                # The global mute alone, which the Integrations tab
                # counts (rule DASH-16).
                "muted_global": row["muted_global"],
                "set_aside": row["set_aside"],
                "problem": problem["problem"] if problem else "",
                "acknowledged": bool(problem and problem["acknowledged"]),
            })
        listed.sort(key=lambda row: (
            0 if row["problem"] and not row["acknowledged"] else 1 if row["problem"] else 2,
            row["name"].lower(),
        ))
        title = self._integration_title(domain)
        watched = sum(1 for row in devices if row["watched"])
        # The devices another integration owns that reach Home
        # Assistant through the broker, listed on MQTT's page beneath
        # its own.
        behind_broker: list[dict[str, Any]] = []
        if domain == BROKER_SCOPE:
            for row in self.classification_rows():
                if row["integration"] not in BROKER_RIDER_DOMAINS:
                    continue
                problem = problems.get(row["device_id"])
                behind_broker.append({
                    "device_id": row["device_id"],
                    "name": row["name"],
                    "integration": self._integration_title(row["integration"]),
                    "watched": row["watched"],
                    "muted": row["muted"],
                    "set_aside": row["set_aside"],
                    "problem": problem["problem"] if problem else "",
                    "acknowledged": bool(problem and problem["acknowledged"]),
                })
            behind_broker.sort(key=lambda row: row["name"].lower())
        return {
            "domain": domain,
            "name": title,
            "standing": self._integration_standing(domain, watched),
            "first_seen": domain in (self.data.get(DATA_ROUTERS_SEEN) or [])
            and domain not in self.exclusion_offers()
            and domain in self.excluded_integrations,
            "devices": listed,
            # Its exclusion and its four mutes as they stand, read when
            # the page is opened, so its five buttons are lit as they are
            # (rule MUTE-03).
            "excluded": domain in self.excluded_integrations,
            # A polling integration's note: what Device Sentinel can and
            # cannot see through it (rule UP-18).
            "note": self.poller_notes().get(domain),
            # Why its devices' commands are not timed, when they take
            # commands (rule SIG-28).
            "response_note": self.response_integration_note(domain),  # type: ignore[attr-defined]
            # Whether any of its devices still has the history the
            # midnight after an exclusion deletes, so the page offers to
            # keep it only while there is something to keep (rule MUTE-03).
            "history_kept": domain in self.excluded_integrations and any(
                device_id in (self.data.get(DATA_DEVICES) or {}) and not self.is_held(device_id)  # type: ignore[attr-defined]
                for device_id, (_name, owner, reason) in self._set_aside.items()
                if owner == domain and reason == SET_ASIDE_EXCLUDED
            ),
            "mutes": {
                kind: domain in set(self.entry.options.get(key, []) or [])
                for kind, key in (
                    ("everything", CONF_MUTED_INTEGRATIONS),
                    ("freeze", CONF_FREEZE_MUTED_INTEGRATIONS),
                    ("battery", CONF_BATTERY_MUTED_INTEGRATIONS),
                    ("signal", CONF_SIGNAL_MUTED_INTEGRATIONS),
                )
            },
            "behind_broker": behind_broker,
            # The Reporting Gaps charts, for one that reports on a
            # schedule (rule UP-20), and how its devices are judged,
            # where that is its own (rule STACK-20).
            "gaps": self.gap_section(domain, title),
            "devices_words": devices_words(domain),
            "outages": self.integration_outages().get(domain, []),
            "bursts": self._bursts(domain),
            "recommendations": [
                line for line in self._recommendation_items()
                if f"the {domain} integration" in line or title in line
            ],
        }


def _battery_percent(level: Any) -> float | None:
    """A battery reading as a percentage, or None for none or a raw value."""
    if isinstance(level, bool) or not isinstance(level, (int, float)):
        return None
    return float(level) if 0.0 <= float(level) <= BATTERY_READABLE_MAX else None


def _middle(values: list[float]) -> float:
    """The median, the true one: an even count averages the two middles."""
    ordered = sorted(values)
    count = len(ordered)
    if not count:
        return 0.0
    if count % 2:
        return ordered[count // 2]
    return (ordered[count // 2 - 1] + ordered[count // 2]) / 2.0


def _count_types(kinds: Any) -> dict[str, int]:
    """How many of each type, "" for no type."""
    counts: dict[str, int] = {}
    for kind in kinds:
        counts[kind or ""] = counts.get(kind or "", 0) + 1
    return counts


def _iso(stamp: Any) -> str | None:
    """A stored timestamp as ISO text, or None."""
    return dt_util.utc_from_timestamp(stamp).isoformat() if isinstance(stamp, (int, float)) else None


def _firmware(device: Any, record: dict[str, Any]) -> dict[str, Any] | None:
    """The device's firmware for its page: the version now, and its history.

    The version now is the registry's; a version not yet held ten
    minutes is not in the history, and the page should still show what
    the device runs. A device that stops giving one keeps its last
    recorded, as the record does. The history is oldest first, each
    version with the moment it was first seen. None when there is
    neither, so the page leaves the row out. The panel draws it in
    Advanced only (rule DEV-15).
    """
    history = [
        {"version": str(pair[0]), "since": _iso(pair[1])}
        for pair in (record.get(DEV_FIRMWARE_HISTORY) or [])
        if isinstance(pair, (list, tuple)) and len(pair) == 2 and pair[0] is not None
    ]
    current = shown(firmware_field(device)) or (history[-1]["version"] if history else None)
    if current is None:
        return None
    return {"current": current, "history": history}


class DeviceViewMixin:

    def _went_at(
        self, record: dict[str, Any], device_id: str | None = None
    ) -> str | None:
        """When an unavailable or unknown device went, else None (rule DASH-08).

        The device's saved outage start first, which is set when it went
        as a whole; then the verdict's own start, but only for trouble
        that began this way. A device frozen before it went keeps its
        freeze as the verdict's start, hours earlier, so without a saved
        outage start it gives no time and the page keeps its freeze line.
        A hub is the exception: its unavailable verdict is dated from its
        connection loss, even when its trouble began as frozen and its
        entities do not all read unavailable, so its page reads that
        moment (rules DASH-08, STACK-10).
        """
        category = record.get(DEV_FROZEN_CATEGORY)
        if category not in (FREEZE_CATEGORY_UNAVAILABLE, FREEZE_CATEGORY_UNKNOWN):
            return None
        saved = self._saved_down_since(record)  # type: ignore[attr-defined]
        if saved is not None:
            return _iso(saved[0])
        hub = device_id is not None and self.is_hub(device_id)  # type: ignore[attr-defined]
        if record.get(DEV_DOWN_BEGAN_AS) != category and not hub:
            return None
        verdict = self._verdict_start(record)  # type: ignore[attr-defined]
        return _iso(verdict[0]) if verdict is not None else None
    """The Devices tab and each device's page."""

    def _device_rhythm(self, record: dict[str, Any]) -> tuple[float | None, list[int]]:
        # Days removed by hand read REMOVED in place, so the hatched day is
        # the one the rule really sets aside (rule FRZ-25).
        gaps = counted_gaps(record)[-DAILY_MAX_KEEP:]
        rhythm, set_aside = self._trimmed_maximum(gaps)
        return rhythm, sorted(set_aside)

    @staticmethod
    def _gap_days(record: dict[str, Any]) -> dict[str, list[Any]]:
        """The 14-day chart's days, and which of them were removed by
        hand, as positions in its bars (rule FRZ-25)."""
        daily = record.get(DEV_DAILY_MAX) or []
        dates = gap_dates(record, len(daily))[-DAILY_MAX_KEEP:]
        removed = removed_dates(record)
        return {
            "gap_days": [d.isoformat() for d in dates],
            "gaps_removed": [i for i, d in enumerate(dates) if d in removed],
        }

    def _rhythm_in_use(self, record: dict[str, Any]) -> float | None:
        """The rhythm of the rule the wait is built from.

        Showing the Trimmed Maximum's rhythm beside a window built from
        the Log-Normal Percentile would make a plug read "rhythm 3.2h"
        beside "window 34m". A young device, with only the Trimmed
        Maximum, reads that rule's rhythm (rule FRZ-22).
        """
        found = self._freeze_rhythm(record)  # type: ignore[attr-defined]
        if found:
            return found.get("rhythm")
        rhythm, _ = self._device_rhythm(record)
        return rhythm

    def _integration_name_of(self, device_id: str, domain: str | None = None) -> str:
        """The name shown for a device's integration.

        A Zigbee2MQTT device reaches Home Assistant through the MQTT
        integration, but its faults are Zigbee's. So it is named for the
        stack that owns it, the same on the Problem List, the Devices
        tab and its page; every other device for its integration. The
        domain still opens the integration's page (rule GEN-07).
        """
        domain = domain or self._watched.get(device_id)  # type: ignore[attr-defined]
        if not domain:
            return ""
        device = dr.async_get(self.hass).async_get(device_id)  # type: ignore[attr-defined]
        # A child device entry (2026.9) carries no identifiers of its
        # own, so it keeps its integration's name.
        if isinstance(device, dr.DeviceEntry) and stacks.radio_owner(domain, device) == STACK_Z2M:
            return STACK_DISPLAY_NAMES[STACK_Z2M]
        return str(self._integration_title(domain))  # type: ignore[attr-defined]

    def _both_rules(self, record: dict[str, Any]) -> dict[str, Any]:
        """Both freeze rules as the device page draws them."""
        daily = record.get(DEV_DAILY_MAX) or []
        found = self._freeze_rhythm(record)  # type: ignore[attr-defined]
        out: dict[str, Any] = {
            "trimmed": None, "trimmed_days": None, "lognormal": None,
            "lognormal_days": None, "lognormal_gaps": [], "lognormal_set_aside": [],
            "lognormal_dates": [], "lognormal_removed": [],
            "in_use": None, "counting_again": None,
        }
        # The Log-Normal Percentile counting again after a reset:
        # where its chart stood, the page says since when and how many
        # days are left, rather than leaving the space empty.
        since_reset = record.get(DEV_LOGNORMAL_DAYS)
        # The days counted since, less any removed by hand, since the
        # rule needs its days counted (rule FRZ-25).
        counted_since = None
        if isinstance(since_reset, (int, float)) and not isinstance(since_reset, bool) and since_reset >= 0:
            tail = counted_gaps(record)[-int(since_reset):] if since_reset else []
            counted_since = int(since_reset) - sum(1 for value in tail if not is_counted(value))
        if (
            counted_since is not None
            and isinstance(since_reset, (int, float))
            and counted_since < CLIP_START_DAYS
            and len(daily) > since_reset
        ):
            since_reset = int(since_reset)
            # The first day counted since, by the history's own dates, so
            # a day with no learned gap does not move it; today when
            # none is counted yet.
            yesterday = dt_util.as_local(dt_util.utcnow() - timedelta(days=1)).date()
            dates = dates_for(record, FAMILY_GAP, len(daily), yesterday)
            restarted = dates[-since_reset] if since_reset and len(dates) >= since_reset else dt_util.now().date()
            # Why, when the reset recorded it (rule FRZ-05); None for a
            # reset saved before the reason was kept, and the page lists the causes.
            reason = record.get(DEV_LOGNORMAL_REASON)
            out["counting_again"] = {
                "since": restarted.isoformat(),
                "to_go": CLIP_START_DAYS - counted_since,
                "reason": reason if reason in LOGNORMAL_RESTART_REASONS else None,
            }
        if not found:
            return out
        out["trimmed"] = found.get("trimmed")
        out["trimmed_days"] = found.get("trimmed_days")
        out["in_use"] = "lognormal" if found.get("rule") == RULE_LOGNORMAL else "trimmed"
        fit = found.get("fit")
        days = found.get("lognormal_days")
        if fit and isinstance(days, int) and days > 0:
            start = max(0, len(daily) - days)
            out["lognormal"] = found.get("lognormal")
            out["lognormal_days"] = days
            out["lognormal_gaps"] = list(daily[start:])
            out["lognormal_set_aside"] = sorted(
                i - start for i in fit.get("set_aside", []) if isinstance(i, int) and i >= start
            )
            # Each bar's day, and the days removed by hand, so the page
            # can mark them and send the day back when one is pressed
            # (rule FRZ-25).
            dates = gap_dates(record, len(daily))[start:]
            removed = removed_dates(record)
            out["lognormal_dates"] = [d.isoformat() for d in dates]
            out["lognormal_removed"] = [i for i, d in enumerate(dates) if d in removed]
        return out

    def _rhythm_on_days(self, record: dict[str, Any]) -> dict[str, list[Any]]:
        """The rhythm chart's history laid out one slot a day.

        The gap history writes nothing on a day with no learned gap, so
        the chart, which reads by position, would draw those days away. Each
        entry moves to its day's slot, with an empty slot for a skipped
        day, and the deciding and set-aside marks, which are positions
        in the history, move with their entries.
        """
        out = dict(self._rhythm_history(record))
        out["daily"] = list(record.get(DEV_DAILY_MAX) or [])
        daily = out["daily"]
        end = dt_util.as_local(dt_util.utcnow() - timedelta(days=1)).date()
        dates = dates_for(record, FAMILY_GAP, len(daily), end)
        if not dates:
            return out
        start = min(dates[0], end)
        span = (end - start).days + 1
        slot = [(when - start).days for when in dates]

        def moved(values: list[Any]) -> list[Any]:
            laid: list[Any] = [None] * span
            for index, value in enumerate(values[: len(slot)]):
                if 0 <= slot[index] < span:
                    laid[slot[index]] = value
            return laid

        laid = {key: moved(values) for key, values in out.items() if key not in ("deciding", "aside")}
        laid["deciding"] = moved(
            [None if d is None or not 0 <= d < len(slot) else slot[d] for d in out.get("deciding") or []]
        )
        laid["aside"] = moved(
            [[slot[j] for j in (a or []) if 0 <= j < len(slot)] for a in out.get("aside") or []]
        )
        laid["aside"] = [a if a is not None else [] for a in laid["aside"]]
        return laid

    def _rhythm_history(self, record: dict[str, Any]) -> dict[str, list[Any]]:
        """Each day's two waits, the rule in use, and the Trimmed
        Maximum's deciding and set-aside days.

        Worked out from the days before each day, as the detector
        worked them out then. The count since a reset is worked back
        from today's: a reset more than 42 days old has let go of its
        count, so days before it are drawn as if none happened, which
        changes only how old days are drawn, never today's wait.
        """
        # Worked out on each request and kept nowhere, because a device
        # page asks only while it is open, once a minute, and everyday
        # running matters more than browsing. A year of history costs
        # about 71 ms per request; with no page open it costs nothing,
        # and no history sits in memory.
        # Days removed by hand read REMOVED in place, so every day's waits
        # are drawn as the rules read them now (rule FRZ-25).
        since = record.get(DEV_LOGNORMAL_DAYS)
        daily = list(counted_gaps(record))
        out: dict[str, list[Any]] = {
            "windows": [], "trimmed": [], "lognormal": [], "rule": [],
            "deciding": [], "aside": [],
        }
        for index in range(len(daily)):
            prefix = daily[:index]
            back = len(daily) - index
            then = (
                None
                if not isinstance(since, (int, float)) or isinstance(since, bool)
                else max(0, int(since) - back)
            )
            found = (
                self._compute_freeze_rhythm({DEV_DAILY_MAX: prefix, DEV_LOGNORMAL_DAYS: then})
                if index
                else None
            )
            if found is None:
                for key in out:
                    out[key].append(None)
                continue
            out["windows"].append(found["rhythm"] + self._freeze_grace(found["rhythm"]))
            out["trimmed"].append(found["trimmed"] + self._freeze_grace(found["trimmed"]))
            out["lognormal"].append(
                found["lognormal"] + self._freeze_grace(found["lognormal"])
                if found["lognormal"] is not None
                else None
            )
            out["rule"].append(self.rule_label(found))
            window = prefix[-DAILY_MAX_KEEP:]
            offset = len(prefix) - len(window)
            _rhythm, aside = self._trimmed_maximum(window)
            survivors = [i for i in range(len(window)) if i not in aside and is_counted(window[i])]
            deciding = max(survivors, key=lambda i: window[i]) if survivors else None
            out["deciding"].append(None if deciding is None else deciding + offset)
            out["aside"].append(sorted(i + offset for i in aside))
        return out

    def _rhythm_scale(self, record: dict[str, Any]) -> float | None:
        """The tallest figure worth drawing a rhythm chart against."""
        # Days removed by hand read REMOVED and, like the days each rule
        # sets aside, do not set the scale (rule FRZ-25).
        counted = counted_gaps(record)
        daily = [
            value
            for value in counted
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        ]
        if not daily:
            return None
        # The days the two rules read, less the days each sets aside,
        # so one very long old day does not set the scale of every
        # chart after it.
        recent = counted[-DAILY_MAX_KEEP:]
        _rhythm, aside = self._trimmed_maximum(recent)
        kept = [
            value for index, value in enumerate(recent)
            if index not in aside and isinstance(value, (int, float)) and not isinstance(value, bool)
        ]
        rules = self._both_rules(record)
        gaps = rules.get("lognormal_gaps") or []
        set_aside = set(rules.get("lognormal_set_aside") or [])
        # The Log-Normal days as the rules read them, so a day removed
        # by hand, stored as it was, does not set the scale either.
        read = counted[len(counted) - len(gaps):] if len(gaps) <= len(counted) else gaps
        kept += [
            value for index, value in enumerate(gaps)
            if index not in set_aside
            and isinstance(value, (int, float)) and not isinstance(value, bool)
            and isinstance(read[index], (int, float)) and not isinstance(read[index], bool)
        ]
        window = self._freeze_window(record)
        return max([*kept, window] if window is not None else kept or [0.0])

    def _hub_down_for(self, device_id: str) -> bool:
        """Whether the hub that judges this device is down (rule STACK-10)."""
        # Only a hub Device Sentinel watches puts "Its hub is down" on the
        # page; any other leaves the page an ordinary one.
        hub = self.hub_of(device_id)  # type: ignore[attr-defined]
        return (
            hub is not None
            and hub in self._watched
            and self.hub_down_since(hub) is not None  # type: ignore[attr-defined]
        )

    def _mute_covers(self, device_id: str, category: str, problem: bool = True) -> bool:
        """Whether a mute covers the status the device page shows: Mute
        everything any of them; the freeze mute frozen and never
        reported; the unavailable mute unavailable and unknown; the
        signal mute short drop-outs. A word that is no problem, such as
        reporting or a never reported with no verdict yet, is greyed by
        any mute, as before."""
        if device_id in self._muted_devices:
            return True
        if not problem:
            return bool(self.mute_text(device_id))
        if category in (TODO_KIND_FROZEN, TODO_KIND_NEVER_REPORTED):
            return bool(self._freeze_muted(device_id))  # type: ignore[attr-defined]
        if category in (TODO_KIND_UNAVAILABLE, TODO_KIND_UNKNOWN):
            return bool(self._unavailable_muted(device_id))  # type: ignore[attr-defined]
        if category == TODO_KIND_FLAPPING:
            return bool(self._signal_muted(device_id))  # type: ignore[attr-defined]
        return bool(self.mute_text(device_id))

    def _page_status(self, device_id: str, record: dict[str, Any]) -> str:
        """The stored verdict the Problem List reads, or what else is
        true of the device.

        Not everything without a freeze verdict is reporting: a device
        nobody watches has no verdict to give, and one that has never
        reported has not reported.
        """
        verdict = record.get(DEV_FROZEN_CATEGORY)
        # A verdict held behind a down upstream is kept while the device
        # is not judged, but one its mutes cover is not shown.
        shown = (
            verdict
            if verdict and device_id not in self._muted_devices and self._muted_away(  # type: ignore[attr-defined]
                verdict,
                self._freeze_muted(device_id),  # type: ignore[attr-defined]
                self._unavailable_muted(device_id),  # type: ignore[attr-defined]
            )
            else None
        )
        # A device with short drop-outs reads so, the same word the list
        # gives it, unless the verdict shown is the worse news: frozen,
        # never reported, or unavailable past its wait, as the list says
        # too (rule SIG-17). A verdict its mutes hide is not shown, so the
        # device reads short drop-outs, as it is listed (rule MUTE-06). A
        # device muted for signal, or for everything, is off the list and
        # reads no short drop-outs either (rule MUTE-10).
        if (
            device_id in self._watched
            and device_id not in self._muted_devices
            and not self._signal_muted(device_id)  # type: ignore[attr-defined]
            and self.is_flapping(device_id)
            and shown not in (TODO_KIND_FROZEN, TODO_KIND_NEVER_REPORTED)
            and not (
                shown == TODO_KIND_UNAVAILABLE
                and not self.short_drop_waiting(  # type: ignore[attr-defined]
                    device_id, record.get(DEV_DOWN_FROM), dt_util.utcnow().timestamp()
                )
            )
        ):
            return TODO_KIND_FLAPPING
        if shown:
            return shown
        if device_id not in self._watched:
            return STATUS_SET_ASIDE
        if self._connection_only(device_id) or self.judged_by_hub(device_id):  # type: ignore[attr-defined]
            # Its connection is its report, and it is not down.
            # A device its hub judges is never called never reported,
            # because a Pico nobody has pressed is fine (rule STACK-09).
            return STATUS_REPORTING
        if record.get(DEV_LAST_ACTIVITY) is None:
            return STATUS_NEVER_REPORTED
        return STATUS_REPORTING

    def _judged_available(self, device_id: str, record: dict[str, Any]) -> bool:
        """Whether the device is judged by being available rather than by
        a window: a Matter device of a type that reports only on use,
        with no frozen verdict standing (rule STACK-06)."""
        return bool(
            self._matter_available_now(device_id)  # type: ignore[attr-defined]
            and record.get(DEV_FROZEN_CATEGORY) != FREEZE_CATEGORY_FROZEN
        )

    def _judged_by(self, device_id: str) -> dict[str, Any] | None:
        """How a device never judged for freezing is judged, for its page
        and its Devices row: by its hub, named, or by its connection.
        None for a device judged by a window, or by being available
        (rule STACK-06), which keeps its own words.

        A device a hub controls is never frozen whether or not the hub
        is watched (judged_by_hub); "hub_page" says whether the hub has
        a Device Sentinel page, else the link opens Home Assistant's.
        A hub itself is judged by its connection (rule STACK-10).
        """
        hub = self.hub_of(device_id)  # type: ignore[attr-defined]
        # A Lightwave hub's devices keep their own judgment, so their
        # pages keep their own words; "Its hub is down" still shows while
        # they wait for it (rule STACK-17).
        if hub is not None and hub in getattr(self, "_hub_link_entity", {}):
            hub = None
        if hub is not None:
            return {
                "how": "hub",
                "hub_id": hub,
                "hub_name": self._device_name(hub),
                "hub_page": hub in self._watched,
            }
        if self.judged_by_hub(device_id) or self._connection_only(device_id):  # type: ignore[attr-defined]
            return {"how": "connection"}
        # A Tado device is judged by its Connection State sensor alone
        # (rule STACK-20).
        if not judged_by_clock(self._watched.get(device_id)):
            return {"how": "connection"}
        if self._by_connection(device_id):
            return {"how": "connection"}
        return None

    def _by_connection(self, device_id: str) -> bool:
        """Whether an ESPHome device is judged by its connection: one with
        nothing to report but its connection, or one that does not
        deep-sleep, which is never newly called frozen while connected, so
        its page and row say so rather than show a window it is not judged
        by. One whose flags cannot be read keeps its window (rule STACK-07)."""
        if self._connection_only(device_id):  # type: ignore[attr-defined]
            return True
        return self._watched.get(device_id) == "esphome" and self._esphome_flags(device_id)[0] is False  # type: ignore[attr-defined]

    def dashboard_devices(self) -> list[dict[str, Any]]:
        """One row per watched device, by name."""
        records = self.data.get(DATA_DEVICES) or {}
        problems = self._problems_by_device()
        rows = []
        for device_id, domain in self._watched.items():
            record = records.get(device_id) or {}
            rhythm = self._rhythm_in_use(record) if record.get(DEV_DAILY_MAX) else None
            problem = problems.get(device_id)
            # No window for a device judged by being available, or by
            # its connection alone, as its page has it. Nor a hub, or a
            # device a hub controls, watched or not: neither is judged
            # by a window, and the row says how it is judged (rules
            # STACK-06, STACK-10).
            judged_by = self._judged_by(device_id)
            judged_by_window = not self._judged_available(device_id, record) and judged_by is None
            # A device with no learned day yet is learning too, as its
            # page says.
            window = (
                self._freeze_window(record)
                if judged_by_window and record.get(DEV_DAILY_MAX) else None
            )
            rows.append({
                "device_id": device_id,
                "name": self._device_name(device_id),
                "integration": domain,
                "integration_name": self._integration_name_of(device_id, domain),
                "muted": self.mute_text(device_id),
                "status": self._page_status(device_id, record),
                "problem": problem["problem"] if problem else "",
                "acknowledged": bool(problem and problem["acknowledged"]),
                "last_activity": _iso(record.get(DEV_LAST_ACTIVITY)),
                "rhythm": rhythm,
                "window": window,
                # Still learning its window: days held, not yet enough.
                # The cell reads "learning", not blank (rule DASH-16).
                "window_learning": judged_by_window and window is None,
                # By its hub or by its connection, in place of a window.
                "judged_by": judged_by,
                "type": self.type_words(device_id),
                # The battery's level now, a percentage only: a raw
                # sensor value is no level (rule BAT-02).
                "battery": _battery_percent(record.get(DEV_BATTERY_VALUE)),
                # For the tab's Area and Label filters (rule DASH-12).
                **self._area_and_labels(device_id),
                # For the tab's Network and Problem filters, which a
                # network page's counts open (rule DASH-17).
                "networks": self.device_networks(device_id),  # type: ignore[attr-defined]
                "groups": problem["groups"] if problem else [],
            })
        rows.sort(key=lambda row: row["name"].lower())
        return rows

    def _area_and_labels(self, device_id: str) -> dict[str, Any]:
        """The device's area name and label names, read live from Home
        Assistant's registries; nothing of it is stored (rule DASH-12)."""
        device = dr.async_get(self.hass).async_get(device_id)
        if device is None:
            return {"area": None, "labels": []}
        area = area_name_of(self.hass, device)
        labels_reg = lr.async_get(self.hass)
        labels = sorted(
            (
                entry.name
                for entry in (labels_reg.async_get_label(label_id) for label_id in (device.labels or ()))
                if entry is not None
            ),
            key=str.casefold,
        )
        return {"area": area, "labels": labels}

    def dashboard_excluded_devices(self) -> list[dict[str, Any]]:
        """The devices on the exclusion lists, for the Devices tab's
        Excluded list (rule DASH-12).

        Read live from the registry and the options: an excluded device
        is never recorded, so what is shown is what Home Assistant has
        now. A device excluded on its own can be taken back from the
        list; one excluded with its integration is taken back with the
        integration, because the broader exclusion covers it (rule
        MUTE-04). Its Device Sentinel page exists until the midnight
        that deletes its history; after that its name opens Home
        Assistant's own.
        """
        own = self.excluded_devices
        integrations = self.excluded_integrations
        records = self.data.get(DATA_DEVICES) or {}
        rows = []
        for device_id, (_name, domain, reason) in list(self._set_aside.items()):
            if reason != SET_ASIDE_EXCLUDED:
                continue
            by_integration = domain in integrations
            if not by_integration and device_id not in own:
                continue
            kept = device_id in records and not self.is_held(device_id)
            rows.append({
                "device_id": device_id,
                "name": self._device_name(device_id),
                "integration": domain,
                "integration_name": self._integration_name_of(device_id, domain),
                "how": "integration" if by_integration else "device",
                "page": kept,
                **self._area_and_labels(device_id),
            })
        rows.sort(key=lambda row: row["name"].lower())
        return rows

    def dashboard_device(self, device_id: str) -> dict[str, Any] | None:
        """Everything known about one device, or None if it has no record.

        Read live from the registry where the registry is the truth
        (name, manufacturer, model, model id, hardware version, area,
        connections), because nothing of it is stored. The model id and
        hardware version are the fields the battery library matches on
        beside manufacturer and model (power_source.py).
        """
        records = self.data.get(DATA_DEVICES) or {}
        record = records.get(device_id)
        if record is None:
            return None
        device = dr.async_get(self.hass).async_get(device_id)
        if self.is_held(device_id):  # type: ignore[attr-defined]
            # Removed from Home Assistant, its record held in case it
            # comes back: there is no device to show (rule WATCH-07).
            return None
        area_name = area_name_of(self.hass, device) if device is not None else None
        domain = self._watched.get(device_id) or (
            self._set_aside.get(device_id) or (None, None, None)
        )[1]
        readings = []
        for entity in er.async_get(self.hass).entities.values():
            if entity.device_id != device_id or entity.disabled_by is not None:
                continue
            for kind, test in (
                ("battery", self._is_battery_percentage),
                ("signal", self._is_signal),
                ("last_seen", self._is_last_seen),
            ):
                if test(entity):
                    reading: dict[str, Any] = {"kind": kind, "entity_id": entity.entity_id}
                    if kind == "battery" and record.get(DEV_BATTERY_RAW_SCALE):
                        # The sensor's own state is on Zigbee's raw 0 to
                        # 200 scale, so the page shows it as raw beside
                        # the halved percentage Device Sentinel uses
                        # everywhere else; a bare 182% would read as a
                        # broken cell (rule BAT-02).
                        reading["raw_scale"] = True
                    readings.append(reading)
        rhythm, set_aside = self._device_rhythm(record)
        now = dt_util.utcnow().timestamp()
        since = now - EPISODE_KEEP_DAYS * 86400.0
        silences = [
            {
                "since": _iso(row.get(EP_SINCE)),
                "silence": (
                    row[EP_AT] - row[EP_SINCE]
                    if isinstance(row.get(EP_AT), (int, float))
                    and isinstance(row.get(EP_SINCE), (int, float))
                    else None
                ),
                "basis": row.get(EP_BASIS),
                "window": row.get(EP_WINDOW),
                "ended": row.get(EP_ENDED),
                "at": _iso(row.get(EP_AT)),
                "learned": row.get(EP_LEARNED),
                # Truncated by an intervention and waiting on the
                # device's first word since.
                # The whole silence while it is still running, as the
                # file shows it.
                "silence_total": (
                    dt_util.utcnow().timestamp() - row[EP_SINCE]
                    if isinstance(row.get(EP_SINCE), (int, float))
                    else None
                ),
                "still_silent": bool(
                    row.get(EP_ENDED)
                    and row.get(EP_ENDED) != EPISODE_ENDED_RESUMED
                    and row.get(EP_LAG) is None
                ),
            }
            for row in self.data.get(DATA_EPISODES) or []
            if isinstance(row, dict)
            and row.get(EP_DEVICE_ID) == device_id
            and isinstance(row.get(EP_SINCE), (int, float))
            and row[EP_SINCE] >= since
        ]
        silences.sort(key=lambda row: row["since"] or "", reverse=True)
        return {
            "identity": {
                "name": self._device_name(device_id),
                "device_id": device_id,
                # A child device entry carries none of these.
                # getattr alone does not spare it: the child answers the
                # attribute with a deprecation line, so device_field
                # asks what the entry is first.
                # Each as the page shows it: nothing, or only zeros,
                # is None, and the page leaves the row out.
                "manufacturer": shown(device_field(device, "manufacturer")),
                "model": shown(device_field(device, "model")),
                "model_id": shown(device_field(device, "model_id")),
                "hw_version": shown(device_field(device, "hw_version")),
                # What it runs, and what it ran before (rule DEV-15).
                "firmware": _firmware(device, record),
                "area": area_name,
                "integration": domain,
                "integration_name": self._integration_name_of(device_id, domain) if domain else None,
                # The integration itself, for what is set on it: an
                # integration mute on MQTT names MQTT, though the device
                # is shown as Zigbee2MQTT's.
                "integration_title": self._integration_title(domain) if domain else None,
                # How it connects, from its integration's declaration.
                # Not for a device that reports changes on the local
                # network as they happen, the way nearly all do, because
                # a row the same on every page says nothing.
                "connects": (
                    None
                    if (iot_class := self.iot_class_of(domain)) == "local_push"
                    else CONNECTS_WORDS.get(iot_class or "")
                ),
                # Its addresses, each row named by its kind (rule DEV-13).
                "addresses": addresses(device),
                "connections": sorted(
                    [kind, value]
                    for kind, value in device_field(device, "connections", set())
                ),
                "first_observed": record.get(DEV_FIRST_OBSERVED),
                "event_count": record.get(DEV_EVENT_COUNT),
                # The Last Seen clock it is judged by: a Last Seen
                # entity, its stack's own, named by the stack, as ZHA
                # keeps, or none (rule STACK-04).
                "clock": (
                    "last_seen" if device_id in self._last_seen_entity
                    else heard[0] if (heard := stacks.last_heard(
                        self.hass, self._watched.get(device_id), device_id))
                    else "recorded"
                ),
                # Z-Wave's own status for the node: what the sensor
                # reads, "off" when it is switched off, or None for a
                # device without one (rule STACK-05).
                "node_status": self._node_status_view(device_id),
                # Connectivity sensors not used to judge it, shown for
                # information in Advanced (rule STACK-21).
                "other_connectivity": self.other_connectivity(device_id),  # type: ignore[attr-defined]
                # A Z-Wave controller's own Status, newest change, and a
                # Tasmota device's restarts, newest first: recorded and
                # shown, never judged (rules STACK-15, DEV-17).
                "controller_status": _latest_pair(record.get(DEV_CONTROLLER_STATUS)),
                "restarts": _newest_pairs(record.get(DEV_RESTARTS)),
                # Battery Last Replaced: None on mains (rule BAT-07).
                "battery_replaced": self.battery_replacement_view(device_id),  # type: ignore[attr-defined]
                # Device Sentinel's question about a rise, asked here too
                # (rule BAT-06).
                "battery_question": self.battery_question(device_id),  # type: ignore[attr-defined]
                # The person's own note, or None (rule DEV-19).
                "note": self.device_note(device_id),  # type: ignore[attr-defined]
                # The low battery line it is judged by, its own or its
                # type's, or None without a battery percentage (rule BAT-03).
                "low_at": self.low_at_view(device_id),  # type: ignore[attr-defined]
                "watched": device_id in self._watched,
                "set_aside": (self._set_aside.get(device_id) or (None, None, ""))[2],
                "muted": self.mute_text(device_id),
                # What the page's actions need: the area's id, the
                # person's name and the integration's, the labels with
                # their meanings, a switched-off Last Seen, and each kind
                # of mute with its source (rule DASH-09).
                "actions": self.page_actions(device_id),
                # What powers it: the owner's entry, else the shipped
                # Battery Notes library, else "Not known".
                "power": self.power_view(device_id),
                # What it is: the owner's answer, else what its entities
                # say, else nothing and the pencil.
                "type": self.type_view(device_id),
                # The other devices Home Assistant shows for the same
                # hardware, and which one Device Sentinel watches it
                # through (rule WATCH-06).
                "same_hardware": self.same_hardware(device_id),
                # How the cell reports, in the words Battery Trends
                # uses; empty for a device with no battery.
                "battery_steps": (
                    BATTERY_STEPS_WORDS[self.battery_steps(record)]
                    if record.get(DEV_BATTERY_VALUE) is not None
                    else ""
                ),
                # The Short drop-outs row: how many short drops in the
                # last 12 hours, the longest and the last, or None; and
                # whether the device is dropping out, which Simple shows
                # it for (rules SIG-16, DASH-04, DASH-08).
                "short_drops": self.short_drops_of(device_id),
                "address": self.address_of(device_id),
                "dropping_out": self.is_flapping(device_id),
                # The Radio channel row: the channel and where it was
                # learned, with a warning where a strong network
                # overlaps it (rule SIG-19).
                "radio": self.device_radio_safe(device_id),
                # Its Thread role and best link, from the Matter server's
                # own map; a hint, never proof it is alive (rule STACK-18).
                "thread": self.device_thread(device_id),  # type: ignore[attr-defined]
            },
            "readings": readings,
            "status": {
                "category": (category := self._page_status(device_id, record)),
                # Whether a mute covers the word shown, so the page greys
                # it and says "muted" only then: a device muted for freeze
                # alone is still listed with short drop-outs, and reads
                # them in the warning colour (rules MUTE-07, SIG-17).
                # A device whose hub is down, with no verdict of its own,
                # reads "Its hub is down", the hub's row on the list: the
                # unavailable mute covers it, as it covers the hub.
                "muted_shown": (
                    self._mute_covers(device_id, TODO_KIND_UNAVAILABLE)
                    if self._hub_down_for(device_id)
                    and category != TODO_KIND_FLAPPING
                    and record.get(DEV_FROZEN_CATEGORY) != category
                    else self._mute_covers(
                        device_id, category,
                        problem=category == TODO_KIND_FLAPPING or record.get(DEV_FROZEN_CATEGORY) == category,
                    )
                ),
                # How many, beside the word: "3 in the last 12 hours".
                # Not for a device muted for signal or for everything
                # (rules MUTE-10, SIG-17).
                "flap": (
                    self.short_drop_count_words(device_id)  # type: ignore[attr-defined]
                    if category == TODO_KIND_FLAPPING
                    and self.is_flapping(device_id)
                    and device_id not in self._muted_devices
                    and not self._signal_muted(device_id)  # type: ignore[attr-defined]
                    else ""
                ),
                "last_activity": _iso(record.get(DEV_LAST_ACTIVITY)),
                # When an unavailable or unknown device went, for the
                # page's "Unavailable since" and where its bar stops
                # (rule DASH-08); None otherwise. The device's own outage
                # start comes first: a device frozen before it went keeps
                # its freeze as the verdict's start, which is not when it
                # went.
                "since": self._went_at(record, device_id),
                # A device judged by its connection alone: "connected" or
                # "dropped", else None.
                # "not known" when it cannot be read, or the device
                # sleeps.
                "connection": (
                    (
                        "dropped" if self._dropped_esphome(device_id)  # type: ignore[attr-defined]
                        else "connected" if self._awake_esphome(device_id)  # type: ignore[attr-defined]
                        else "not known"
                    )
                    if self._by_connection(device_id)
                    else None
                ),
                # The rule in use, as the window is.
                "rhythm": self._rhythm_in_use(record) if record.get(DEV_DAILY_MAX) else rhythm,
                # No freeze window for a device judged by its connection
                # (rule STACK-07).
                "window": None if self._by_connection(device_id) or not judged_by_clock(self._watched.get(device_id))
                else self._freeze_window(record),
                # A Matter device of a type that reports only on use, never
                # newly called frozen while available: the page says so in
                # place of its window (rule STACK-06).
                "available_rule": self._judged_available(device_id, record),
                # Never judged for freezing, by its hub or by its
                # connection. The page shows this in place of the window,
                # the wait rule and the learning line.
                "judged_by": self._judged_by(device_id),
                # The rule in use, as people read it: "37-Day
                # Log-Normal Percentile".
                "rule": self.rule_label(self._freeze_rhythm(record)),
            },
            "rhythm": {
                "gaps": list((record.get(DEV_DAILY_MAX) or [])[-DAILY_MAX_KEEP:]),
                "set_aside": set_aside,
                # Each bar's day and the bars removed by hand, so the
                # page can mark them and send the day back when one is
                # pressed (rule FRZ-25).
                **self._gap_days(record),
                # Both rules side by side: each one's figure and days,
                # which one is in use, and the Log-Normal Percentile's
                # own days with those it set aside, for its chart beneath
                # the Trimmed Maximum's. A block of their own, because
                # the History chart's day-by-day series already use the
                # names "trimmed" and "lognormal" in this one, and would
                # overwrite the figures.
                "rules": self._both_rules(record),
                # What the chart can be read against: the larger of the
                # device's window and its largest day the trim did not
                # set aside. A sensor away from the house for six weeks
                # would otherwise flatten every ordinary day.
                "scale": self._rhythm_scale(record),
                # The whole history, and the window each day had,
                # worked out from the days before it as the detector
                # worked it out then.
                "daily": list(record.get(DEV_DAILY_MAX) or []),
                # Each day's window in use ("windows"), both rules'
                # waits each day, the rule in use, and the
                # days that set and were set aside by the Trimmed
                # Maximum, for the chart's marks, laid out one slot a
                # day.
                **self._rhythm_on_days(record),
            },
            "silences": silences,
            # Judged by its hub: for a device a hub controls, its hub;
            # for a hub, its state, the devices it controls and its
            # outages. None for every other device (rule STACK-10).
            "hub": self.hub_view(device_id, dt_util.utcnow().timestamp()),  # type: ignore[attr-defined]
            "hub_self": self.hub_self_view(device_id, dt_util.utcnow().timestamp()),  # type: ignore[attr-defined]
            "battery": self._page_battery(record, device_id),
            "signal": self._page_signal(record),
            # How fast it carries out commands, None for a device whose
            # commands are not measured (rule SIG-30).
            "response": self.response_page(device_id),  # type: ignore[attr-defined]
            # Why its commands are not timed, for a device that takes
            # commands on a network not timed (rule SIG-28).
            "response_note": self.response_note(device_id),  # type: ignore[attr-defined]
            # Its way to the coordinator, with Measure Network Health on (rule DEV-21).
            "route": self._device_route_safe(device_id),
            # Its commands that Zigbee2MQTT could not deliver, and why,
            # with Measure Network Health on (rule DEV-22).
            "failures": self._device_failures_safe(device_id),
            # That Zigbee2MQTT could not set it up (rule DEV-23).
            "setup": self._device_setup_safe(device_id),
            # What Zigbee2MQTT counted of it (rule DEV-24).
            "on_network": self._device_on_network_safe(device_id),
            "outages": self.device_outages(domain),
            # Its own updates and those of its coordinator, hub or
            # Zigbee2MQTT, for the lines on its graphs (rule DEV-15).
            "updates": self.device_updates_seen(device_id, record),  # type: ignore[attr-defined]
            # Every daily series ends on the last day the midnight roll
            # folded, which is yesterday.
            "series_end": (dt_util.now().date() - timedelta(days=1)).isoformat(),
            "history_days": self.retention_days,
        }

    def _page_battery(self, record: dict[str, Any], device_id: str | None = None) -> dict[str, Any]:
        """The battery history and the report's own figures for it.

        The windows, the blocks, the reading and the time left come
        from the same battery rows Battery Trends is built from, so the
        two pages say the same thing about the same cell.
        """
        level = record.get(DEV_BATTERY_VALUE)
        # Laid out one slot a day, for the fit and the chart alike.
        series = battery_calendar(record)
        # A percentage runs from nothing to full: a reading outside
        # that is a raw sensor value, whichever end it is outside at,
        # and would otherwise be drawn against the threshold (rule
        # BAT-02).
        readable = (
            isinstance(level, (int, float))
            and 0.0 <= float(level) <= BATTERY_READABLE_MAX
        )
        history, changes = self.battery_chart_history(  # type: ignore[attr-defined]
            device_id, record, self.retention_days
        )
        page: dict[str, Any] = {
            "daily": battery_calendar(record),
            # What the charts draw: the battery before it too, and the day
            # it was changed or charged (rule BAT-17).
            "history": history,
            "changes": changes,
            "now": level,
            # Today's high and low so far, beside the reading now (rule BAT-17).
            "today": battery_today(record),
            # Its battery type's low line (rule BAT-03).
            "threshold": self.threshold_for(device_id),  # type: ignore[attr-defined]
            # The level a cell is judged falling at or under (rule BAT-10).
            "ceiling": self.battery_ceiling_for(device_id),  # type: ignore[attr-defined]
            # Under four weeks of readings in the last six: not judged,
            # and the page says nothing about it (rule BAT-10).
            "short": battery_heard_days(series) < BATTERY_FIT_MIN_DAYS,
            "readable": readable,
            # A coarse cell is judged by the low threshold alone and
            # never read as steady or falling (rule BAT-10).
            "coarse": self.battery_steps(record) == BATTERY_STEPS_COARSE,
            # Earlier Forecasts, newest first, each with what happened
            # (rule BAT-15).
            "forecasts": self.battery_forecast_view(record),  # type: ignore[attr-defined]
            # A lithium cell holds near full until its end, and the
            # others of its model fall at this pace (rule BAT-16).
            "lithium": self.battery_lithium(device_id) if device_id else None,  # type: ignore[attr-defined]
            "model_pace": self.battery_model_paces().get(device_id) if device_id else None,
            # The newest day's voltage, messages and temperature, kept
            # for a later forecast (rule BAT-16).
            "evidence": self.battery_evidence_view(record),  # type: ignore[attr-defined]
            # A coin cell's resting voltage as read and as judged, with the
            # temperature it was corrected for (rule BAT-03).
            "resting": self.resting_volts_view(device_id, record) if device_id else None,  # type: ignore[attr-defined]
            # Whether its voltage comes only in tenths, judged a step
            # lower (rule BAT-03).
            "volts_coarse": volts_coarse(record),
            # A coin cell whose voltage is falling, near its end (rule BAT-03).
            "volts_falling": record.get(DEV_BATTERY_VOLTS_FALLING_SINCE) is not None,
        }
        if not isinstance(level, (int, float)) or not readable or not series:
            return page
        current = float(level)
        # The same trend the rows and the rules read: weekly averages,
        # and the fitted line when the cell falls.
        trend = battery_trend(
            series, current, self.battery_steps(record) == BATTERY_STEPS_SMOOTH,
            self.battery_ceiling_for(device_id),  # type: ignore[attr-defined]
        )
        # A coarse cell is never read as falling (rule BAT-10).
        falling = bool(trend["reading"] and trend["pace"]) and not page["coarse"]
        target = self.battery_target(current, record, device_id)  # type: ignore[attr-defined]
        low = bool(record.get(DEV_BATTERY_LOW))
        days = (current - target) / (trend["pace"] / BATTERY_WEEK_DAYS) if falling else None
        # A device down two days or more: its battery is taken as empty,
        # and nothing is forecast for it (rule BAT-15).
        stopped = battery_stopped(record, dt_util.utcnow().timestamp())
        if stopped:
            trend = battery_quiet(trend)
            falling = False
            days = None
        # The range a falling cell reaches the low threshold in; the
        # near end decides Days Till Low, as on the Problem List (rules
        # BAT-13, BAT-14).
        projection = battery_projection(series, current, target) if falling else None
        far = days
        if projection is not None:
            days, far = projection["near"], projection["far"]
        page.update({
            "weeks": trend["weeks"],
            "reading": trend["reading"],
            # Every part of the reading said together (rule BAT-12).
            "words": battery_words(trend, low, current <= page["threshold"]),
            "sentence": "" if stopped else battery_sentence(trend, projection, page["threshold"], low),
            "falling": falling,
            "stopped": stopped,
            "left": "empty" if stopped else self.battery_time_left_range(days, far) if days is not None else None,
            "left_soon": days is not None and days <= self._battery_days(),
            # Where the time left ends: the low threshold, or 0 (rule BAT-13).
            "target": target if falling else None,
            # What the chart with its future draws (rule BAT-17).
            "projection": projection,
            "days_setting": self._battery_days(),
        })
        return page

    def _signal_on_days(self, record: dict[str, Any], values: list[Any]) -> list[Any]:
        """A signal list laid out one slot a day, ending yesterday."""
        end = dt_util.as_local(dt_util.utcnow() - timedelta(days=1)).date()
        return on_calendar(record, FAMILY_SIGNAL, values, end)

    def _node_status_view(self, device_id: str) -> str | None:
        """The device's node status as its page shows it (rule STACK-05).

        Z-Wave's alone: a link sensor read the same way, as Lightwave's
        is, has no Z-Wave status row (rule STACK-16).
        """
        entity_id = self._node_status_entity.get(device_id)
        if entity_id is None or not shows_status_row(self._watched.get(device_id)):
            return None
        entry = er.async_get(self.hass).async_get(entity_id)
        if entry is not None and entry.disabled_by is not None:
            return "off"
        state = self.hass.states.get(entity_id)
        return state.state if state is not None else "unknown"

    def _device_route_safe(self, device_id: str) -> dict[str, Any] | None:
        try:
            return self.device_route(device_id)  # type: ignore[attr-defined, no-any-return]
        except Exception as err:  # noqa: BLE001 - the page is shown without it
            LOGGER.debug("The route of %s was not read: %s", device_id, err)
            return None

    def _device_setup_safe(self, device_id: str) -> dict[str, Any] | None:
        try:
            return self.device_setup(device_id)  # type: ignore[attr-defined, no-any-return]
        except Exception as err:  # noqa: BLE001 - the page is shown without it
            LOGGER.debug("Whether %s was set up was not read: %s", device_id, err)
            return None

    def _device_on_network_safe(self, device_id: str) -> dict[str, Any] | None:
        try:
            return self.device_on_network(device_id)  # type: ignore[attr-defined, no-any-return]
        except Exception as err:  # noqa: BLE001 - the page is shown without it
            LOGGER.debug("What the network counted of %s was not read: %s", device_id, err)
            return None

    def _device_failures_safe(self, device_id: str) -> dict[str, Any] | None:
        try:
            return self.device_failures(device_id)  # type: ignore[attr-defined, no-any-return]
        except Exception as err:  # noqa: BLE001 - the page is shown without them
            LOGGER.debug("The failed commands of %s were not read: %s", device_id, err)
            return None

    def _page_signal(self, record: dict[str, Any]) -> dict[str, Any]:
        """The signal history and each day's judgment, as the report
        makes it."""
        p5 = list(record.get(DEV_SIGNAL_DAILY_P5) or [])
        p50 = list(record.get(DEV_SIGNAL_DAILY_P50) or [])
        rails = list(record.get(DEV_SIGNAL_DAILY_RAIL) or [])
        shown = p5
        if record.get(DEV_SIGNAL_SCALE) == SIGNAL_SCALE_LQI:
            # A day of nothing but 255, kept by an older release as a rail with
            # no statistics, was a day at full signal (rule SIG-07).
            full = [bool(rail) and level is None for rail, level in zip(rails, p5, strict=False)]
            shown, p50 = (
                [SIGNAL_LQI_FULL if index < len(full) and full[index] else value for index, value in enumerate(series)]
                for series in (p5, p50)
            )
            rails = [0] * len(rails)
        counts = [
            value for value in (record.get(DEV_SIGNAL_DAILY_COUNT) or [])[-DAILY_MAX_KEEP:]
            if isinstance(value, (int, float))
        ]
        middle = sorted(counts)[len(counts) // 2] if counts else None
        if counts and len(counts) % 2 == 0:
            ordered = sorted(counts)
            middle = (ordered[len(counts) // 2 - 1] + ordered[len(counts) // 2]) / 2
        return {
            "p5": self._signal_on_days(record, shown),
            "p50": self._signal_on_days(record, p50),
            "railed_days": self._signal_on_days(record, rails),
            "scale": record.get(DEV_SIGNAL_SCALE),
            # Its last reading is not one it has now while it is
            # unavailable, as the Identity table says.
            "now": (
                None if record.get(DEV_FROZEN_CATEGORY) in (FREEZE_CATEGORY_UNAVAILABLE, FREEZE_CATEGORY_UNKNOWN)
                else record.get(DEV_SIGNAL_VALUE)
            ),
            "judged": self._signal_on_days(
                record, [self.signal_day_judgment(record, index) for index in range(len(p5))]
            ),
            "readings_a_day": round(middle) if middle is not None else None,
            # The day its comparison started again and why, for the line
            # on the chart and the sentence under it (rule SIG-21).
            "restarted": self.signal_restart_view(record),
        }

    def restart_spans(self) -> list[tuple[float, float]]:
        """When Home Assistant was going down, was down or was starting:
        from its downtime, plus a margin for the shutdown itself, to the end
        of the grace after it. An outage that began in one was the restart's."""
        return [
            (row[SYS_WHEN] - float(row.get(SYS_DURATION) or 0.0) - 120.0, row[SYS_WHEN] + STARTUP_GRACE_SECONDS)
            for row in self.data.get(DATA_SYSTEM_EVENTS) or []
            if isinstance(row, dict) and row.get(SYS_KIND) in (SYS_RESTART, SYS_UNCLEAN_RESTART)
            and isinstance(row.get(SYS_WHEN), (int, float))
        ]

    def device_outages(self, domain: str | None) -> list[dict[str, Any]]:
        """Natural outages on this device's own path, oldest first.

        Its path is its integration, its stack's bridge and, for MQTT,
        the broker. An outage that began while Home Assistant was going
        down for a restart, was down, or was inside the startup grace
        after it was caused by the restart and is left out. One inside
        a maintenance window is kept and marked, so a deliberate test
        stays visible without reading as a surprise.
        """
        if not domain:
            return []
        stack = next((name for name, owner in _STACK_DOMAIN.items() if owner == domain), None)
        rows = sorted(
            (row for row in self.data.get(DATA_SYSTEM_EVENTS) or [] if isinstance(row, dict)),
            key=lambda row: row.get(SYS_WHEN) or 0,
        )
        restarted = self.restart_spans()
        windows: list[tuple[float, float]] = []
        opened: float | None = None
        for row in rows:
            if row.get(SYS_KIND) == SYS_MAINTENANCE_OPEN:
                opened = row.get(SYS_WHEN)
            elif row.get(SYS_KIND) == SYS_MAINTENANCE_CLOSED and opened is not None:
                windows.append((opened, row[SYS_WHEN]))
                opened = None
        if opened is not None:
            windows.append((opened, float("inf")))

        def on_path(kind: str, scope: Any) -> bool:
            if kind in (SYS_BRIDGE_DOWN, SYS_BRIDGE_UP):
                return stack is not None and scope == stack
            if kind in (SYS_BROKER_DOWN, SYS_BROKER_UP):
                return domain == BROKER_SCOPE
            if kind in (SYS_INTEGRATION_DOWN, SYS_INTEGRATION_UP):
                return scope == domain
            return False

        found: list[dict[str, Any]] = []
        open_rows: dict[tuple[str, Any], float] = {}
        for row in rows:
            kind, scope, when = row.get(SYS_KIND), row.get(SYS_SCOPE), row.get(SYS_WHEN)
            if not isinstance(kind, str) or not isinstance(when, (int, float)):
                continue
            if not on_path(kind, scope):
                continue
            if kind in _OPENERS:
                open_rows[(kind, scope)] = when
                continue
            started = open_rows.pop((_CLOSERS[kind], scope), None)
            duration = row.get(SYS_DURATION)
            if isinstance(duration, (int, float)) and duration > 0:
                # The return knows how long it was down, which is truer
                # than a down row that may belong to another episode.
                started = when - duration
            if started is None or any(a <= started <= b for a, b in restarted):
                continue
            found.append({
                "start": dt_util.utc_from_timestamp(started).isoformat(),
                "minutes": max(1, round((when - started) / 60)),
                "what": self._outage_label(kind, scope),
                "devices": row.get(SYS_DEVICES),
                "worst": row.get(SYS_WORST),
                "maintenance": any(a <= started <= b for a, b in windows),
            })
        found.sort(key=lambda item: item["start"])
        return found


class BriefViewMixin:
    """The Daily Brief tab, by calendar day.

    A day that has finished runs midnight to midnight; today runs
    midnight to now. The written brief keeps its own window, brief
    time to brief time, because a file named for a day must not be
    rewritten at midnight; a page a person steps through is easier to
    read by the calendar. Everything shown comes from the records the
    written brief reads, rendered with its own phrasing.
    """

    def _brief_day_bounds(self, day: date) -> tuple[float, float, bool]:
        """Return a day's start, its end, and whether it is today.

        A finished day ends at the next local midnight rather than 24
        hours after it began, because the day the clocks go back runs
        25 hours and the day they go forward runs 23. The end belongs to
        the next day, so an event at the stroke of midnight is told once.
        """
        start = dt_util.as_utc(dt_util.start_of_local_day(day)).timestamp()
        now = dt_util.utcnow().timestamp()
        today = day == dt_util.now().date()
        end = (
            now
            if today
            else dt_util.as_utc(
                dt_util.start_of_local_day(day + timedelta(days=1))
            ).timestamp()
        )
        return start, end, today

    def _brief_earliest_day(self) -> date:
        """The oldest day the incidents still cover."""
        return dt_util.now().date() - timedelta(days=INCIDENT_KEEP_DAYS - 1)

    def _standing_at(self, moment: float) -> list[dict[str, Any]]:
        """The problems that were open at that moment, from the incidents.

        A problem is standing if it opened before the moment and
        nothing closed it after. Rebuilt rather than stored, so a past
        day reads with today's wording and nothing new is kept.
        """
        opened: dict[tuple[Any, Any], dict[str, Any]] = {}
        for row in sorted(
            (r for r in self.data.get(DATA_INCIDENTS) or [] if isinstance(r, dict)),
            key=lambda r: r.get(INC_WHEN) or 0,
        ):
            when = row.get(INC_WHEN)
            if not isinstance(when, (int, float)) or when > moment:
                continue
            key = (row.get(INC_DEVICE_ID), row.get(INC_KIND))
            if row.get(INC_EVENT) == INCIDENT_OPENED:
                opened[key] = row
            elif row.get(INC_EVENT) == INCIDENT_RESOLVED:
                opened.pop(key, None)
        # A problem the list still holds has held it without a break
        # since that kind's own start, whatever the incident log says:
        # the log reopens an unavailable device at a restart or a bridge
        # outage, and keeps 14 days, so an older fault would read as
        # starting on its last reopening or not at all. The list's start
        # is the true one (rule DASH-02).
        held: dict[tuple[Any, Any], float] = {}
        for item in self.todo_items:
            device_id = item.get(TODO_DEVICE_ID)
            # A device's problems only: an outage's row is told by the
            # day's events, not as a device.
            if not isinstance(device_id, str) or device_id.startswith("upstream:"):
                continue
            for kind, start in (item.get(TODO_KINDS) or {}).items():
                if kind not in TODO_KIND_FAMILIES:
                    continue
                if (
                    isinstance(start, (int, float))
                    and not isinstance(start, bool)
                    and start <= moment
                ):
                    held[(item.get(TODO_DEVICE_ID), kind)] = float(start)
                    if (item.get(TODO_DEVICE_ID), kind) not in opened:
                        opened[(item.get(TODO_DEVICE_ID), kind)] = {
                            INC_DEVICE_ID: item.get(TODO_DEVICE_ID),
                            INC_KIND: kind,
                            INC_EVENT: INCIDENT_OPENED,
                            INC_WHEN: float(start),
                            INC_NAME: item.get(TODO_SORT_NAME),
                        }
        rows = []
        for (device_id, kind), row in opened.items():
            if kind == TODO_KIND_FLAPPING:
                # In the day's Short Drop-Outs section (rule BRIEF-19).
                continue
            if self._brief_muted(device_id, kind):  # type: ignore[attr-defined]
                # The kinds its mutes cover, as the written brief (rule BRIEF-08).
                continue
            began = self._began_at(row)  # type: ignore[attr-defined]
            if (device_id, kind) in held:
                began = min(began, held[(device_id, kind)])
            rows.append({
                "device_id": device_id,
                # The name it has today, as every surface (rule DEV-02);
                # the stored one only for a device no longer known.
                "name": (
                    self._device_names.get(device_id)
                    or row.get(INC_NAME)
                    or self._device_name(device_id)
                ),
                # The words the brief used when it opened: a past day
                # has no record of the level it read that night.
                "problem": self._brief_phrase(row),
                # From when it went, as the events beside it, or from the
                # list's own start where that is earlier.
                "since": _iso(began),
                "seconds": moment - began,
                "acknowledged": False,
                "uid": None,
            })
        rows.sort(key=lambda r: r["seconds"], reverse=True)
        return rows

    def _standing_now(self) -> list[dict[str, Any]]:
        """Today's standing problems, from the list itself, acknowledged
        ones included: the tab can tick them, which the written brief
        cannot, since the file leaves them out (rule NOTE-08)."""
        now = dt_util.utcnow().timestamp()
        lefts = self.falling_clauses()  # type: ignore[attr-defined]
        rows = []
        for item in self.todo_items:
            device_id = item.get(TODO_DEVICE_ID)
            if not device_id or device_id in self._muted_devices:
                continue
            view = self.problem_view(item, lefts)  # type: ignore[attr-defined]
            since = view["since"]
            rows.append({
                "device_id": device_id,
                "name": view["name"],
                "problem": self._problem_text(item),
                "since": _iso(since),
                "seconds": now - since if since is not None else None,
                "acknowledged": item.get(TODO_STATUS) == "completed",
                "uid": item.get(TODO_UID),
            })
        rows.sort(key=lambda r: (r["acknowledged"], -(r["seconds"] or 0)))
        return rows

    def _brief_drops(self, end: float | None) -> dict[str, Any]:
        """The Short Drop-Outs section of a day (rule BRIEF-19): its rows,
        its help, and for a past day whose drops are gone, nothing."""
        if end is not None and not self.short_drops_known_at(end):  # type: ignore[attr-defined]
            return {"rows": [], "help": ""}
        return {
            "rows": [
                {**row, "last": _iso(row["last"]), "longest": self._human_span(row["longest"])}
                for row in self.short_drop_rows(end)  # type: ignore[attr-defined]
            ],
            "help": SHORT_DROP_HELP,
        }

    def dashboard_brief(self, day: date) -> dict[str, Any] | None:
        """One day of the brief, or None for a day no longer kept."""
        today = dt_util.now().date()
        earliest = self._brief_earliest_day()
        if day > today or day < earliest:
            return None
        start, end, is_today = self._brief_day_bounds(day)
        silenced = self._acknowledged_devices()
        # The written brief's fold, so the tab never calls an
        # escalation a recovery the file does not.
        incidents = [
            row
            for row in withdrawals_once(fold(self.incident_rows()))
            if start <= row[INC_WHEN] < end
            and self._brief_keeps(row)  # type: ignore[attr-defined]
            and row[INC_DEVICE_ID] not in silenced
        ]
        system = [
            row
            for row in self.data.get(DATA_SYSTEM_EVENTS) or []
            if isinstance(row, dict)
            and isinstance(row.get(SYS_WHEN), (int, float))
            and start <= row[SYS_WHEN] < end
        ]
        events = [
            {
                # An unavailable opening at when the device went, as
                # the written brief has it.
                "when": _iso(self._began_at(row)),  # type: ignore[attr-defined]
                "who": self._told_name(row),
                "device_id": row.get(INC_DEVICE_ID),
                "what": self._brief_phrase(row),
            }
            for row in incidents
        ] + [
            {
                "when": _iso(row[SYS_WHEN]),
                "who": self._system_event_who(row),
                "device_id": self._system_event_device(row),
                "what": self._system_event_phrase(row),
            }
            for row in system
            # A burst's end is told with its start (rule UP-17).
            if row.get(SYS_KIND) != SYS_STORM_CLOSED
        ]
        events.sort(key=lambda row: row["when"] or "", reverse=True)
        # Repeat offenders look back seven days from the day shown, so
        # they can be told only while those days are still on record.
        held_from = dt_util.utcnow().timestamp() - INCIDENT_KEEP_DAYS * 86400.0
        covered = end - REPEAT_WINDOW_DAYS * 86400.0 >= held_from
        repeat: dict[str, Any] = {
            "available": covered,
            "rows": [],
            "paragraph": "",
            "words": "",
        }
        if covered:
            # The rows the brief's section is built from, so the tab
            # and the file say the same thing about the same devices.
            # The tab draws the table itself from the rows, because
            # printing the section's Markdown would give a paragraph of pipes.
            rows = self._repeat_offender_rows(end)
            repeat["rows"] = [
                {
                    "device_id": row.get("device_id"),
                    "name": row["name"],
                    "what": row["what"],
                    "times": row["n"],
                    "when": row["when"],
                    "typical": row["typical"],
                    "with": row["with"],
                }
                for row in rows
            ]
            if rows:
                repeat["paragraph"] = REPEAT_PARAGRAPH
            else:
                repeat["words"] = (
                    "No device failed more than once in the seven days "
                    "before this one for no obvious reason."
                )
        else:
            repeat["words"] = (
                "Repeat offenders are counted over the seven days before the "
                "day shown, and those days are no longer on record."
            )
        return {
            "day": day.isoformat(),
            "is_today": is_today,
            "window": {"start": _iso(start), "end": _iso(end)},
            "earliest": earliest.isoformat(),
            "back": (day - timedelta(days=1)).isoformat() if day - timedelta(days=1) >= earliest else None,
            "forward": (day + timedelta(days=1)).isoformat() if day < today else None,
            "now": self._standing_now() if is_today else self._standing_at(end),
            "drops": self._brief_drops(None if is_today else end),
            "rejoins": {"rows": self.rejoin_rows(day), "help": REJOIN_HELP},  # type: ignore[attr-defined]
            "events": events,
            "counts": {
                "events": len(events),
                "opened": sum(1 for row in incidents if row[INC_EVENT] == INCIDENT_OPENED),
                "resolved": sum(1 for row in incidents if row[INC_EVENT] == INCIDENT_RESOLVED),
            },
            "repeat": repeat,
        }


class TrendsViewMixin:
    """The Battery Trends and Signal Trends tabs.

    Fleet views: which of a house's models eat cells, and which days
    several devices had a bad signal at once. Neither question can be
    answered from one device's page. Worked out when asked, from the
    reports' own functions and the daily series already kept.
    """

    def _battery_cells(self) -> list[tuple[str, dict[str, Any], list[float]]]:
        """Watched cells with a readable level, from their first day.

        Every cell with a level is counted, so the Bank, the type picker
        and By Model agree with the headline and Other Cells; a cell with
        under four weeks of days reads "learning" for its rate (rules
        BAT-18, BAT-19)."""
        cells = []
        for device_id, record in self.watched_records():
            if device_id in self._muted_devices or self._battery_muted(device_id):
                continue
            level = record.get(DEV_BATTERY_VALUE)
            if not isinstance(level, (int, float)) or float(level) > BATTERY_READABLE_MAX:
                continue
            series = [
                value for value in (record.get(DEV_BATTERY_DAILY) or [])
                if isinstance(value, (int, float))
            ]
            cells.append((device_id, record, series))
        return cells

    def battery_model_paces(self) -> dict[str, dict[str, Any]]:
        """For each cell, how fast the others of its model fall (rule BAT-16).

        Others means the cells of the same maker and model, the grouping
        By Model uses, the cell itself left out. A cell with no weekly
        fall yet (under four weeks of history, risen or flat) is left
        out rather than counted as losing nothing, which would pull the
        pace toward zero.
        The pace is a range, the slowest and the fastest of the others'
        falls over the last four weeks, points a week. Shown beside a
        battery as context and never used as its time left: a battery
        given its sisters' pace missed its own by about as much as the
        pace itself, since a door opened forty times a day and one
        opened twice share a model, not a drain. At least two others
        with a fall, or nothing is said.
        """
        registry = dr.async_get(self.hass)
        groups: dict[tuple[str, str], list[tuple[str, float | None]]] = {}
        for device_id, _record, series in self._battery_cells():
            device = registry.async_get(device_id)
            maker = device_field(device, "manufacturer")
            model = device_field(device, "model")
            # No model, or one that names no product, has no sisters to
            # pace against: unrelated batteries would be pooled (rule
            # DEV-06).
            if not maker or not model or stands_for_none(maker, model):
                continue
            key = (maker, model)
            drop = battery_month_drop(series)
            groups.setdefault(key, []).append(
                (device_id, drop / 3 if drop is not None else None)
            )
        paces: dict[str, dict[str, Any]] = {}
        for (maker, model), cells in groups.items():
            for device_id, _own in cells:
                others = [
                    fall for other, fall in cells
                    # A cell that rose (a new cell, a recharge) or held
                    # flat (a cell that reads 100 for weeks) has no fall
                    # to give.
                    if other != device_id and fall is not None and fall > 0
                ]
                if len(others) < BATTERY_MODEL_PACE_MIN_OTHERS:
                    continue
                paces[device_id] = {
                    "model": f"{maker} {model}",
                    "others": len(others),
                    "pace_low": round(min(others), 2),
                    "pace_high": round(max(others), 2),
                }
        return paces

    def battery_trends(self) -> dict[str, Any]:
        """The battery fleet: the bank, every model, and the report's groups."""
        registry = dr.async_get(self.hass)
        groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        bank = [0] * 10
        # Each device's type, read once: the tab narrows to one
        # type, and By Model lists the types a model's cells have.
        types: dict[str, str | None] = {}

        def type_of(device_id: str | None) -> str | None:
            if not device_id:
                return None
            if device_id not in types:
                types[device_id] = self.type_words(device_id)  # type: ignore[attr-defined]
            return types[device_id]

        cell_rows: list[dict[str, Any]] = []
        for device_id, record, series in self._battery_cells():
            level = float(record[DEV_BATTERY_VALUE])
            bank[min(9, int(level // 10))] += 1
            device = registry.async_get(device_id)
            maker = device_field(device, "manufacturer")
            model = device_field(device, "model")
            key = (maker or "not reported", model or "not reported")
            # A device that names no product is a row of its own, not
            # pooled with unrelated hardware that also names none, as its
            # pace is not (rule DEV-06).
            alone = not maker or not model or stands_for_none(maker, model)
            cell = {
                "device_id": device_id,
                "name": self._device_name(device_id),
                "level": level,
                # Today's high and low so far, beside the level (rule BAT-17).
                "today": battery_today(record),
                # Points a week over the last four weeks, negative for a
                # fall, as the models table sorts: the
                # hungriest model first.
                # A battery gains charge only when it is changed or
                # charged, which starts its history again, so a rise
                # left over reads as no change: "stable" (rule BAT-18).
                "rate": min(0.0, -(battery_month_drop(series) or 0.0) / 3),
                "type": type_of(device_id),
                # Under four weeks heard, its rate reads "learning"
                # (rule BAT-19).
                "learning": battery_heard_days(series) < BATTERY_FIT_MIN_DAYS,
            }
            groups.setdefault((*key, device_id if alone else ""), []).append(cell)
            # "alone" tells the page to keep this cell a row of its own
            # when it regroups by type, as here.
            cell_rows.append({**cell, "maker": key[0], "model": key[1], "alone": alone})
        models = []
        for (maker, model, alone_id), cells in groups.items():
            lowest = min(cells, key=lambda cell: cell["level"])
            kinds: dict[str, int] = {}
            for cell in cells:
                kinds[cell["type"] or ""] = kinds.get(cell["type"] or "", 0) + 1
            models.append({
                "maker": maker,
                "model": model,
                "cells": len(cells),
                "rate": _middle([cell["rate"] for cell in cells]),
                "typical": _middle([cell["level"] for cell in cells]),
                "lowest": lowest["level"],
                "lowest_today": lowest["today"],
                "lowest_name": lowest["name"],
                "lowest_id": lowest["device_id"],
                "learning": all(cell["learning"] for cell in cells),
                # A device that names no product is a row of its own, and
                # the page names the device so two such rows can be told
                # apart (rule BAT-18).
                "alone": bool(alone_id),
                # Each type its cells have and how many, most first;
                # "" for cells with no type.
                "types": sorted(kinds.items(), key=lambda item: (-item[1], item[0])),
            })
        models.sort(key=lambda row: (row["rate"], -row["cells"]))
        report = self._battery_rows()
        paces = self.battery_model_paces()

        def listed(rows: list[dict[str, Any]], falling: bool = False) -> list[dict[str, Any]]:
            out = []
            for row in rows:
                device_id = row.get("device_id")
                cell, lithium = (
                    self.battery_cell(device_id) if isinstance(device_id, str) else (None, None)  # type: ignore[attr-defined]
                )
                item = {
                    "device_id": row.get("device_id"),
                    "name": row.get("name"),
                    "type": type_of(row.get("device_id")),
                    "level": row.get("level"),
                    # Today's high and low so far, beside the level (rule BAT-17).
                    "today": battery_today(
                        self.data[DATA_DEVICES].get(row["device_id"]) or {}
                    ) if isinstance(row.get("device_id"), str) else None,
                    "since": row.get("since"),
                    "steps": BATTERY_STEPS_WORDS.get(str(row.get("steps") or ""), ""),
                    # Large steps give no time left (rule BAT-10), so TIME
                    # LEFT says "can't tell" (rule BAT-13).
                    "coarse": row.get("steps") == BATTERY_STEPS_COARSE,
                    # The battery it takes, as its Power row says it, or
                    # None when nobody has said; a lithium cell holds
                    # near full until its end (rule BAT-16).
                    "cell": cell,
                    "lithium": lithium,
                    # The others of its model, as context (rule BAT-16).
                    "model_pace": paces.get(row["device_id"]) if isinstance(row.get("device_id"), str) else None,
                    # Every part of the reading said together (rule BAT-12).
                    "words": row.get("reading_words") or "",
                    "swing": bool(row.get("swing")),
                }
                if falling:
                    item.update({
                        "weeks": row.get("weeks") or [],
                        "reading": row.get("reading"),
                        "pace": -row["slope"] * BATTERY_WEEK_DAYS,
                        "left": self.battery_time_left_range(row["days"], row.get("days_far")),
                        "until": self.battery_until_words(row),
                        "left_soon": row["days"] <= self._battery_days(),
                        # The near end, which Batteries to Watch sorts by.
                        "days_left": row["days"],
                        # Falling at a steady pace inside Days Till Low:
                        # Batteries to Watch, with no warning (rule BAT-14).
                        "watch": row["days"] <= self._battery_days() and not row.get("low")
                        and row.get("reading") != READING_ACCELERATING,
                    })
                else:
                    item["days"] = len(row.get("series") or [])
                    # Points lost over the last four weeks, from the
                    # first week's average to the last's, rather than a
                    # rate per day, which describes a wobble.
                    item["month_drop"] = battery_month_drop(row.get("series") or [])
                # The voltage beside the level, and the coin cell scale
                # it is read against (rule BAT-03).
                record = (self.data[DATA_DEVICES].get(device_id) or {}) if isinstance(device_id, str) else {}
                view = self.resting_volts_view(device_id, record) if record else None  # type: ignore[attr-defined]
                volts = view["volts"] if view else record.get(DEV_BATTERY_VOLTS_TODAY_HIGH)
                item["volts"] = f"{volts:.1f}" if isinstance(volts, (int, float)) and not isinstance(volts, bool) else None
                item["coin"] = bool(self.coin_cell(device_id)) if isinstance(device_id, str) else False  # type: ignore[attr-defined]
                # What TIME LEFT says for a cell with no forecast: under
                # four weeks heard it is learning, and a device that is
                # unavailable has no reading to forecast from (rule BAT-13).
                # Counted over the last 42 days, days with no reading among
                # them, as the forecast counts them (rule BAT-10).
                item["learning"] = battery_heard_days(battery_calendar(record)) < BATTERY_FIT_MIN_DAYS
                item["unavailable"] = record.get(DEV_FROZEN_CATEGORY) == FREEZE_CATEGORY_UNAVAILABLE
                # Empty: the device has been unavailable or frozen for two days
                # or more, as forecasts to empty are scored (rule BAT-15). A
                # reading of 0 from a device still reporting is not.
                item["stopped"] = battery_stopped(record, dt_util.utcnow().timestamp())
                out.append(item)
            return out

        questions = self.battery_question_rows()  # type: ignore[attr-defined]
        problems, others = self._battery_page_groups(report, listed)

        return {
            "cells": sum(model["cells"] for model in models),
            "bank": bank,
            "models": models,
            "falling": listed(report["falling"], falling=True),
            "low": listed(report["low"]),
            "steady": listed(report["flat"]),
            # Batteries With Problems, worst first, and every other cell
            # (rule BAT-18).
            "problems": problems,
            "others": others,
            "unreadable": [
                {"device_id": row.get("device_id"), "name": row.get("name"), "level": row.get("level"),
                 "type": type_of(row.get("device_id"))}
                for row in report["unreadable"]
            ],
            "no_battery": len(report["absent"]),
            # The same, by type, for the tab narrowed to one.
            "no_battery_types": _count_types(type_of(row.get("device_id")) for row in report["absent"]),
            "cell_rows": cell_rows,
            # Each battery type's low line, and the level a cell of each
            # is judged falling at or under (rules BAT-03, BAT-10).
            "thresholds": self.low_thresholds,  # type: ignore[attr-defined]
            "learning": self._battery_learning(),
            # The rises Device Sentinel asks about, at the top of the tab
            # and counted in its name (rule BAT-06).
            "questions": questions,
        }

    def _battery_page_groups(
        self, report: dict[str, Any], listed: Any
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Batteries With Problems and Other Cells, as Battery Trends
        shows them (rule BAT-18).

        A problem is a cell below its threshold, one whose decay is
        accelerating, or a coin cell whose voltage is falling, said once
        in that order, worst first, as the Problem List says it. Every
        other cell is an other cell: falling at a steady pace with its
        time left, holding its charge, or not judged, above three times
        its threshold.
        """
        falling = {row["device_id"]: row for row in listed(report["falling"], falling=True)}
        falling_rows = {row["device_id"]: row for row in report["falling"]}
        volts = {row["device_id"]: row for row in self.battery_falling_rows(report["falling"]) if row.get("volts")}
        problems: list[dict[str, Any]] = []
        told: set[str] = set()
        for item in listed(report["low"]):
            source = falling_rows.get(item["device_id"])
            item.update({
                "state": "low",
                "month_drop": item.get("month_drop"),
                # Empty in, once a low cell is measurably falling (rule BAT-13).
                "left": self.battery_until_words(source) if source else None,
            })
            problems.append(item)
            told.add(item["device_id"])
        for device_id, item in falling.items():
            if device_id in told or item.get("reading") != READING_ACCELERATING:
                continue
            item.update({"state": "accelerating", "left": item.get("until") or item.get("left")})
            item["month_drop"] = battery_month_drop(falling_rows[device_id].get("series") or [])
            problems.append(item)
            told.add(device_id)
        flat = {row["device_id"]: row for row in listed(report["flat"])}
        for device_id, row in volts.items():
            if device_id in told:
                continue
            item = flat.get(device_id) or falling.get(device_id)
            if item is None:
                continue
            series = (falling_rows.get(device_id) or {}).get("series")
            if series is not None:
                item["month_drop"] = battery_month_drop(series)
            # No time left until there is data to forecast from (rule BAT-03).
            item.update({"state": "volts", "since": row.get("since"), "left": None})
            problems.append(item)
            told.add(device_id)
        others: list[dict[str, Any]] = []
        for device_id, item in falling.items():
            if device_id in told:
                continue
            item["month_drop"] = battery_month_drop(falling_rows[device_id].get("series") or [])
            item.update({"state": "steady", "left": item.get("until") or item.get("left")})
            others.append(item)
        for device_id, item in flat.items():
            if device_id in told:
                continue
            level = item.get("level")
            ceiling = self.battery_ceiling_for(device_id)
            judged = isinstance(level, (int, float)) and level <= ceiling
            # The level it is judged at or under, so a cell above it says
            # "above 30%" rather than "not judged" (rule BAT-18).
            item.update({"state": "holding" if judged else "not_judged", "left": None, "ceiling": ceiling})
            if judged and not item.get("words"):
                # Under the ceiling and still without a reading: a cell
                # in large steps is never judged, and one without four
                # weeks of the last six heard is still learning; neither
                # is "Stable" (rules BAT-09, BAT-10).
                record = self.data.get(DATA_DEVICES, {}).get(device_id) or {}  # type: ignore[attr-defined]
                if isinstance(record, dict) and self.battery_steps(record) == BATTERY_STEPS_COARSE:  # type: ignore[attr-defined]
                    item["words"] = "Coarse, not judged"
                elif item.get("learning"):
                    item["words"] = "Learning"
            others.append(item)
        return problems, others

    def _battery_learning(self) -> dict[str, Any] | None:
        """While no battery has four weeks heard, the box at the top of
        Battery Trends: the day the first forecast can come, how far the
        house has got, and how many batteries are marked low now
        (rule BAT-19). None once one battery has its four
        weeks, or when no battery reports a level."""
        most = -1
        low_now = 0
        for device_id, record in self.watched_records():
            if device_id in self._muted_devices or self._battery_muted(device_id):
                continue
            level = record.get(DEV_BATTERY_VALUE)
            if not isinstance(level, (int, float)) or isinstance(level, bool) or float(level) > BATTERY_READABLE_MAX:
                continue
            heard = battery_heard_days(battery_calendar(record))
            if heard >= BATTERY_FIT_MIN_DAYS:
                return None
            most = max(most, heard)
            # Marked low, as the Problem List and the headline count it.
            if record.get(DEV_BATTERY_LOW):
                low_now += 1
        if most < 0:
            return None
        start = dt_util.now().date() + timedelta(days=BATTERY_FIT_MIN_DAYS - most)
        return {"day": most, "need": BATTERY_FIT_MIN_DAYS, "start": start.isoformat(), "low_now": low_now}

    def _trend_response(self, device_id: str) -> dict[str, Any] | None:
        """The Response column of Signal Trends, or None (rule SIG-25)."""
        view = self.response_view(device_id)  # type: ignore[attr-defined]
        if view is None:
            return None
        return {
            "usual_ms": view["usual_ms"],
            "learning": view["learning"],
            # The same days and the same count as its page (rule SIG-30).
            **windows(
                self._response_days(device_id), dt_util.now().date())["window"],  # type: ignore[attr-defined]
        }

    @staticmethod
    def _signal_silent(record: dict[str, Any], raw: list[Any], today: date) -> bool:
        """Whether a device has no signal reading in the last seven days
        (rule SIG-12). Its readings' own dates say so. A device silent
        since before those dates were kept has none, and its old readings
        would count as the newest days, so it is told by when it was last
        heard."""
        blocks = record.get(DEV_DAILY_DATES)
        if isinstance(blocks, dict) and blocks.get(FAMILY_SIGNAL):
            days = [
                day for day, value in zip(dates_for(record, FAMILY_SIGNAL, len(raw), today - timedelta(days=1)), raw)
                if isinstance(value, (int, float))
            ]
            return not days or (today - days[-1]).days > 7
        last = record.get(DEV_LAST_ACTIVITY)
        if not isinstance(last, (int, float)) or isinstance(last, bool) or not math.isfinite(last):
            return False
        return dt_util.utcnow().timestamp() - last > 8 * 86400.0

    def signal_trends(self) -> dict[str, Any]:
        """The signal fleet: where each link sits against its own normal,
        and the days several devices had a bad one together."""
        devices = []
        # A device with a signal and fewer days than a trend needs: listed
        # under Still Learning with the day its trend starts (rule SIG-18).
        learning = []
        scales: dict[str, int] = {}
        bad_by_day: dict[str, int] = {}
        # A device with no reading in the last seven days has no "this
        # week" to compare: named, and left out (rule SIG-12).
        silent: list[dict[str, Any]] = []
        today = dt_util.now().date()
        for device_id, record in self.watched_records():
            if device_id in self._muted_devices or self._signal_muted(device_id):
                continue
            raw = record.get(DEV_SIGNAL_DAILY_P50) or []
            # Only the days since its comparison started again, if it
            # was: re-paired, or its network moved channel (rule SIG-21).
            daily = [
                value for value in raw[signal_start(record, len(raw)):]
                if isinstance(value, (int, float))
            ]
            if len(daily) < SIGNAL_TREND_MIN_DAYS:
                now_value = record.get(DEV_SIGNAL_VALUE)
                if daily or (isinstance(now_value, (int, float)) and not isinstance(now_value, bool)):
                    learning.append({
                        "device_id": device_id,
                        "name": self._device_name(device_id),
                        "scale": record.get(DEV_SIGNAL_SCALE) or "unknown",
                        "now": now_value,
                        "days": len(daily),
                        "from": (today + timedelta(days=SIGNAL_TREND_MIN_DAYS - len(daily))).isoformat(),
                        "restarted": self.signal_restart_view(record),
                    })
                continue
            older = daily[:-7] or daily[-7:]
            now = _middle(daily[-7:])
            normal = _middle(older)
            # Its own spread, with a floor of one point: a link whose
            # readings never varied has none, and nothing can be
            # divided by nothing.
            middle = max(_middle([abs(value - normal) for value in older]), 1.0)
            judged = [
                self.signal_day_judgment(record, index)
                for index in range(len(record.get(DEV_SIGNAL_DAILY_P5) or []))
            ]
            bad = 0
            # Each bad day on its own date: a day with no reading writes
            # no row, so counting back from today would put every bad
            # day before it on the wrong date.
            dated = dates_for(record, FAMILY_SIGNAL, len(judged), today - timedelta(days=1))
            for index, day in enumerate(judged):
                if not day or not day["bad"]:
                    continue
                when = dated[index]
                back = (today - when).days - 1
                bad_by_day[when.isoformat()] = bad_by_day.get(when.isoformat(), 0) + 1
                if back < DAILY_MAX_KEEP:
                    bad += 1
            if self._signal_silent(record, raw, today):
                silent.append({"device_id": device_id, "name": self._device_name(device_id)})
                continue
            counts = [
                value for value in (record.get(DEV_SIGNAL_DAILY_COUNT) or [])[-DAILY_MAX_KEEP:]
                if isinstance(value, (int, float))
            ]

            scale = record.get(DEV_SIGNAL_SCALE) or "unknown"
            scales[scale] = scales.get(scale, 0) + 1
            last = next((day for day in reversed(judged) if day), None)
            devices.append({
                "device_id": device_id,
                "name": self._device_name(device_id),
                "scale": scale,
                "now": record.get(DEV_SIGNAL_VALUE),
                # Its normal is the judgment's baseline, the one the
                # bad-day line beside it is built from, so the device
                # page and this tab print the same number. The change
                # below is measured against the middle of the days
                # before this week, which leaves this week out and is a
                # different question; the tab names it Before This Week
                # (rule SIG-12).
                "normal": last["normal"] if last else normal,
                "line": last["line"] if last else None,
                # The two middles the change is taken between, so the
                # row adds up: the last seven days' and the days before
                # them.
                "week": now,
                "usual": normal,
                "change": now - normal,
                # In the device's own spreads, so a steady link and a
                # jumpy one are judged by their own standards.
                "spreads": (now - normal) / middle,
                "bad_days": bad,
                "readings_a_day": _middle(counts) if counts else None,
                "days": len(daily),
                # How fast it carries out commands beside its signal, for
                # a device whose commands are measured (rule SIG-25).
                "response": self._trend_response(device_id),
            })
        silent.sort(key=lambda row: (str(row["name"]).casefold(), row["device_id"]))
        devices.sort(key=lambda row: (row["spreads"] if row["spreads"] is not None else 0))
        learning.sort(key=lambda row: (-row["days"], str(row["name"]).casefold(), row["device_id"]))
        unsteady = sum(1 for row in devices if row["bad_days"])
        return {
            "devices": devices,
            "learning": learning,
            "silent": silent,
            "need": SIGNAL_TREND_MIN_DAYS,
            "scales": scales,
            "bad_days": sorted(
                ({"day": day, "devices": count} for day, count in bad_by_day.items() if count > 1),
                key=lambda row: row["day"],
                reverse=True,
            ),
            "counts": {"unsteady": unsteady, "steady": len(devices) - unsteady},
            # The devices in a flap, beside their signal, because a
            # link that keeps dropping is where a person looking at
            # network health looks first.
            "dropping_out": [
                {
                    "device_id": row["device_id"],
                    "name": row["name"],
                    "drops": row["drops"],
                    "since": _iso(row["since"]),
                    "signal": next(
                        (
                            device.get("now")
                            for device in devices
                            if device.get("device_id") == row["device_id"]
                        ),
                        None,
                    ),
                }
                for row in self.flapping_list
            ],
        }
