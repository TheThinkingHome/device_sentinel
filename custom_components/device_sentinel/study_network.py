# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/study_network.py, Version: 0.33.15 (2027-01-01)

"""The Network Health study: what each Zigbee and Z-Wave network says
about itself, counted, for the diagnostics download (rule STACK-26).

- **Zigbee2MQTT** publishes its log on `bridge/logging` and a health
  report on `bridge/health`. The log gives the commands that failed, the
  devices that did not answer, the routes that failed and the
  coordinator's own hourly counters.
- **ZHA** holds the coordinator's counters and each device's path in
  memory.
- **Z-Wave JS** holds each device's and the controller's counters, and
  the route last used, and says at once when a device goes dead or comes
  back (network_zwave.py).

Listening and reading memory only. Nothing is sent to a network, no log
level is changed, and nothing here judges a device.

Each network keeps a count by the hour, and one by day for each device.
A few events are kept whole: a command that failed, a device that did
not answer, a device that left. A line of the log is never kept as it
came, since it can hold anything: a warning or error of a kind not
counted here keeps the part of Zigbee2MQTT that wrote it, with a count,
and one example of its words with what can be private taken out
(network_unknown.py).

Zigbee2MQTT sends a line of its log once when the same line comes twice
in a row, so its log file can hold more than are counted here.

The log is read as the author of the driver that writes it reads it, in
Zigbee2MQTT Ember Helper: each failed try of one message writes a line of
its own, so the same error for the same device within 2.5 seconds is one
message, and the errors of Zigbee2MQTT's first minute are left out. The
coordinator's counters are written once an hour for the hour before, so
they are counted half an hour back.

The counts are stored under numbers, not names, which keeps fourteen
days small: `FIELDS` may only be added to at its end.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components import mqtt
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MEASURE_NETWORK,
    CONF_SHARE_NAMES,
    DATA_NETWORK_DAYS,
    DATA_NETWORK_HOURS,
    DATA_NETWORK_PATHS,
    DATA_NETWORK_STUDY,
    DEFAULT_MEASURE_NETWORK,
    DEFAULT_SHARE_NAMES,
    LOGGER,
    NETWORK_STUDY_DAYS,
    NETWORK_STUDY_DEVICES,
    NETWORK_STUDY_EVENTS,
    NETWORK_STUDY_KINDS,
    STACK_ZHA,
    STACK_ZWAVE,
    Z2M_IDENTIFIER_MARK,
    Z2M_TOPIC_HEALTH,
    Z2M_TOPIC_LOGGING,
    Z2M_TOPIC_MAP,
)
from .device_fields import identifier_values
from .network_paths import read_node_dead
from .network_unknown import clean_lines, devices_in, keep_line, line_said, without_secrets
from .network_zwave import clean_zwave_part
from .normalise import COUNT_HIGHEST, MOMENT_HIGHEST, MOMENT_LOWEST
from .stack_z2m import is_instance
from .study import extended_on
from .study_stacks import _listed, _plain, _read, entry_tags, live_entries, node_devices, tagged

HOUR = 3600
# New counts are saved at most this often, and always at a stop. A
# network that is counted has new counts every minute.
_SAVE_SECONDS = 3600
# The coordinator's hourly counters belong to the hour before their line.
_COUNTERS_BACK_SECONDS = HOUR / 2
# The same route error for the same device this soon after is another try
# of the same message, and one this soon after a start is no fault.
ROUTE_REPEAT_SECONDS = 2.5
ROUTE_START_SECONDS = 60.0
# How near Zigbee2MQTT's stop its word that the coordinator is gone comes.
LOST_NEAR_SECONDS = 90.0
# Zigbee2MQTT's own clock and its uptime are each rounded, so a start
# this close to the last one known is the same start.
_SAME_START_SECONDS = 120

# What is counted, by the number it is stored under. Add at the end only.
FIELDS = (
    # Zigbee2MQTT's log.
    "commands_failed", "reads_failed", "pings_failed", "not_answering",
    "reads_after_reconnect_failed", "setup_failed", "left_the_network",
    "route_failed_many_to_one", "route_failed_source", "route_held_message_expired", "route_failed_other",
    "log_lines", "log_warnings", "log_errors",
    # The coordinator's radio, on a Silicon Labs coordinator.
    "radio_received", "radio_delivered", "radio_retries", "radio_not_acknowledged",
    "messages_delivered", "messages_retried", "messages_failed", "route_searches",
    "neighbours_added", "neighbours_removed", "neighbours_stale", "children_removed",
    "out_of_buffers", "relayed", "queue_full", "air_busy", "broadcasts_full",
    # The link between Zigbee2MQTT and the coordinator.
    "link_resent", "link_errors", "link_timeouts",
    # Zigbee2MQTT's health report.
    "device_messages", "device_left", "address_changed", "mqtt_waiting_max", "zigbee2mqtt_starts",
    # ZHA's and Z-Wave's paths.
    "path_changed",
    # Z-Wave JS.
    "commands_sent", "commands_received", "commands_dropped_sending", "commands_dropped_receiving",
    "response_timeouts", "round_trip_ms_max", "controller_sent", "controller_received",
    "controller_dropped_sending", "controller_dropped_receiving", "controller_nak", "controller_can",
    "controller_ack_timeouts", "controller_response_timeouts", "controller_callback_timeouts",
    # The radio noise a Z-Wave controller hears between messages, on each
    # of its channels: how many readings, their sum and the highest.
    "noise_readings",
    "noise_channel_0", "noise_channel_1", "noise_channel_2", "noise_channel_3",
    "noise_channel_0_max", "noise_channel_1_max", "noise_channel_2_max", "noise_channel_3_max",
    # A device that rejoined, a router that Zigbee2MQTT called offline, and
    # the joins that came straight to the coordinator.
    "rejoined", "went_offline", "joined_at_coordinator",
    # A device Zigbee2MQTT set up after it had failed to, and the times it
    # stopped because it lost its coordinator.
    "set_up", "coordinator_lost",
    # What Zigbee2MQTT would not send, and the pairings and device updates
    # that failed.
    "commands_refused", "interviews_failed", "updates_failed",
    # A Silicon Labs coordinator: messages thrown away as repeats and ones
    # it could not read, two devices on one address, the times it had no
    # room, and its own errors.
    "repeats_dropped", "messages_unreadable", "address_conflicts", "coordinator_busy", "coordinator_errors",
    # Zigbee2MQTT's own memory, in megabytes.
    "memory_mb_max",
    # A device that was not there to be given the time.
    "time_not_given",
    # Z-Wave JS: a device it called dead and one that came back, its
    # controller silent or unable to send, a message that failed between
    # two devices on its way, and what was done to the network.
    "went_dead", "came_back", "controller_unresponsive", "controller_jammed", "route_failed",
    "device_added", "device_removed", "routes_rebuilt",
)
# The first of the counts that came later than the rest: what is older than
# "fuller" has none of them, which is not the same as none happening.
FULLER_FROM = FIELDS.index("commands_refused")
# Noise is a strength in dBm, -127 to -1, and a count is never negative,
# so it is held as how far above this it is. 0 and more are no strength:
# the radio's word for a reading it does not have, or for a channel its
# region does not use.
NOISE_FLOOR = -128
_NUMBER = {name: str(number) for number, name in enumerate(FIELDS)}

# The coordinator's counters by the name Silicon Labs gives each, as ZHA
# holds them, with its place in Zigbee2MQTT's hourly line.
_EZSP = {
    "MAC_RX_UNICAST": (2, "radio_received"),
    "MAC_TX_UNICAST_SUCCESS": (3, "radio_delivered"),
    "MAC_TX_UNICAST_RETRY": (4, "radio_retries"),
    "MAC_TX_UNICAST_FAILED": (5, "radio_not_acknowledged"),
    "APS_DATA_TX_UNICAST_SUCCESS": (9, "messages_delivered"),
    "APS_DATA_TX_UNICAST_RETRY": (10, "messages_retried"),
    "APS_DATA_TX_UNICAST_FAILED": (11, "messages_failed"),
    "ROUTE_DISCOVERY_INITIATED": (12, "route_searches"),
    "NEIGHBOR_ADDED": (13, "neighbours_added"),
    "NEIGHBOR_REMOVED": (14, "neighbours_removed"),
    "NEIGHBOR_STALE": (15, "neighbours_stale"),
    "JOIN_INDICATION": (16, "joined_at_coordinator"),
    "CHILD_REMOVED": (17, "children_removed"),
    "NWK_FRAME_COUNTER_FAILURE": (21, "repeats_dropped"),
    "NWK_DECRYPTION_FAILURE": (25, "messages_unreadable"),
    "ALLOCATE_PACKET_BUFFER_FAILURE": (27, "out_of_buffers"),
    "RELAYED_UNICAST": (28, "relayed"),
    "PHY_TO_MAC_QUEUE_LIMIT_REACHED": (29, "queue_full"),
    "PHY_CCA_FAIL_COUNT": (32, "air_busy"),
    "BROADCAST_TABLE_FULL": (33, "broadcasts_full"),
}
_NCP_FIELDS = dict(_EZSP.values())
_NCP_LEAST = 34
# The serial link's counters by their place in Zigbee2MQTT's hourly line.
_ASH_FIELDS = {5: "link_resent", 16: "link_errors", 17: "link_errors", 26: "link_timeouts"}
_ASH_LEAST = 27

_ZWAVE_NODE = {
    "commands_tx": "commands_sent",
    "commands_rx": "commands_received",
    "commands_dropped_tx": "commands_dropped_sending",
    "commands_dropped_rx": "commands_dropped_receiving",
    "timeout_response": "response_timeouts",
}
_ZWAVE_CONTROLLER = {
    "messages_tx": "controller_sent",
    "messages_rx": "controller_received",
    "messages_dropped_tx": "controller_dropped_sending",
    "messages_dropped_rx": "controller_dropped_receiving",
    "nak": "controller_nak",
    "can": "controller_can",
    "timeout_ack": "controller_ack_timeouts",
    "timeout_response": "controller_response_timeouts",
    "timeout_callback": "controller_callback_timeouts",
}

# The lines counted (rule STACK-26). Each starts with the part of
# Zigbee2MQTT that wrote it, which older versions leave out.
_WRITER = re.compile(r"^(z2m|zh|zhc)((?::[\w-]+)*): ")
_PUBLISH = re.compile(r"Publish '(set|get)' '.*?' to '(.+?)' failed: '", re.DOTALL)
_PING = re.compile(r"Failed to ping '(.+?)' \(attempt (\d+)/(\d+), ")
_RECONNECT = re.compile(r"Failed to read state of '(.+?)' after reconnect")
_CONFIGURE = re.compile(r"Failed to configure '(.+?)', attempt ")
_SET_UP = re.compile(r"Successfully configured '(.+?)'")
_LOST = "Adapter disconnected, stopping"
_INTERVIEW = re.compile(r"Failed to interview '(.+?)', device has not")
_TIME = re.compile(r"Failed to sync time with '(.+?)' \(")
_UPDATE = re.compile(r"Request '[^']*' failed with error: '(?:OTA update|Update) of '(.+?)' failed \(")
_CONFLICT = re.compile(r"An ID conflict was detected for network address '(\d+|0x[0-9a-fA-F]+)'")
# What Zigbee2MQTT would not send, and why.
_REFUSED = (
    (re.compile(r"Entity '(.+?)' is unknown"), "no such device"),
    (re.compile(r"Cannot publish to unsupported device '(.+?)'"), "device not supported"),
    (re.compile(r"Device '(.+?)' has no endpoint "), "no such part of the device"),
    (re.compile(r"No converter available for '.*?' on '(.+?)': "), "nothing the device can do"),
)
# A coordinator that has no room, and one that failed, by how a line of
# its driver begins.
_BUSY = ("NOT READY", "Adapter queue full", "The adapter has run out of buffers")
_BROKE = ("Received unexpected reset from adapter", "Received ERROR from adapter", "ASH disconnected", "Fatal error, status=")
# Any other error a coordinator's driver writes, by the part that wrote
# it. A message it could not deliver is not the coordinator's own fault.
_DRIVER = re.compile(r"^zh(?::adapter)?:(?:ember|ezsp|zstack|deconz|zboss|zigate|zoh)\b[\w:-]*: (?!Delivery of )")
# One breakdown is several lines, so another this soon is the same one.
COORDINATOR_ERROR_SECONDS = 60.0
# What can be said again and again: one event an hour for each device.
_ONCE_AN_HOUR = ("commands_refused", "coordinator_errors", "address_conflicts")
# Who an event is about, where it is no device.
THE_COORDINATOR = "the coordinator"
THE_CONTROLLER = "the controller"
NOT_DEVICES = ("not a device", "not known", THE_COORDINATOR, THE_CONTROLLER)
_LEFT = re.compile(r"Device '(.+?)' left the network")
_ROUTE = re.compile(r"network/route error ROUTE_ERROR_(\w+) for \"?(\d+|0x[0-9a-fA-F]+)\"?")
_COUNTERS = re.compile(r"\[(NCP|ASH) COUNTERS\] ([\d,]+)")
_ROUTE_FIELDS = {
    "MANY_TO_ONE_ROUTE_FAILURE": "route_failed_many_to_one",
    "SOURCE_ROUTE_FAILURE": "route_failed_source",
    "INDIRECT_TRANSACTION_EXPIRY": "route_held_message_expired",
}
# Why a command failed, by what the end of its line says. The words are
# the adapters' own, read with a space for each underscore; anything else
# is "other". A command's own settings hold the word timeout, so that is
# read only as an adapter writes it.
_REASONS = (
    ("timed out", "no answer in time"),
    ("'timeout' (", "no answer in time"),
    ("timeout for ", "no answer in time"),
    ("response timeout", "no answer in time"),
    ("no network route", "no route"),
    ("nwk no route", "no route"),
    ("route discovery failed", "no route"),
    ("transaction expired", "not collected"),
    ("no ack", "not acknowledged"),
    ("delivery failed", "delivery failed"),
    ("channel access failure", "air busy"),
    ("buffer full", "coordinator full"),
    ("table full", "coordinator full"),
    ("mem error", "coordinator full"),
    ("no resources", "coordinator full"),
    ("transaction overflow", "coordinator full"),
)
_HEAD, _TAIL = 400, 400
_WRITER_LONGEST = 40


def _count(value: Any) -> int | None:
    """A whole number, zero or more and small enough to be stored
    (rule STOR-07), or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return int(value) if 0 <= value <= COUNT_HIGHEST else None


def _moment_ok(value: Any) -> bool:
    return _count(value) is not None and MOMENT_LOWEST <= value <= MOMENT_HIGHEST


def _digits(value: Any) -> bool:
    """Whether a stored key is a plain number."""
    return isinstance(value, str) and value.isascii() and value.isdigit() and len(value) < 12


def failure_reason(message: str) -> str:
    """Why a command failed, in a word or two."""
    tail = message[-_TAIL:].lower().replace("_", " ")
    return next((said for sign, said in _REASONS if sign in tail), "other")


def read_line(message: str) -> dict[str, Any] | None:
    """What one line of Zigbee2MQTT's log counts as, or None.

    `add` is the counts it adds; `name` or `address` the device it is
    about; `event` the reason, for a line kept as an event.
    """
    head = message[:_HEAD]
    writer = _WRITER.match(head)
    body = head[writer.end():] if writer else head
    if body.startswith("Publish '"):
        found = _PUBLISH.match(body)
        if found is None:
            return None
        kind = "commands_failed" if found.group(1) == "set" else "reads_failed"
        return {"add": {kind: 1}, "name": found.group(2), "event": failure_reason(message)}
    if body.startswith("Received network/route error"):
        found = _ROUTE.search(body)
        if found is None:
            return None
        return {
            "add": {_ROUTE_FIELDS.get(found.group(1), "route_failed_other"): 1},
            "address": int(found.group(2)[:10], 0),
        }
    if body.startswith("["):
        found = _COUNTERS.match(message[writer.end():] if writer else message)
        if found is None:
            return None
        values = [int(value) for value in found.group(2).split(",") if value]
        places, least = (_NCP_FIELDS, _NCP_LEAST) if found.group(1) == "NCP" else (_ASH_FIELDS, _ASH_LEAST)
        if len(values) < least or max(values) > COUNT_HIGHEST:
            return None
        added: dict[str, int] = {}
        for place, field in places.items():
            added[field] = added.get(field, 0) + values[place]
        return {"add": added}
    if body.startswith("Failed to ping '"):
        found = _PING.match(body)
        if found is None:
            return None
        if found.group(2) != found.group(3):
            return {"add": {"pings_failed": 1}, "name": found.group(1)}
        return {
            "add": {"pings_failed": 1, "not_answering": 1},
            "name": found.group(1), "event": "did not answer",
        }
    if body.startswith(_LOST):
        return {"add": {"coordinator_lost": 1}, "who": THE_COORDINATOR, "event": "was lost"}
    if body.startswith(_BUSY):
        return {"add": {"coordinator_busy": 1}, "who": THE_COORDINATOR}
    if body.startswith(_BROKE):
        return {"add": {"coordinator_errors": 1}, "who": THE_COORDINATOR, "event": "failed"}
    if body.startswith("An ID conflict"):
        found = _CONFLICT.match(body)
        if found is None:
            return None
        return {"add": {"address_conflicts": 1}, "address": int(found.group(1)[:10], 0), "event": "shared an address"}
    for pattern, why in _REFUSED:
        found = pattern.match(body)
        if found is not None:
            return {"add": {"commands_refused": 1}, "name": found.group(1), "event": why}
    found = _UPDATE.match(body)
    if found is not None:
        return {"add": {"updates_failed": 1}, "name": found.group(1), "event": "could not be updated"}
    for pattern, field, event in (
        (_RECONNECT, "reads_after_reconnect_failed", None),
        (_CONFIGURE, "setup_failed", "could not be set up"),
        (_SET_UP, "set_up", "was set up"),
        (_TIME, "time_not_given", None),
        (_LEFT, "left_the_network", "left the network"),
        (_INTERVIEW, "interviews_failed", "could not be paired"),
    ):
        found = pattern.match(body)
        if found is not None:
            return {"add": {field: 1}, "name": found.group(1), **({"event": event} if event else {})}
    return None


def line_writer(message: str) -> str:
    """The part of Zigbee2MQTT that wrote a line, never its words."""
    writer = _WRITER.match(message[:_HEAD])
    return (writer.group(1) + writer.group(2))[:_WRITER_LONGEST] if writer else "z2m"


# ---------------------------------------------------------- the store


def _clean_fields(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    return {
        number: count for number, count in value.items()
        if _digits(number) and int(number) < len(FIELDS)
        and isinstance(count, int) and _count(count)
    }


def _day_ok(day: Any) -> bool:
    if not isinstance(day, str):
        return False
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def _clean_days(raw: Any, good: Callable[[Any], bool]) -> dict[str, dict[str, Any]]:
    found = {}
    for address, days in list(raw.items())[:NETWORK_STUDY_DEVICES] if isinstance(raw, dict) else ():
        if isinstance(address, str) and isinstance(days, dict):
            kept = {day: row for day, row in days.items() if _day_ok(day) and good(row)}
            if kept:
                found[address] = kept
    return found


def _whole_ok(value: Any) -> bool:
    return isinstance(value, int) and _count(value) is not None


def clean_by_hour(raw: Any) -> dict[str, dict[str, Any]]:
    """Each device's messages by the hour, read with care (rule STOR-07)."""
    return _clean_days(raw, lambda row: isinstance(row, list) and len(row) == 24 and all(_whole_ok(each) for each in row))


def clean_needless(raw: Any) -> dict[str, dict[str, Any]]:
    """Each device's needless commands by the day, read as the above is."""
    return _clean_days(raw, _whole_ok)


def _since(devices: dict[str, dict[str, Any]], first: str) -> dict[str, dict[str, Any]]:
    """The days from this one on, and the devices that have any."""
    found = {address: {day: row for day, row in days.items() if day >= first} for address, days in devices.items()}
    return {address: days for address, days in found.items() if days}


def _clean_network(raw: Any) -> dict[str, Any]:
    part = raw if isinstance(raw, dict) else {}
    hours = part.get("hours") if isinstance(part.get("hours"), dict) else {}
    days = part.get("days") if isinstance(part.get("days"), dict) else {}
    events = part.get("events") if isinstance(part.get("events"), list) else []
    other = part.get("other") if isinstance(part.get("other"), dict) else {}
    paths = part.get("paths") if isinstance(part.get("paths"), dict) else {}
    clean_days: dict[str, dict[str, dict[str, int]]] = {}
    for day, devices in days.items():
        if _day_ok(day) and isinstance(devices, dict):
            kept = {
                device: fields for device, row in list(devices.items())[:NETWORK_STUDY_DEVICES]
                if isinstance(device, str) and (fields := _clean_fields(row))
            }
            if kept:
                clean_days[day] = kept
    return {
        "since": part.get("since") if _moment_ok(part.get("since")) else None,
        # Since when the counts from FULLER_FROM on are kept.
        "fuller": part.get("fuller") if _moment_ok(part.get("fuller")) else None,
        "by_hour": clean_by_hour(part.get("by_hour")),
        "needless": clean_needless(part.get("needless")),
        "hours": {
            hour: fields for hour, row in hours.items()
            if _digits(hour) and _moment_ok(int(hour)) and (fields := _clean_fields(row))
        },
        "days": clean_days,
        "events": [
            row for row in events
            if isinstance(row, list) and len(row) == 4 and _moment_ok(row[0])
            and all(isinstance(each, str) for each in row[1:])
        ][-NETWORK_STUDY_EVENTS:],
        "other": {
            kind: count for kind, count in list(other.items())[:NETWORK_STUDY_KINDS]
            if isinstance(kind, str) and isinstance(count, int) and _count(count)
        },
        # The words of the kinds not known (network_unknown.py).
        "unknown": clean_lines(part.get("unknown"), NETWORK_STUDY_KINDS, _moment_ok),
        **clean_zwave_part(part, _moment_ok),
        "paths": {
            device: [row[0], [str(hop) for hop in row[1]][:16]]
            for device, row in list(paths.items())[:NETWORK_STUDY_DEVICES]
            if isinstance(device, str) and isinstance(row, list) and len(row) == 2
            and _moment_ok(row[0]) and isinstance(row[1], list)
        },
    }


def clean_network_study(raw: Any) -> dict[str, Any]:
    """The stored study, each part read with care (rule STOR-07)."""
    if not isinstance(raw, dict):
        return {}
    return {key: _clean_network(part) for key, part in raw.items() if isinstance(key, str)}


class NetworkStudyMixin:
    """The coordinator's side of the Network Health study."""

    def network_health_on(self) -> bool:
        """Whether what each network says about itself is counted (rule
        STACK-26)."""
        options = getattr(self.entry, "options", None) or {}  # type: ignore[attr-defined]
        return bool(options.get(CONF_MEASURE_NETWORK, DEFAULT_MEASURE_NETWORK))

    def _netstudy_words(self) -> bool:
        """Whether the words of a line not known are kept: they are only
        for the download, so only with Extended Diagnostics on."""
        return extended_on(getattr(self.entry, "options", None) or {})  # type: ignore[attr-defined]

    def _netstudy_state(self) -> dict[str, Any]:
        """What is held for this run only: the subscriptions, the last
        reading of each counter that only rises, and the last save."""
        if "_netstudy_run" not in self.__dict__:
            self._netstudy_run: dict[str, Any] = {
                "unsubs": {}, "starting": {}, "last": {}, "health": {}, "noise": {},
                "unsaved": False, "marked": 0.0, "failed": {}, "routes": {}, "lost": {},
                "errors": {}, "zwave": {}, "speeds": {}, "failures": {}, "names": {},
            }
        return self._netstudy_run

    def _netstudy_record(self) -> dict[str, Any]:
        raw = self.data.get(DATA_NETWORK_STUDY)  # type: ignore[attr-defined]
        if isinstance(raw, dict) and id(raw) == self.__dict__.get("_netstudy_record_checked"):
            return raw
        record = clean_network_study(raw)
        self.data[DATA_NETWORK_STUDY] = record  # type: ignore[attr-defined]
        self._netstudy_record_checked = id(record)
        return record

    def _netstudy_part(self, key: str, now: float) -> dict[str, Any]:
        record = self._netstudy_record()
        part = record.get(key)
        if part is None:
            part = record[key] = _clean_network(None)
        for name in ("since", "fuller"):
            if part[name] is None:
                part[name] = round(now)
        return part  # type: ignore[no-any-return]

    def _netstudy_add(self, key: str, now: float, added: dict[str, int], device: str | None = None) -> None:
        """Add counts to this hour, and to this day's for the device. A
        field ending in _max keeps the highest."""
        added = {field: count for field, count in added.items() if count > 0}
        if not added:
            return
        part = self._netstudy_part(key, now)
        rows = [part["hours"].setdefault(str(int(now // HOUR) * HOUR), {})]
        if device is not None:
            today = part["days"].setdefault(
                dt_util.as_local(dt_util.utc_from_timestamp(now)).date().isoformat(), {}
            )
            if device in today or len(today) < NETWORK_STUDY_DEVICES:
                rows.append(today.setdefault(device, {}))
        for field, count in added.items():
            number = _NUMBER[field]
            for row in rows:
                held = row.get(number, 0)
                row[number] = max(held, count) if field.endswith("_max") else min(held + count, COUNT_HIGHEST)
        self._netstudy_state()["unsaved"] = True

    def _netstudy_event(self, key: str, now: float, what: str, device: str, why: str) -> None:
        events = self._netstudy_part(key, now)["events"]
        events.append([round(now), what, device, why])
        del events[:-NETWORK_STUDY_EVENTS]

    def _netstudy_said(self, key: str, now: float, what: str, device: str) -> bool:
        """Whether the events hold the same of this device from within the
        hour."""
        for at, said, whom, _why in reversed(self._netstudy_part(key, now)["events"]):
            if now - at > HOUR:
                return False
            if said == what and whom == device:
                return True
        return False

    def _netstudy_rise(self, key: str, node: str, fields: dict[str, int]) -> dict[str, int]:
        """How far counters that only rise have come since they were last
        read. The first reading of a run gives nothing; a counter lower
        than before began again from zero."""
        last = self._netstudy_state()["last"]
        before = last.get((key, node))
        last[(key, node)] = fields
        if before is None:
            return {}
        return {
            field: count - before[field] if count >= before[field] else count
            for field, count in fields.items() if field in before
        }

    # ------------------------------------------------------- the minute

    @callback
    def _netstudy_tick(self, now: float) -> None:
        """Listen to each Zigbee2MQTT not yet listened to, read ZHA's and
        Z-Wave's counters from memory, and save now and then."""
        state = self._netstudy_state()
        readers = {
            key: reader for key, reader in (getattr(self, "_bridge_readers", None) or {}).items()
            if is_instance(key) and _read(reader, "base_topic")
        }
        for key, (held, unsubs) in list(state["unsubs"].items()):
            if readers.get(key) is not held:
                self._netstudy_unlisten(key)
        for key, reader in readers.items():
            if key not in state["unsubs"] and key not in state["starting"]:
                state["starting"][key] = asking = object()
                self.hass.async_create_task(  # type: ignore[attr-defined]
                    self._netstudy_listen(key, reader, asking), "device_sentinel network study"
                )
        for name, read in (("ZHA", self._netstudy_read_zha), ("Z-Wave", self._netstudy_read_zwave)):
            try:
                read(now)
                state["failed"].pop(name, None)
            except Exception as err:  # noqa: BLE001 - another integration's objects may move
                state["failed"][name] = f"{type(err).__name__}: {err}"[:200]
                LOGGER.debug("device_sentinel: %s not read for Network Health: %s", name, err)
        if state["unsaved"] and now - state["marked"] >= _SAVE_SECONDS:
            self._netstudy_save(now)

    def _netstudy_save(self, now: float) -> None:
        state = self._netstudy_state()
        state["marked"], state["unsaved"] = now, False
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    # ----------------------------------------------------- Zigbee2MQTT

    async def _netstudy_listen(self, key: str, reader: Any, asking: object) -> None:
        """Subscribe to one Zigbee2MQTT's log and health report."""
        state = self._netstudy_state()
        unsubs: list[Callable[[], None]] = []
        try:
            for topic, heard in (
                (Z2M_TOPIC_LOGGING, self._netstudy_heard_line), (Z2M_TOPIC_HEALTH, self._netstudy_heard_health),
                (Z2M_TOPIC_MAP, self._map_heard),  # type: ignore[attr-defined]
            ):
                unsubs.append(await mqtt.async_subscribe(
                    self.hass, f"{reader.base_topic}/{topic}", self._netstudy_hearing(key, reader, heard)  # type: ignore[attr-defined]
                ))
        except Exception as err:  # noqa: BLE001 - asked again next minute
            LOGGER.debug("device_sentinel: %s not listened to for Network Health: %s", key, err)
            self._netstudy_drop(unsubs)
        else:
            # The choice can be taken off, or the entry unloaded, while
            # the subscriptions are being made.
            if state["starting"].get(key) is asking:
                state["unsubs"][key] = (reader, unsubs)
            else:
                self._netstudy_drop(unsubs)
        finally:
            if state["starting"].get(key) is asking:
                del state["starting"][key]

    def _netstudy_hearing(self, key: str, reader: Any, heard: Any) -> Callable[[Any], None]:
        """A listener for one topic of one Zigbee2MQTT: it never raises."""

        @callback
        def hearing(msg: Any) -> None:
            try:
                heard(key, reader, msg)
            except Exception as err:  # noqa: BLE001 - a message never breaks the reader
                LOGGER.debug("device_sentinel: a Zigbee2MQTT message was not counted: %s", err)

        return hearing

    @staticmethod
    def _netstudy_text(msg: Any) -> str:
        payload = getattr(msg, "payload", "")
        if isinstance(payload, (bytes, bytearray)):
            return bytes(payload).decode("utf-8", "replace")
        return payload if isinstance(payload, str) else ""

    def _netstudy_heard_line(self, key: str, reader: Any, msg: Any) -> None:
        """One line of the log. Nearly all are Zigbee2MQTT saying what it
        published, so those are told apart before anything is parsed."""
        text = self._netstudy_text(msg)
        now = dt_util.utcnow().timestamp()
        if "MQTT publish: topic" in text[:120]:
            self._netstudy_add(key, now, {"log_lines": 1})
            return
        data = json.loads(text)
        message = data.get("message") if isinstance(data, dict) else None
        if not isinstance(message, str):
            return
        level = str(data.get("level") or "")
        added = {"log_lines": 1}
        if level.startswith("warn"):
            added["log_warnings"] = 1
        elif level == "error":
            added["log_errors"] = 1
        found = read_line(message)
        if found is None and level == "error" and _DRIVER.match(message[:_HEAD]):
            found = {"add": {"coordinator_errors": 1}, "who": THE_COORDINATOR, "event": "reported an error"}
        self._netstudy_add(key, now, added)
        if len(added) > 1 and (found is None or found.get("event") == "reported an error") and self._netstudy_words():
            line = without_secrets(message, reader.device_addresses)
            keep_line(self._netstudy_part(key, now)["unknown"], level, line_writer(message), line, now, NETWORK_STUDY_KINDS)
        if found is None:
            if len(added) > 1:
                other = self._netstudy_part(key, now)["other"]
                kind = f"{level} {line_writer(message)}"[:_WRITER_LONGEST + 10]
                if kind in other or len(other) < NETWORK_STUDY_KINDS:
                    other[kind] = other.get(kind, 0) + 1
            return
        counted_at = now
        first = next(iter(found["add"]))
        if first.startswith("route_") and self._netstudy_same_message(key, reader, found, now):
            return
        if first == "coordinator_errors":
            errors = self._netstudy_state()["errors"]
            if 0 <= now - errors.get(key, -math.inf) < COORDINATOR_ERROR_SECONDS:
                return
            errors[key] = now
        if "radio_delivered" in found["add"] or "link_resent" in found["add"]:
            counted_at = now - _COUNTERS_BACK_SECONDS
        if "coordinator_lost" in found["add"]:
            self._netstudy_state()["lost"][key] = now
        device = found.get("who")
        if "name" in found:
            device = reader.address_named(found["name"]) or "not a device"
        elif "address" in found:
            device = reader.address_at(found["address"]) or "not known"
        self._netstudy_add(key, counted_at, found["add"], device)
        if first == "commands_failed" and device is not None and self.response_needless(device):  # type: ignore[attr-defined]
            self._netstudy_needless(key, now, device)
        if "event" in found and device is not None and not (
            first in _ONCE_AN_HOUR and self._netstudy_said(key, now, first, device)
        ):
            self._netstudy_event(key, now, next(reversed(found["add"])), device, found["event"])

    def _netstudy_same_message(self, key: str, reader: Any, found: dict[str, Any], now: float) -> bool:
        """Whether a route error is another try of a message counted a
        moment ago, or belongs to Zigbee2MQTT's own start."""
        came = _read(reader, "started_at")
        if isinstance(came, float) and 0 <= now - came < ROUTE_START_SECONDS:
            return True
        counted = self._netstudy_state()["routes"]
        error = (key, next(iter(found["add"])), found["address"])
        if 0 <= now - counted.get(error, -math.inf) < ROUTE_REPEAT_SECONDS:
            return True
        if len(counted) > 4 * NETWORK_STUDY_DEVICES:
            counted.clear()
        counted[error] = now
        return False

    def netstudy_lost_coordinator(self, key: str, went: float) -> bool:
        """Whether Zigbee2MQTT said, as it stopped at this moment, that it
        had lost its coordinator."""
        lost = self._netstudy_state()["lost"].get(key)
        return lost is not None and abs(went - lost) <= LOST_NEAR_SECONDS

    def netstudy_seen(self, key: str, address: str, field: str) -> None:
        """A device rejoined, or a router went offline, as Zigbee2MQTT
        says it: counted for the hour and the day, and kept by the hour
        for as long as the history (rule STACK-29)."""
        if not self.network_health_on():  # type: ignore[attr-defined]
            return
        now = dt_util.utcnow().timestamp()
        self._netstudy_add(key, now, {field: 1}, address)
        if field == "went_offline":
            self._netstudy_event(key, now, field, address, "went offline")
        self.network_hours_seen(key, now, address, field)  # type: ignore[attr-defined]

    def _netstudy_by_hour(self, key: str, now: float, address: str, messages: int) -> None:
        """Keep a device's messages by the hour: what tells which device is
        behind the messages a coordinator could not deliver."""
        if messages <= 0:
            return
        devices = self._netstudy_part(key, now)["by_hour"]
        if address not in devices and len(devices) >= NETWORK_STUDY_DEVICES:
            return
        at = dt_util.utc_from_timestamp(now)
        row = devices.setdefault(address, {}).setdefault(at.date().isoformat(), [0] * 24)
        row[at.hour] = min(row[at.hour] + messages, COUNT_HIGHEST)
        self._netstudy_state()["unsaved"] = True

    def _netstudy_needless(self, key: str, now: float, address: str) -> None:
        """A command that got no answer and asked for what the device was
        already doing, by the day (rule SIG-30)."""
        devices = self._netstudy_part(key, now)["needless"]
        if address not in devices and len(devices) >= NETWORK_STUDY_DEVICES:
            return
        days = devices.setdefault(address, {})
        day = dt_util.as_local(dt_util.utc_from_timestamp(now)).date().isoformat()
        days[day] = min(days.get(day, 0) + 1, COUNT_HIGHEST)
        self._netstudy_state()["unsaved"] = True

    def needless_days(self, device_ids: list[str]) -> dict[str, int]:
        """Those of these devices by the day, or nothing with Network Health
        off."""
        found: dict[str, int] = {}
        if not self.network_health_on():  # type: ignore[attr-defined]
            return found
        wanted = set(device_ids)
        for key, part in self._netstudy_record().items():
            if not part["needless"]:
                continue
            nodes = self._netstudy_devices(key)
            for address, days in part["needless"].items():
                if nodes.get(address, (None,))[0] in wanted:
                    for day, count in days.items():
                        found[day] = found.get(day, 0) + count
        return found

    def _netstudy_heard_health(self, key: str, reader: Any, msg: Any) -> None:
        """The health report, every ten minutes. Its counts rise from
        Zigbee2MQTT's start, or from the last report where it is set to
        start them again at each. The one kept on the broker is only the
        place to count from."""
        data = json.loads(self._netstudy_text(msg))
        if not isinstance(data, dict):
            return
        now = dt_util.utcnow().timestamp()
        devices = data.get("devices") if isinstance(data.get("devices"), dict) else {}
        # Its time is in thousandths of a second.
        at = data.get("response_time")
        at = at / 1000 if isinstance(at, (int, float)) and abs(at) < 1e14 else None
        process = data.get("process") if isinstance(data.get("process"), dict) else {}
        uptime = _count(process.get("uptime_sec"))
        began = at - uptime if _moment_ok(at) and uptime is not None else None
        fields = {"messages": "device_messages", "leave_count": "device_left", "network_address_changes": "address_changed"}
        counts = {
            address: {name: _count(row.get(said)) or 0 for said, name in fields.items()}
            for address, row in devices.items() if isinstance(address, str) and isinstance(row, dict)
        }
        held = self._netstudy_state()["health"]
        before = held.get(key)
        held[key] = {"began": began, "devices": counts}
        if getattr(msg, "retain", False) or before is None:
            return
        again = (
            began is not None and before["began"] is not None
            and abs(began - before["began"]) > _SAME_START_SECONDS
        )
        queue = _count((data.get("mqtt") or {}).get("queued")) if isinstance(data.get("mqtt"), dict) else None
        memory = process.get("memory_used_mb")
        self._netstudy_add(key, now, {
            "zigbee2mqtt_starts": 1 if again else 0, "mqtt_waiting_max": queue or 0,
            "memory_mb_max": round(memory) if _count(memory) is not None else 0,
        })
        fresh = again or reader.health_starts_again
        for address, row in counts.items():
            last = {} if fresh else before["devices"].get(address, {})
            self._netstudy_add(key, now, {
                name: count - last.get(name, 0) if count >= last.get(name, 0) else count
                for name, count in row.items()
            }, address)
            sent = row["device_messages"]
            rose = sent - last.get("device_messages", 0)
            self._netstudy_by_hour(key, now, address, rose if rose >= 0 else sent)

    # ------------------------------------------------------------- ZHA

    def _netstudy_read_zha(self, now: float) -> None:
        """The coordinator's counters and each device's path, from what
        ZHA holds in memory."""
        gateway = _read(_read(self.hass.data.get("zha"), "gateway_proxy"), "gateway")  # type: ignore[attr-defined]
        app = _read(gateway, "application_controller")
        if app is None:
            return
        groups = _read(_read(app, "state"), "counters")
        # Asked with `in`: zigpy makes a group that is asked for by name.
        self._zha_follow(now)  # type: ignore[attr-defined]
        group = groups["ezsp_counters"] if isinstance(groups, dict) and "ezsp_counters" in groups else None
        if isinstance(group, dict):
            fields: dict[str, int] = {}
            for name, (_place, field) in _EZSP.items():
                value = _count(_read(group[name], "value")) if name in group else None
                if value is not None:
                    fields[field] = value
            self._netstudy_add(STACK_ZHA, now, self._netstudy_rise(STACK_ZHA, "", fields))
        addresses: dict[int, str] = {}
        held = _listed(_read(app, "devices"))
        for device in held:
            short = _count(_plain_int(_read(device, "nwk")))
            if short is not None:
                addresses[short] = str(_read(device, "ieee"))
        for device in held:
            relays = _read(device, "relays")
            if relays is None:
                continue
            path = [addresses.get(_plain_int(each) if _plain_int(each) is not None else -1, "not known") for each in relays]
            self._netstudy_path(STACK_ZHA, now, str(_read(device, "ieee")), path)
        self._paths_read_zha(app, now)  # type: ignore[attr-defined]

    def _netstudy_path(self, key: str, now: float, device: str, path: list[str]) -> None:
        """The routers a device's messages pass through, and each change."""
        paths = self._netstudy_part(key, now)["paths"]
        held = paths.get(device)
        if held is not None and held[1] == path[:16]:
            return
        if held is None and len(paths) >= NETWORK_STUDY_DEVICES:
            return
        paths[device] = [round(now), path[:16]]
        self._netstudy_state()["unsaved"] = True
        if held is not None:
            self._netstudy_add(key, now, {"path_changed": 1}, device)

    # ---------------------------------------------------------- Z-Wave

    def _netstudy_read_zwave(self, now: float) -> None:
        """Each device's and the controller's counters, and the route last
        used, from what Z-Wave JS sends Home Assistant."""
        heard: set[Any] = set()
        for entry, tag in entry_tags(live_entries(self.hass, STACK_ZWAVE)):  # type: ignore[attr-defined]
            key = tagged(tag, STACK_ZWAVE)
            controller = _read(_read(_read(_read(entry, "runtime_data"), "client"), "driver"), "controller")
            if controller is None:
                continue
            heard |= self._zwave_follow(key, controller, now)  # type: ignore[attr-defined]
            stats = _read(controller, "statistics")
            self._netstudy_add(key, now, self._netstudy_rise(key, "controller", _whole_fields(stats, _ZWAVE_CONTROLLER)))
            self._netstudy_noise(key, now, _read(stats, "background_rssi"))
            for node in _listed(_read(controller, "nodes")):
                if _read(node, "is_controller_node"):
                    continue
                name = str(_plain(_read(node, "node_id")))
                stats = _read(node, "statistics")
                fields = _whole_fields(stats, _ZWAVE_NODE)
                rise = self._netstudy_rise(key, name, fields)
                if any(rise.values()):
                    # The time of its last command, kept where one was sent.
                    rise["round_trip_ms_max"] = _count(_read(stats, "rtt")) or 0
                self._netstudy_add(key, now, rise, name)
                route = _read(_read(stats, "lwr"), "data")
                hops = route.get("repeaters") if isinstance(route, dict) else None
                if isinstance(hops, (list, tuple)):
                    self._netstudy_path(key, now, name, [str(_plain(hop)) for hop in hops])
                    self._paths_read_zwave(key, name, read_node_dead(node), route, now)  # type: ignore[attr-defined]
                    self._zwave_route(key, name, route, fields.get("commands_sent"), now)  # type: ignore[attr-defined]
        # A network that went, or whose library made new objects.
        self._zwave_unhear(heard)  # type: ignore[attr-defined]

    def _netstudy_noise(self, key: str, now: float, noise: Any) -> None:
        """One reading of the noise on each channel, counted once: Z-Wave
        JS gives the time of each."""
        at = _plain(_read(noise, "timestamp"))
        seen = self._netstudy_state()["noise"]
        if at is None or seen.get(key) == at:
            return
        seen[key] = at
        fields = {}
        for channel in range(4):
            heard = _plain(_read(_read(noise, f"channel_{channel}"), "average"))
            if isinstance(heard, (int, float)) and not isinstance(heard, bool) and NOISE_FLOOR < heard < 0:
                above = round(heard) - NOISE_FLOOR
                fields[f"noise_channel_{channel}"] = above
                fields[f"noise_channel_{channel}_max"] = above
        if fields:
            self._netstudy_add(key, now, {"noise_readings": 1, **fields})

    # -------------------------------------------------------- stopping

    def _netstudy_drop(self, unsubs: list[Callable[[], None]]) -> None:
        for unsub in unsubs:
            try:
                unsub()
            except Exception as err:  # noqa: BLE001 - never raise on teardown
                LOGGER.debug("device_sentinel: a Network Health listener was already gone: %s", err)

    def _netstudy_unlisten(self, key: str) -> None:
        state = self._netstudy_state()
        _reader, unsubs = state["unsubs"].pop(key, (None, []))
        self._netstudy_drop(unsubs)
        state["health"].pop(key, None)

    @callback
    def _netstudy_clear(self) -> None:
        """Stop listening. The counts stay until the midnight fold."""
        state = self._netstudy_state()
        state["starting"].clear()
        for key in list(state["unsubs"]):
            self._netstudy_unlisten(key)
        self._zwave_unhear(set())  # type: ignore[attr-defined]
        state["last"].clear()
        state["health"].clear()
        self._paths_clear()  # type: ignore[attr-defined]
        if state["unsaved"]:
            self._netstudy_save(dt_util.utcnow().timestamp())

    @callback
    def netstudy_follow_setting(self, now: float) -> None:
        """The choice changed: listen, or stop, at once."""
        try:
            if self.network_health_on():  # type: ignore[attr-defined]
                self._netstudy_tick(now)
            else:
                self._netstudy_clear()
        except Exception as err:  # noqa: BLE001 - the options still apply
            LOGGER.debug("device_sentinel: Network Health did not take the new choice: %s", err)

    @callback
    def netstudy_begin(self) -> None:
        """Listen as soon as the readers are there, not at the first
        minute after a start."""
        if self.network_health_on():  # type: ignore[attr-defined]
            self.netstudy_follow_setting(dt_util.utcnow().timestamp())

    def netstudy_fold(self) -> None:
        """Fourteen days by the hour, and nothing once the choice is taken
        off."""
        if not self.network_health_on():  # type: ignore[attr-defined]
            dropped = [self.data.pop(name, None) for name in (DATA_NETWORK_STUDY, DATA_NETWORK_DAYS, DATA_NETWORK_HOURS, DATA_NETWORK_PATHS)]  # type: ignore[attr-defined]
            if any(part is not None for part in dropped):
                self._mark_cold_dirty()  # type: ignore[attr-defined]
            return
        # Before the oldest hours go, each finished day is added up, and
        # what the bad spells are told from is kept by the hour.
        self.network_days_fold()  # type: ignore[attr-defined]
        self.network_hours_fold()  # type: ignore[attr-defined]
        now = dt_util.utcnow()
        oldest = now.timestamp() - NETWORK_STUDY_DAYS * 24 * HOUR
        first = dt_util.as_local(now).date().toordinal() - (NETWORK_STUDY_DAYS - 1)
        words = self._netstudy_words()
        for part in self._netstudy_record().values():
            part["hours"] = {hour: row for hour, row in part["hours"].items() if int(hour) >= oldest}
            part["days"] = {
                day: rows for day, rows in part["days"].items()
                if datetime.strptime(day, "%Y-%m-%d").date().toordinal() >= first
            }
            part["events"] = [row for row in part["events"] if row[0] >= oldest]
            kept_from = dt_util.utc_from_timestamp(oldest).date().isoformat()
            part["by_hour"] = _since(part["by_hour"], kept_from)
            # As old as the chart they are drawn on.
            part["needless"] = _since(part["needless"], (dt_util.as_local(now).date() - timedelta(days=int(self.retention_days))).isoformat())  # type: ignore[attr-defined]
            part["unknown"] = [row for row in part["unknown"] if row[6] >= oldest] if words else []
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    # ---------------------------------------------------- the download

    def netstudy_download(self) -> dict[str, Any]:
        """The study for the diagnostics download (rule STACK-26)."""
        state = self._netstudy_state()
        found: dict[str, Any] = {}
        record = self._netstudy_record()
        names = bool((self.entry.options or {}).get(CONF_SHARE_NAMES, DEFAULT_SHARE_NAMES))  # type: ignore[attr-defined]
        # A network can have paths before it has a count.
        for key in sorted({*record, *self._paths_record()}):  # type: ignore[attr-defined]
            part = record.get(key) or _clean_network(None)
            devices = self._netstudy_devices(key)

            def shown(node: str, devices: dict[str, tuple[str, str]] = devices) -> dict[str, Any]:
                device_id, name = devices.get(node, (None, None))
                if device_id is None:
                    # An address says nothing without its device, and is
                    # never written to the download.
                    return {"device_id": None, "name": node if node in NOT_DEVICES else "a device no longer here"}
                return {"device_id": device_id, "name": name}

            by_device: dict[str, dict[str, Any]] = {}
            for day in sorted(part["days"]):
                for node, row in part["days"][day].items():
                    by_device.setdefault(node, {**shown(node), "days": {}})["days"][day] = _named(row)
            for node, (since, path) in part["paths"].items():
                by_device.setdefault(node, {**shown(node), "days": {}}).update({
                    "path": [shown(hop)["name"] for hop in path],
                    "path_since": dt_util.utc_from_timestamp(since).isoformat(),
                })
            found[key] = {
                "since": dt_util.utc_from_timestamp(part["since"]).isoformat() if part["since"] is not None else None,
                "listening": key in state["unsubs"] if is_instance(key) else None,
                # At "warning" its log holds no counters and no routes.
                "log_level": _read(state["unsubs"].get(key, (None, None))[0], "log_level"),
                "hours": {
                    dt_util.utc_from_timestamp(int(hour)).isoformat(): _named(part["hours"][hour])
                    for hour in sorted(part["hours"], key=int)
                },
                "devices": list(by_device.values()),
                # A device's messages in each hour of a UTC day.
                "messages_by_hour": [
                    {**shown(node), "days": {day: list(row) for day, row in sorted(days.items())}}
                    for node, days in part["by_hour"].items()
                ],
                "needless_commands": [{**shown(node), "days": dict(sorted(days.items()))} for node, days in part["needless"].items()],
                "events": [
                    {"at": dt_util.utc_from_timestamp(at).isoformat(), "what": what, **shown(node), "why": why}
                    for at, what, node, why in part["events"]
                ],
                "days": {day: _named(row) for day, row in sorted(self._network_days_record().get(key, {}).items())},  # type: ignore[attr-defined]
                "kept_hours": self.network_hours_download(key, shown),  # type: ignore[attr-defined]
                "other_lines": dict(part["other"]),
                "unknown_lines": [
                    {"level": level, "from": writer, "said": line_said(line, lambda node: str(shown(node)["name"]), names),
                     "devices": [shown(node) for node in devices_in(line)], "times": times,
                     "first": dt_util.utc_from_timestamp(first).isoformat(), "last": dt_util.utc_from_timestamp(last).isoformat()}
                    for level, writer, _kind, line, times, first, last in part["unknown"]
                ],
                **self._zwave_download(key, part, shown),  # type: ignore[attr-defined]
                "paths": self.paths_download(key, shown),  # type: ignore[attr-defined]
            }
        return {"networks": found, **({"unreadable": dict(state["failed"])} if state["failed"] else {})}

    def _netstudy_devices(self, key: str) -> dict[str, tuple[str, str]]:
        """Each address or node of a network, with its device."""
        registry = dr.async_get(self.hass)  # type: ignore[attr-defined]
        found: dict[str, tuple[str, str]] = {}
        if key.startswith(STACK_ZWAVE):
            for entry, tag in entry_tags(live_entries(self.hass, STACK_ZWAVE)):  # type: ignore[attr-defined]
                if tagged(tag, STACK_ZWAVE) != key:
                    continue
                for node, device_id in node_devices(self.hass, entry, STACK_ZWAVE).items():  # type: ignore[attr-defined]
                    device = registry.async_get(device_id)
                    if device is not None:
                        found[node] = (device_id, str(device.name_by_user or device.name))
            return found
        domain = STACK_ZHA if key == STACK_ZHA else "mqtt"
        for entry in live_entries(self.hass, domain):  # type: ignore[attr-defined]
            for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
                for held, parts in identifier_values(device):
                    address = parts[0] if parts and isinstance(parts[0], str) else None
                    if held != domain or address is None:
                        continue
                    if domain == "mqtt":
                        if not address.startswith(Z2M_IDENTIFIER_MARK):
                            continue
                        address = address[len(Z2M_IDENTIFIER_MARK):]
                    found[address] = (device.id, str(device.name_by_user or device.name))
        return found


def _plain_int(value: Any) -> int | None:
    """A library's own kind of whole number as a plain one."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return int(value)


def _whole_fields(stats: Any, names: dict[str, str]) -> dict[str, int]:
    found = {}
    for said, field in names.items():
        value = _count(_read(stats, said)) if stats is not None else None
        if value is not None:
            found[field] = value
    return found


def _named(row: dict[str, int]) -> dict[str, int]:
    return {FIELDS[int(number)]: row[number] for number in sorted(row, key=int)}
