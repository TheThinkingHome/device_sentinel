# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/response_networks.py, Version: 0.31.12 (2026-12-16)

"""What differs from one network to the next in following a command
(rules SIG-27, SIG-28).

Every listed integration writes an entity's state from the device's own
answer, with the exceptions read here: three Z-Wave commands whose state
Home Assistant writes at the moment it sends them, a Matter lock shown
moving the moment it is sent, and Z-Wave devices that sleep and hold a
command until they wake. Tasmota's commands are
heard leaving Home Assistant on MQTT, as Zigbee2MQTT's are, so its
topics are worked out here from what each device announces.

A device that has commands but is not timed is explained on its page:
an integration not proven yet, or one never built, invites the reader to
help; a cloud or a polled one cannot be timed, since a slow answer
could be the cloud's or the timer's.
"""

from __future__ import annotations

import re
from typing import Any

from .const import (
    RESPONSE_NETWORKS,
    RESPONSE_NOTE_CLOUD,
    RESPONSE_NOTE_NOT_BUILT,
    RESPONSE_NOTE_NOT_PROVEN,
    RESPONSE_NOTE_POLLED,
    RESPONSE_PROVEN,
)

ZWAVE = "zwave_js"
TASMOTA = "tasmota"
# Z-Wave's Barrier Operator command class: its signalling switches are
# written as soon as they are sent.
_BARRIER_CLASS = "102"
# Z-Wave's Multilevel Switch command class: a fan on it turned on with
# no speed is set to its previous speed and written at once.
_MULTILEVEL_CLASS = "38"
# The keys that ask a fan for a speed.
_SPEED_KEYS = frozenset({"percentage", "preset_mode"})
# Z-Wave's Window Covering command class. A cover on it, or on the
# Multilevel Switch class, is shown opening or closing once its
# controller takes the command, before the cover answers.
_WINDOW_COVERING_CLASS = "106"
# The cover commands that move it to a position. Tilt is written only
# when the cover reports it, and a barrier only when it reports moving.
_COVER_TRAVEL = frozenset({"open_cover", "close_cover", "set_cover_position", "toggle"})
MATTER = "matter"
# The keys that ask a light for a brightness. A Z-Wave light asked to
# turn on without one is set to its previous value and written at once.
_BRIGHTNESS_KEYS = frozenset({"brightness", "brightness_pct", "brightness_step", "brightness_step_pct"})
# What a lock shows while it moves.
_LOCK_MOVING = frozenset({"locking", "unlocking", "opening"})
# What Z-Wave's node status sensor reads for a device that sleeps
# between wake-ups.
_SLEEPING = frozenset({"asleep", "awake"})
# Tasmota's power command for one relay: POWER, POWER1, POWER2.
_POWER = re.compile(r"^power(\d{0,2})$", re.IGNORECASE)
_HEX12 = re.compile(r"^[0-9a-f]{12}$")
# The longest command name heard on a Tasmota topic.
_COMMAND_LONGEST = 32


def at_once(platform: str, domain: str, service: str, data: Any, unique_id: str, current: str | None) -> bool:
    """Whether Home Assistant writes the state the moment it sends the
    command, so the state says nothing of the device (rule SIG-27).

    Only Z-Wave does: a light turned on with no brightness asked, or a
    fan with no speed asked, is set to its previous value and written
    at once, a barrier's signalling switch is written at once, and a
    cover sent to open, close or a position is shown opening or closing
    as soon as its controller takes the command.
    """
    if platform != ZWAVE:
        return False
    if domain == "light":
        asks = data if isinstance(data, dict) else {}
        turning_on = service == "turn_on" or (service == "toggle" and current != "on")
        return turning_on and not (_BRIGHTNESS_KEYS & set(asks))
    value_id = str(unique_id or "").split(".", 1)[-1]
    parts = value_id.split("-")
    if domain == "fan":
        asks = data if isinstance(data, dict) else {}
        turning_on = service == "turn_on" or (service == "toggle" and current != "on")
        return (
            turning_on and not (_SPEED_KEYS & set(asks))
            and len(parts) > 1 and parts[1] == _MULTILEVEL_CLASS
        )
    if domain == "switch":
        return len(parts) > 1 and parts[1] == _BARRIER_CLASS
    if domain == "cover":
        return (
            service in _COVER_TRAVEL
            and len(parts) > 1 and parts[1] in (_MULTILEVEL_CLASS, _WINDOW_COVERING_CLASS)
        )
    return False


def device_answer(platform: str, domain: str, want: dict[str, Any] | None) -> dict[str, Any] | None:
    """The want with any state Home Assistant writes itself taken out,
    so only the device's own report answers it (rule SIG-27).

    A Matter lock is shown locking, unlocking or opening the moment the
    command is sent; the lock answers with locked, unlocked or open.
    """
    if want is None or platform != MATTER or domain != "lock" or not want.get("states"):
        return want
    final = [state for state in want["states"] if state not in _LOCK_MOVING]
    return {**want, "states": final} if final else None


def zwave_sleeps(status: str | None) -> bool:
    """Whether the node status says the device sleeps between wake-ups
    and holds a command until it wakes (rule SIG-27)."""
    return status in _SLEEPING


def mac_key(value: Any) -> str | None:
    """A MAC address as twelve lowercase hex digits, or None."""
    if not isinstance(value, str):
        return None
    key = re.sub(r"[^0-9A-Fa-f]", "", value).lower()
    return key if _HEX12.match(key) else None


def tasmota_command_base(config: Any) -> str | None:
    """The topic a Tasmota device takes its commands on, ending in a
    slash, from what it announces; None when it cannot be worked out.

    The full topic is a pattern: %prefix%, %topic%, %hostname% and %id%
    (the last six digits of the MAC) are filled in, as Tasmota does.
    """
    if not isinstance(config, dict):
        return None
    full, topic, prefixes = config.get("ft"), config.get("t"), config.get("tp")
    if not isinstance(full, str) or not isinstance(topic, str) or not topic:
        return None
    if not isinstance(prefixes, list) or not prefixes or not isinstance(prefixes[0], str) or not prefixes[0]:
        return None
    mac = mac_key(config.get("mac"))
    hostname = config.get("hn") if isinstance(config.get("hn"), str) else ""
    base = (
        full.replace("%prefix%", prefixes[0])
        .replace("%topic%", topic)
        .replace("%hostname%", hostname)
        .replace("%id%", (mac or "")[-6:].upper())
    )
    while "//" in base:
        base = base.replace("//", "/")
    if not base.endswith("/"):
        base += "/"
    # A pattern Tasmota did not fill, or a wildcard, is never subscribed.
    if "%" in base or "+" in base or "#" in base or base == "/":
        return None
    return base


def tasmota_command(topic: str, base: str) -> str | None:
    """The command a topic under `base` carries, or None."""
    if not topic.startswith(base):
        return None
    command = topic[len(base):]
    if not command or "/" in command or len(command) > _COMMAND_LONGEST:
        return None
    return command


def tasmota_relay(command: str) -> int | None:
    """The relay a power command names, counted from 0; None for any
    other command. A bare POWER is the first relay."""
    match = _POWER.match(command)
    if match is None:
        return None
    number = int(match.group(1) or 1)
    return number - 1 if number >= 1 else None


def tasmota_entity_relay(unique_id: str) -> int | None:
    """The relay an entity of a Tasmota device drives, from its unique id
    (`<mac>_switch_relay_0`), or None."""
    match = re.search(r"_relay_(\d{1,2})$", str(unique_id or ""))
    return int(match.group(1)) if match else None


def note_kind(platform: str | None, iot_class: str | None, *, zigbee2mqtt: bool = True) -> str | None:
    """Why a device with commands is not timed, or None when it is
    (rule SIG-28).

    `zigbee2mqtt` says whether an MQTT device belongs to a Zigbee2MQTT
    bridge: any other MQTT device is not built.
    """
    if not platform:
        return None
    if platform in RESPONSE_PROVEN and (platform != "mqtt" or zigbee2mqtt):
        return None
    if platform in RESPONSE_NETWORKS and platform != "mqtt":
        return RESPONSE_NOTE_NOT_PROVEN
    iot = str(iot_class or "")
    if iot.startswith("cloud"):
        return RESPONSE_NOTE_CLOUD
    if iot == "local_polling":
        return RESPONSE_NOTE_POLLED
    return RESPONSE_NOTE_NOT_BUILT
