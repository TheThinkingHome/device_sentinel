# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: settings_heal.py, Version: 0.33.14 (2026-12-31)

"""Settings put right at each start (rule STOR-25).

Device Sentinel's settings live in Home Assistant's own file of
integrations, which a person can edit by hand. A list typed as text, a
number typed in quotes or a switch typed as a word is a form no Device
Sentinel release ever writes, and each reader once had to guess at it:
push targets saved as text were read one letter at a time, and an
excluded device saved as text was not excluded at all.

At each start every setting is checked against the form Device Sentinel
writes it in, and only a value in a form it never writes is changed:

- a list saved as text becomes a list of that one entry, and entries in
  a list that are not names, or are empty, are dropped;
- a number or a switch saved as text is read as one where it can be,
  and otherwise removed, so its default applies;
- text saved as anything else is removed, so its default applies.

- a number outside the range its settings screen allows is brought to
  the nearest end of that range: a hand-typed 1e308 days of history once
  stopped Device Sentinel starting, since no reader checks the range.

A value in the right form and within range is never changed. A setting this release does
not know is left as it is. Nothing is written when nothing is wrong, so
a second start writes nothing. Before anything is written, the settings
as found are copied to trim_backups.
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Mapping
from typing import Any

from homeassistant.util import dt as dt_util

from .const import (
    CONF_BADDAY_BASELINE_DAYS,
    CONF_BADDAY_DROP_LQI,
    CONF_BADDAY_DROP_RSSI,
    CONF_BADDAY_SENSITIVITY,
    CONF_BATTERY_DAYS,
    CONF_BATTERY_MUTED_DEVICES,
    CONF_BATTERY_MUTED_INTEGRATIONS,
    CONF_BATTERY_MUTED_LABELS,
    CONF_BRIEF_TARGETS,
    CONF_CACHED_ADDED,
    CONF_CACHED_INTEGRATIONS,
    CONF_CACHED_REMOVED,
    CONF_COALESCE_MINUTES,
    CONF_DASHBOARD_MODE,
    CONF_HOUSE_NAME,
    CONF_EXCLUDED_DEVICES,
    CONF_EXCLUDED_INTEGRATIONS,
    CONF_FREEZE_DELTA_HIGH,
    CONF_FREEZE_DELTA_LOW,
    CONF_FREEZE_MUTED_DEVICES,
    CONF_FREEZE_MUTED_INTEGRATIONS,
    CONF_FREEZE_MUTED_LABELS,
    CONF_HIGH_PRIORITY_TARGETS,
    CONF_KEEP_CONFIG_ON_REMOVAL,
    CONF_LOW_THRESHOLD,
    CONF_LOW_THRESHOLD_ALKALINE,
    CONF_LOW_THRESHOLD_LITHIUM,
    CONF_LOW_THRESHOLD_RECHARGEABLE,
    CONF_MAINTENANCE_MINUTES,
    CONF_MUTED_DEVICES,
    CONF_MUTED_INTEGRATIONS,
    CONF_MUTED_LABELS,
    CONF_NORMAL_PRIORITY_TARGETS,
    CONF_PERSISTENT_ENABLED,
    CONF_QUIET_ENABLED,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_REMINDER_MODE,
    CONF_REMINDER_TIME,
    CONF_REPEAT_FLOOR,
    CONF_REPORT_LINKS,
    CONF_RETENTION_DAYS,
    CONF_SHARE_NAMES,
    CONF_WHATS_NEW,
    CONF_MEASURE_NETWORK,
    CONF_MEASURE_RESPONSE,
    CONF_SHORT_DROP_ALERT,
    CONF_SHORT_DROP_LIMIT,
    CONF_SIGNAL_MUTED_DEVICES,
    CONF_SIGNAL_MUTED_INTEGRATIONS,
    CONF_SIGNAL_MUTED_LABELS,
    CONF_EXTENDED_DIAGNOSTICS,
    CONF_STUDY_HARDWARE,
    CONF_TRIM_DEVICES,
    CONF_TRIM_INTEGRATIONS,
    CONF_UNAVAILABLE_MUTED_DEVICES,
    CONF_UNAVAILABLE_MUTED_LABELS,
    CONF_WIFI_CONFIRM_SECONDS,
    CONF_WIFI_NETWORKS,
    CONF_INTERNET_SENSORS,
    CONF_INTERNET_WHEN,
)

LIST = "list"
NUMBER = "number"
SWITCH = "switch"
TEXT = "text"

# Every setting and the form Device Sentinel writes it in. A test holds
# this to every setting the settings screens and the dashboard write.
SETTING_FORMS: dict[str, str] = {
    CONF_MUTED_DEVICES: LIST,
    CONF_MUTED_INTEGRATIONS: LIST,
    CONF_MUTED_LABELS: LIST,
    CONF_FREEZE_MUTED_DEVICES: LIST,
    CONF_FREEZE_MUTED_INTEGRATIONS: LIST,
    CONF_FREEZE_MUTED_LABELS: LIST,
    CONF_UNAVAILABLE_MUTED_DEVICES: LIST,
    CONF_UNAVAILABLE_MUTED_LABELS: LIST,
    CONF_BATTERY_MUTED_DEVICES: LIST,
    CONF_BATTERY_MUTED_INTEGRATIONS: LIST,
    CONF_BATTERY_MUTED_LABELS: LIST,
    CONF_SIGNAL_MUTED_DEVICES: LIST,
    CONF_SIGNAL_MUTED_INTEGRATIONS: LIST,
    CONF_SIGNAL_MUTED_LABELS: LIST,
    CONF_EXCLUDED_DEVICES: LIST,
    CONF_EXCLUDED_INTEGRATIONS: LIST,
    CONF_HIGH_PRIORITY_TARGETS: LIST,
    CONF_NORMAL_PRIORITY_TARGETS: LIST,
    CONF_BRIEF_TARGETS: LIST,
    CONF_CACHED_INTEGRATIONS: LIST,
    CONF_CACHED_ADDED: LIST,
    CONF_CACHED_REMOVED: LIST,
    CONF_TRIM_DEVICES: LIST,
    CONF_TRIM_INTEGRATIONS: LIST,
    CONF_WIFI_NETWORKS: LIST,
    CONF_INTERNET_SENSORS: LIST,
    CONF_STUDY_HARDWARE: LIST,
    CONF_EXTENDED_DIAGNOSTICS: SWITCH,
    CONF_BADDAY_BASELINE_DAYS: NUMBER,
    CONF_BADDAY_DROP_LQI: NUMBER,
    CONF_BADDAY_DROP_RSSI: NUMBER,
    CONF_BADDAY_SENSITIVITY: NUMBER,
    CONF_BATTERY_DAYS: NUMBER,
    CONF_COALESCE_MINUTES: NUMBER,
    CONF_FREEZE_DELTA_HIGH: NUMBER,
    CONF_FREEZE_DELTA_LOW: NUMBER,
    CONF_LOW_THRESHOLD: NUMBER,
    CONF_LOW_THRESHOLD_ALKALINE: NUMBER,
    CONF_LOW_THRESHOLD_LITHIUM: NUMBER,
    CONF_LOW_THRESHOLD_RECHARGEABLE: NUMBER,
    CONF_MAINTENANCE_MINUTES: NUMBER,
    CONF_REPEAT_FLOOR: NUMBER,
    CONF_RETENTION_DAYS: NUMBER,
    CONF_SHORT_DROP_LIMIT: NUMBER,
    CONF_SHORT_DROP_ALERT: NUMBER,
    CONF_WIFI_CONFIRM_SECONDS: NUMBER,
    CONF_KEEP_CONFIG_ON_REMOVAL: SWITCH,
    CONF_PERSISTENT_ENABLED: SWITCH,
    CONF_QUIET_ENABLED: SWITCH,
    CONF_SHARE_NAMES: SWITCH,
    CONF_WHATS_NEW: SWITCH,
    CONF_MEASURE_RESPONSE: SWITCH,
    CONF_MEASURE_NETWORK: SWITCH,
    CONF_DASHBOARD_MODE: TEXT,
    CONF_INTERNET_WHEN: TEXT,
    CONF_HOUSE_NAME: TEXT,
    CONF_REMINDER_MODE: TEXT,
    CONF_REPORT_LINKS: TEXT,
    CONF_QUIET_START: TEXT,
    CONF_QUIET_END: TEXT,
    CONF_REMINDER_TIME: TEXT,
}

# The range each number's settings screen allows. A test holds this to
# the screens' own limits, but for the Confirmation Delay: a shorter one
# from an earlier release is read as the least (rule UP-12), not repaired.
SETTING_RANGES: dict[str, tuple[float, float]] = {
    CONF_BADDAY_BASELINE_DAYS: (4, 14),
    CONF_BADDAY_DROP_LQI: (10, 60),
    CONF_BADDAY_DROP_RSSI: (3, 15),
    CONF_BADDAY_SENSITIVITY: (2, 8),
    CONF_BATTERY_DAYS: (7, 30),
    CONF_COALESCE_MINUTES: (1, 60),
    CONF_FREEZE_DELTA_HIGH: (4, 12),
    CONF_FREEZE_DELTA_LOW: (1, 8),
    CONF_LOW_THRESHOLD: (1, 99),
    CONF_LOW_THRESHOLD_ALKALINE: (1, 99),
    CONF_LOW_THRESHOLD_LITHIUM: (1, 99),
    CONF_LOW_THRESHOLD_RECHARGEABLE: (1, 99),
    CONF_MAINTENANCE_MINUTES: (5, 60),
    CONF_REPEAT_FLOOR: (1, 4),
    CONF_RETENTION_DAYS: (30, 360),
    CONF_SHORT_DROP_LIMIT: (10, 60),
    CONF_SHORT_DROP_ALERT: (0, 50),
    CONF_WIFI_CONFIRM_SECONDS: (30, 300),
}

_TRUE = {"true", "on", "yes"}
_FALSE = {"false", "off", "no"}

# What is kept as a setting is removed rather than guessed at.
_REMOVE = object()


def _list(value: Any) -> tuple[Any, str | None]:
    if isinstance(value, list) and all(isinstance(item, str) and item for item in value):
        return value, None
    if isinstance(value, str):
        return ([value] if value.strip() else []), "was saved as text and is now a list"
    if isinstance(value, (list, tuple)):
        kept = [item for item in value if isinstance(item, str) and item]
        dropped = len(value) - len(kept)
        if not dropped:
            return kept, None
        return kept, f"held {dropped} entr{'y' if dropped == 1 else 'ies'} that were not names, now removed"
    return [], "could not be read as a list and is now empty"


def _number(value: Any) -> tuple[Any, str | None]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if math.isfinite(value):
            return value, None
        return _REMOVE, "could not be read as a number and now uses its default"
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            number = math.nan
        if math.isfinite(number):
            return (int(number) if number.is_integer() else number), "was saved as text and is now a number"
    return _REMOVE, "could not be read as a number and now uses its default"


def _switch(value: Any) -> tuple[Any, str | None]:
    if isinstance(value, bool):
        return value, None
    if isinstance(value, str) and value.strip().lower() in _TRUE | _FALSE:
        return value.strip().lower() in _TRUE, "was saved as text and is now a switch"
    if isinstance(value, int) and value in (0, 1):
        return bool(value), "was saved as a number and is now a switch"
    return _REMOVE, "could not be read as on or off and now uses its default"


def _text(value: Any) -> tuple[Any, str | None]:
    if isinstance(value, str):
        return value, None
    return _REMOVE, "could not be read as text and now uses its default"


_FORMS = {LIST: _list, NUMBER: _number, SWITCH: _switch, TEXT: _text}


def _in_range(value: float, limits: tuple[float, float]) -> tuple[float, str | None]:
    low, high = limits
    if low <= value <= high:
        return value, None
    edge = low if value < low else high
    edge = int(edge) if float(edge).is_integer() else edge
    return edge, f"was outside {int(low)} to {int(high)} and is now {edge}"


def heal_settings(options: Mapping[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The settings put right, and one line for each one changed, in the
    order they are stored. The settings come back as they were, and no
    line, when nothing is wrong."""
    healed: dict[str, Any] = {}
    changes: list[str] = []
    for key, value in options.items():
        form = SETTING_FORMS.get(key)
        if form is None:
            healed[key] = value
            continue
        fixed, change = _FORMS[form](value)
        if change is not None:
            changes.append(f"{key} {change}")
        if form == NUMBER and fixed is not _REMOVE and key in SETTING_RANGES:
            fixed, ranged = _in_range(fixed, SETTING_RANGES[key])
            if ranged is not None:
                changes.append(f"{key} {ranged}")
        if fixed is not _REMOVE:
            healed[key] = fixed
    return healed, changes


def keep_settings_as_found(directory: str, options: Mapping[str, Any]) -> str:
    """Write the settings as found to trim_backups before they are put
    right. Returns the file's name. Runs in the executor."""
    stamp = dt_util.now().strftime("%Y-%m-%d_%H%M%S")
    name = f"device_sentinel_{stamp}.settings.json"
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(dict(options), handle, indent=2, sort_keys=True, default=repr)
    return name

