# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: study_errors.py, Version: 0.31.3 (2026-12-10)

"""Logged errors, counted and never judged (rule STACK-23).

About one in eight of Home Assistant's polled integrations handle a
failed update the way a tester's Leviton switches do: the integration
logs an error and the device keeps showing its last state. Nothing goes
unavailable, so nothing in Device Sentinel's view changes. The log is
the only place the failure shows.

So, under the Extended Diagnostics choice Logged Errors, every warning
and error Home Assistant logs is counted:

- by integration and hour, with the logger that wrote it and the kind
  of exception it carried;
- by device and hour, when the record names an entity Home Assistant
  knows, as its own "Update for light.barn_lights fails" does.

**Counts only.** The message is never kept: a tester's log carried his
email address inside an error. What is kept is code's own words, the
logger's name and the exception's class, and the house's own ids.

**Cheap where it runs.** A record is caught in whatever thread logged
it, so catching does no more than look for entity ids and append one
small tuple to a queue. The minute tick, in the event loop, drains the
queue and does the lookups. A burst beyond the queue's cap is counted
as uncounted, never held.

**Kept 14 days, across restarts, and kept small.** Each distinct row
is stored once with a short number, and each hour holds only numbers
and counts: 30 kinds of message every hour and 10 devices failing
every hour, for 14 days, store about 140 KB. The counts are marked for saving at most every 15
minutes, and always at a stop. Stopped the moment the choice is
unticked; what was counted is dropped at the next fold.
"""

from __future__ import annotations

import logging
import re
from collections import deque
from collections.abc import Mapping
from typing import Any

from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integrations
from homeassistant.util import dt as dt_util

from .const import (
    DATA_LOGGED_ERRORS,
    ERRORS_KEY,
    LOGGED_ERRORS_DAYS,
    LOGGED_ERRORS_KEYS_PER_HOUR,
    LOGGED_ERRORS_QUEUE_CAP,
    LOGGER,
)

# Where an id could be: a word, a dot, a word, standing alone. The
# domain is checked against the entity domains in the event loop.
_ENTITY_ID = re.compile(r"(?<![\w.])([a-z_]+\.[a-z0-9_]+)(?![\w.])")
# How much of a template or argument is looked at, and how many of
# each, so a record carrying a large payload costs no more than a small
# one.
_SCAN_CHARS = 300
_SCAN_ARGS = 4
_IDS_KEPT = 3
# A logger name keeps its leading parts that are plain identifiers, up
# to this many: a logger named after a host address keeps only its
# code part.
_SOURCE_PARTS = 5
_SOURCE_PART = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ENTITY_DOMAINS = frozenset(p.value for p in Platform) | frozenset({
    "automation", "script", "input_boolean", "input_number", "input_select",
    "input_text", "input_datetime", "input_button", "counter", "timer",
    "group", "schedule", "person", "zone", "device_tracker",
})
_LEVELS = {logging.WARNING: "warning", logging.ERROR: "error", logging.CRITICAL: "critical"}
HOUR = 3600
SEP = "\t"
# How often new counts mark the main file for saving; a stop always
# saves them.
_MARK_SECONDS = 900
# The most distinct rows kept across the 14 days, in each table.
_KEYS_CAP = 2000


def _ids_in(text: Any, found: list[str]) -> None:
    """Add the entity id candidates in a string, up to the cap."""
    if not isinstance(text, str) or len(found) >= _IDS_KEPT:
        return
    for match in _ENTITY_ID.finditer(text[:_SCAN_CHARS]):
        found.append(match.group(1))
        if len(found) >= _IDS_KEPT:
            return


def _candidates(record: logging.LogRecord) -> tuple[str, ...]:
    """The entity ids a record may name, read without formatting it.

    The template is read, then each argument: a string, or an object
    carrying an entity_id, as an Entity does when passed whole.
    """
    found: list[str] = []
    _ids_in(record.msg, found)
    args = record.args
    if isinstance(args, Mapping):
        values: Any = list(args.values())[:_SCAN_ARGS]
    elif isinstance(args, tuple):
        values = args[:_SCAN_ARGS]
    else:
        values = ()
    for value in values:
        if len(found) >= _IDS_KEPT:
            break
        if isinstance(value, str):
            _ids_in(value, found)
            continue
        entity_id = getattr(value, "entity_id", None)
        if isinstance(entity_id, str):
            _ids_in(entity_id, found)
    return tuple(found)


# An automation's or a script's logger carries the name its owner gave it
# after these parts, as automation's own logger followed by "who_is_here",
# which is the owner's own words and never a code part (rule STACK-23).
# Written as parts, as the integration is read from a logger's name.
_NAMED_BY_OWNER = (
    ("homeassistant", "helpers", "script"),
    ("homeassistant", "components", "script"),
    ("homeassistant", "components", "automation"),
)


def source_of(logger_name: str) -> str:
    """The logger's name, kept to its leading code parts, and cut where
    an automation's or a script's own name would follow."""
    parts = tuple(logger_name.split("."))
    for owned in _NAMED_BY_OWNER:
        if parts[: len(owned)] == owned:
            return ".".join(owned)
    kept: list[str] = []
    for part in logger_name.split(".")[:_SOURCE_PARTS]:
        if not _SOURCE_PART.fullmatch(part):
            break
        kept.append(part)
    return ".".join(kept)


def domain_of_logger(logger_name: str, loggers: Mapping[str, str]) -> str:
    """The integration a logger belongs to, or "" when it is not known.

    An integration's own modules log under its package; a library it
    uses logs under a name its manifest lists. A library two
    integrations both list belongs to neither.
    """
    parts = logger_name.split(".")
    if len(parts) >= 3 and parts[0] == "homeassistant" and parts[1] == "components":
        return parts[2]
    if len(parts) >= 2 and parts[0] == "custom_components":
        return parts[1]
    for size in range(len(parts), 0, -1):
        domain = loggers.get(".".join(parts[:size]))
        if domain is not None:
            return domain
    return ""


class LoggedErrorCounter(logging.Handler):
    """Catches each warning and error in the thread that logged it.

    Nothing is formatted and nothing is looked up here: one tuple goes
    on the queue, and a full queue counts the record as uncounted. The
    handler lock is never taken, since a deque's append is already safe
    across threads.
    """

    def __init__(self, cap: int = LOGGED_ERRORS_QUEUE_CAP) -> None:
        super().__init__(logging.WARNING)
        self.queue: deque[tuple[float, str, int, str, tuple[str, ...]]] = deque()
        self.cap = cap
        self.overflow = 0

    def handle(self, record: logging.LogRecord) -> bool:  # type: ignore[override]
        if record.levelno < logging.WARNING:
            return False
        try:
            if len(self.queue) >= self.cap:
                self.overflow += 1
                return True
            exc = ""
            if record.exc_info and record.exc_info[0] is not None:
                exc = record.exc_info[0].__name__
            self.queue.append(
                (record.created, record.name, record.levelno, exc, _candidates(record))
            )
        except Exception:  # noqa: BLE001 - a logging call must never fail because of this
            self.overflow += 1
        return True

    def emit(self, record: logging.LogRecord) -> None:
        self.handle(record)


def _hour_key(stamp: float) -> str:
    return str(int(stamp // HOUR) * HOUR)


def _clean_counts(value: Any) -> dict[str, dict[str, int]]:
    """A stored hour table, with anything damaged dropped (rule STOR-07)."""
    out: dict[str, dict[str, int]] = {}
    if not isinstance(value, dict):
        return out
    for hour, counts in value.items():
        if not isinstance(hour, str) or not hour.isdigit() or not isinstance(counts, dict):
            continue
        kept = {
            key: count for key, count in counts.items()
            if isinstance(key, str) and isinstance(count, int)
            and not isinstance(count, bool) and count > 0
        }
        if kept:
            out[hour] = kept
    return out


def _clean_keys(value: Any) -> dict[str, dict[str, str]]:
    """Each table's rows by their number, with anything damaged dropped."""
    out: dict[str, dict[str, str]] = {"hours": {}, "devices": {}}
    if not isinstance(value, dict):
        return out
    for table, size in (("hours", 4), ("devices", 5)):
        rows = value.get(table)
        if not isinstance(rows, dict):
            continue
        out[table] = {
            number: row for number, row in rows.items()
            if isinstance(number, str) and number.isdigit()
            and isinstance(row, str) and row.count(SEP) == size - 1
        }
    return out


def _clean_totals(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    return {
        hour: count for hour, count in value.items()
        if isinstance(hour, str) and hour.isdigit()
        and isinstance(count, int) and not isinstance(count, bool) and count > 0
    }


class LoggedErrorsMixin:
    """Counts what Home Assistant logs, for the diagnostics download."""

    hass: Any
    data: dict[str, Any]
    _error_counter: LoggedErrorCounter | None
    _error_loggers: dict[str, str]
    _error_components: int
    # The id of the stored record last checked, so it is checked once
    # per load rather than once a minute.
    _error_checked: int

    def _errors_init(self) -> None:
        """Called from the coordinator's start, before the first tick, so
        errors logged while Home Assistant starts are counted too."""
        self._error_counter = None
        self._error_loggers = {}
        self._error_components = -1
        self._error_checked = 0
        self._error_numbers: dict[str, dict[str, str]] = {}
        self._error_marked = 0.0
        self._error_unsaved = False
        if self._errors_wanted():
            self._errors_attach()

    def _errors_wanted(self) -> bool:
        return ERRORS_KEY in self.studied  # type: ignore[attr-defined]

    # ------------------------------------------------------- the store

    def _errors_record(self) -> dict[str, Any]:
        """The stored counts, read with care (rule STOR-07)."""
        raw = self.data.get(DATA_LOGGED_ERRORS)
        if isinstance(raw, dict) and id(raw) == self._error_checked:
            return raw
        part = raw if isinstance(raw, dict) else {}
        record = {
            "since": part.get("since") if isinstance(part.get("since"), str) else None,
            "keys": _clean_keys(part.get("keys")),
            "hours": _clean_counts(part.get("hours")),
            "devices": _clean_counts(part.get("devices")),
            "uncounted": _clean_totals(part.get("uncounted")),
        }
        # A count whose row is unknown cannot be read back, so it goes.
        for table in ("hours", "devices"):
            for hour in list(record[table]):
                kept = {n: c for n, c in record[table][hour].items() if n in record["keys"][table]}
                if kept:
                    record[table][hour] = kept
                else:
                    del record[table][hour]
        self.data[DATA_LOGGED_ERRORS] = record
        self._error_checked = id(record)
        # The reverse of each table's rows, for counting.
        self._error_numbers = {
            table: {row: number for number, row in rows.items()}
            for table, rows in record["keys"].items()
        }
        return record

    # ------------------------------------------------------- catching

    def _errors_attach(self) -> None:
        if self._error_counter is not None:
            return
        self._error_counter = LoggedErrorCounter()
        logging.root.addHandler(self._error_counter)
        LOGGER.debug("device_sentinel: Logged Errors counting started")

    def _errors_detach(self) -> None:
        held, self._error_counter = self._error_counter, None
        if held is None:
            return
        logging.root.removeHandler(held)
        held.queue.clear()
        LOGGER.debug("device_sentinel: Logged Errors counting stopped")

    @callback
    def errors_follow_setting(self, now: float) -> None:
        """The choice changed: catch from this moment, not from the next
        minute, so a download straight after ticking it reads counting,
        and stop at once when it is unticked (rule STACK-23)."""
        if not self._errors_wanted():
            self._errors_clear()
            return
        self._errors_attach()
        record = self._errors_record()
        if record["since"] is None:
            record["since"] = dt_util.utc_from_timestamp(now).isoformat()
            self._errors_mark(now)

    @callback
    def _errors_clear(self) -> None:
        """The choice is off: stop catching at once. The counts go at
        the next fold."""
        self._errors_detach()

    # ------------------------------------------------- the minute tick

    @callback
    def _errors_tick(self, now: float) -> None:
        """Drain the queue into the hour tables."""
        if self._error_counter is None:
            self._errors_attach()
        counter = self._error_counter
        if counter is None:
            return
        components = len(self.hass.config.components)
        if components != self._error_components:
            self._error_components = components
            self.hass.async_create_task(self._errors_learn_loggers())
        record = self._errors_record()
        changed = False
        if record["since"] is None:
            record["since"] = dt_util.utc_from_timestamp(now).isoformat()
            changed = True
        overflow, counter.overflow = counter.overflow, 0
        if overflow:
            hour = _hour_key(now)
            record["uncounted"][hour] = record["uncounted"].get(hour, 0) + overflow
            changed = True
        registry = er.async_get(self.hass)
        queue = counter.queue
        while queue:
            try:
                created, name, level, exc, ids = queue.popleft()
            except IndexError:
                break
            self._errors_count(record, registry, created, name, level, exc, ids)
            changed = True
        if changed:
            self._error_unsaved = True
        if self._error_unsaved and now - self._error_marked >= _MARK_SECONDS:
            self._errors_trim(record, now)
            self._errors_mark(now)

    def _errors_mark(self, now: float) -> None:
        self._error_marked = now
        self._error_unsaved = False
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    @callback
    def _errors_save_at_stop(self) -> None:
        """Counts not yet marked go with the stop's save."""
        if self._error_unsaved and DATA_LOGGED_ERRORS in self.data:
            self._errors_mark(dt_util.utcnow().timestamp())

    def _errors_count(
        self,
        record: dict[str, Any],
        registry: Any,
        created: float,
        name: str,
        level: int,
        exc: str,
        ids: tuple[str, ...],
    ) -> None:
        hour = _hour_key(created)
        word = _LEVELS.get(level) or ("critical" if level > logging.CRITICAL else "warning")
        source = source_of(name)
        integration = domain_of_logger(name, self._error_loggers)
        device_id = ""
        for entity_id in ids:
            if entity_id.split(".", 1)[0] not in _ENTITY_DOMAINS:
                continue
            entry = registry.async_get(entity_id)
            if entry is None:
                continue
            if not integration:
                integration = entry.platform or ""
            device_id = entry.device_id or ""
            break
        key = SEP.join((integration, word, source, exc))
        if not self._errors_add(record, "hours", hour, key):
            return
        if device_id:
            self._errors_add(
                record, "devices", hour, SEP.join((device_id, integration, word, source, exc))
            )

    def _errors_add(self, record: dict[str, Any], table: str, hour: str, key: str) -> bool:
        numbers = self._error_numbers.setdefault(table, {})
        rows = record["keys"][table]
        number = numbers.get(key)
        counts = record[table].setdefault(hour, {})
        if number is None or number not in counts:
            full = len(counts) >= LOGGED_ERRORS_KEYS_PER_HOUR or (
                number is None and len(rows) >= _KEYS_CAP
            )
            if full:
                # Only the hour table counts what it cannot keep, so one
                # record is never uncounted twice.
                if table == "hours":
                    record["uncounted"][hour] = record["uncounted"].get(hour, 0) + 1
                if not counts:
                    del record[table][hour]
                return False
        if number is None:
            number = str(max((int(n) for n in rows), default=-1) + 1)
            rows[number] = key
            numbers[key] = number
        counts[number] = counts.get(number, 0) + 1
        return True

    def _errors_trim(self, record: dict[str, Any], now: float) -> None:
        """Drop the hours past 14 days, and the rows no hour uses."""
        oldest = (int(now // HOUR) - LOGGED_ERRORS_DAYS * 24) * HOUR
        for table in ("hours", "devices", "uncounted"):
            for hour in [h for h in record[table] if int(h) < oldest]:
                del record[table][hour]
        for table in ("hours", "devices"):
            used = {n for counts in record[table].values() for n in counts}
            rows = record["keys"][table]
            for number in [n for n in rows if n not in used]:
                self._error_numbers.get(table, {}).pop(rows.pop(number), None)

    async def _errors_learn_loggers(self) -> None:
        """Which library loggers belong to which integration, from each
        loaded integration's manifest."""
        try:
            domains = {d for d in self.hass.config.components if "." not in d}
            found = await async_get_integrations(self.hass, domains)
            owners: dict[str, set[str]] = {}
            for domain, integration in found.items():
                if isinstance(integration, Exception):
                    continue
                for name in integration.loggers or []:
                    if isinstance(name, str) and name:
                        owners.setdefault(name, set()).add(domain)
            self._error_loggers = {
                name: next(iter(domains_of)) for name, domains_of in owners.items()
                if len(domains_of) == 1
            }
        except Exception as err:  # noqa: BLE001 - attribution by package still works
            LOGGER.debug("device_sentinel: Logged Errors could not read manifests: %s", err)

    # ------------------------------------------------------- the fold

    @callback
    def _errors_fold(self, now: float, *, studied: bool) -> None:
        """Trim to 14 days, or drop everything once the choice is off."""
        if not studied:
            if DATA_LOGGED_ERRORS in self.data:
                self.data.pop(DATA_LOGGED_ERRORS, None)
                self._mark_cold_dirty()  # type: ignore[attr-defined]
            return
        record = self._errors_record()
        self._errors_trim(record, now)
        self._errors_mark(now)
        self._error_components = -1

    # ---------------------------------------------------- diagnostics

    def errors_diagnostics(self, now: float | None = None) -> dict[str, Any]:
        """The counts for the download: totals first, then each hour."""
        if now is None:
            now = dt_util.utcnow().timestamp()
        # Whatever is still queued is counted first, so a download taken
        # straight after a burst carries it.
        if self._error_counter is not None:
            self._errors_tick(now)
        record = self._errors_record()
        devices = dr.async_get(self.hass)

        def when(hour: str) -> str:
            return dt_util.utc_from_timestamp(int(hour)).isoformat()

        def rows(table: str, fields: tuple[str, ...]) -> list[dict[str, Any]]:
            gathered: dict[str, dict[str, Any]] = {}
            names = record["keys"][table]
            for hour in sorted(record[table], key=int):
                for number, count in record[table][hour].items():
                    key = names.get(number, "")
                    row = gathered.get(key)
                    if row is None:
                        parts = key.split(SEP)
                        if len(parts) != len(fields):
                            continue
                        row = gathered[key] = {
                            **dict(zip(fields, parts, strict=True)),
                            "total": 0, "first": when(hour), "by_hour": {},
                        }
                    row["total"] += count
                    row["last"] = when(hour)
                    row["by_hour"][when(hour)] = count
            return sorted(gathered.values(), key=lambda r: (-r["total"], r.get("integration", "")))

        integrations = rows("hours", ("integration", "level", "source", "exception"))
        by_device = rows("devices", ("device_id", "integration", "level", "source", "exception"))
        for row in by_device:
            device = devices.async_get(row["device_id"])
            row["name"] = (device.name_by_user or device.name or "") if device else ""
        by_day: dict[str, dict[str, int]] = {}
        for hour, counts in record["hours"].items():
            day = dt_util.as_local(dt_util.utc_from_timestamp(int(hour))).date().isoformat()
            tally = by_day.setdefault(day, {})
            for number, count in counts.items():
                key = record["keys"]["hours"].get(number, "")
                level = key.split(SEP)[1] if key.count(SEP) == 3 else "warning"
                tally[level] = tally.get(level, 0) + count
        return {
            "counting": self._error_counter is not None,
            "since": record["since"],
            "days_kept": LOGGED_ERRORS_DAYS,
            "uncounted": sum(record["uncounted"].values()),
            "uncounted_by_hour": {when(h): n for h, n in sorted(record["uncounted"].items(), key=lambda i: int(i[0]))},
            "by_day": dict(sorted(by_day.items())),
            "integrations": integrations,
            "devices": by_device,
        }
