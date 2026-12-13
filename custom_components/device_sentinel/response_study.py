# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/response_study.py, Version: 0.31.7 (2026-12-13)

"""The Response Times study: each command, step by step, for the
diagnostics download (rule STACK-24).

A network is timed only once a house has proven how it reports. The
study is how a house proves one: with it chosen, Device Sentinel
follows commands on every listed network, proven or not, and keeps the
newest of each one's commands with every step it saw: when it was sent,
when the network heard it, the first states written after it and
whether each carried the command's context, the answer and the outcome.
Commands on a network not proven yet are followed for the study alone:
nothing is counted and no event is sent.

Each integration also keeps a count a day: commands seen, followed,
answered, with no response, superseded, and those not followed, by
the reason.

Only what the command asks the device to become is kept, never the
command's own data, which can hold a lock's code, and never who sent
it. Kept fourteen days across restarts, and dropped whole once the
choice is taken off.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from .const import (
    DATA_RESPONSE_STUDY,
    LOGGER,
    RESPONSE_CONFIRMED,
    RESPONSE_NO_RESPONSE,
    RESPONSE_STUDY_DAYS,
    RESPONSE_STUDY_KEY,
    RESPONSE_STUDY_PER_INTEGRATION,
    RESPONSE_STUDY_STATES,
    RESPONSE_STUDY_TOTAL,
    RESPONSE_SUPERSEDED,
)

_COUNT_KEYS = ("seen", "followed", "confirmed", "no_response", "superseded")
_OUTCOME_KEYS = {
    RESPONSE_CONFIRMED: "confirmed",
    RESPONSE_NO_RESPONSE: "no_response",
    RESPONSE_SUPERSEDED: "superseded",
}
# A kept text is never longer than this.
_TEXT_LONGEST = 255
# The most reasons, integrations and days one stored count may hold:
# more is a damaged file, not a house.
_REASONS_MOST = 16
_INTEGRATIONS_MOST = 64


def _text(value: Any) -> str | None:
    return value[:_TEXT_LONGEST] if isinstance(value, str) else None


def _plain(value: Any, depth: int = 0) -> Any:
    """A value as it can be stored and shown: numbers, text, true and
    false, and short lists of them. Anything else is dropped."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return round(value, 3) if math.isfinite(value) else None
    if isinstance(value, str):
        return value[:_TEXT_LONGEST]
    if isinstance(value, (list, tuple)) and depth < 2:
        return [_plain(v, depth + 1) for v in list(value)[:8]]
    return None


def want_attributes(want: dict[str, Any]) -> list[str]:
    """The attributes a want judges, so each state kept shows them."""
    found: list[str] = []
    for check in want.get("checks") or ():
        if not isinstance(check, (list, tuple)) or not check:
            continue
        kind = check[0]
        if kind in ("near", "equals", "moves") and len(check) > 1 and isinstance(check[1], str):
            found.append(check[1])
        elif kind == "mired":
            found.append("color_temp_kelvin")
        elif kind == "colour":
            found.append("hs_color")
    return list(dict.fromkeys(found))[:4]


def want_shown(want: dict[str, Any]) -> dict[str, Any]:
    """What the command asked the device to become, as the download
    shows it: the states and each check, never the command's data."""
    return {
        "states": _plain(want.get("states")),
        "or_states": _plain(want.get("or_states")),
        "checks": [_plain(check) for check in (want.get("checks") or ())][:6],
    }


def _count_row(part: Any) -> dict[str, Any] | None:
    if not isinstance(part, dict):
        return None
    row: dict[str, Any] = {}
    for key in _COUNT_KEYS:
        value = part.get(key)
        row[key] = value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0
    skipped = part.get("skipped")
    row["skipped"] = {
        str(reason)[:64]: n for reason, n in (skipped.items() if isinstance(skipped, dict) else ())
        if isinstance(n, int) and not isinstance(n, bool) and n >= 0
    }
    if len(row["skipped"]) > _REASONS_MOST:
        row["skipped"] = dict(list(row["skipped"].items())[:_REASONS_MOST])
    return row


def _day_ok(day: Any) -> bool:
    if not isinstance(day, str):
        return False
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def clean_study(raw: Any) -> dict[str, Any]:
    """The stored study, each part read with care (rule STOR-07)."""
    part = raw if isinstance(raw, dict) else {}
    log = [
        entry for entry in (part.get("log") if isinstance(part.get("log"), list) else [])
        if isinstance(entry, dict) and isinstance(entry.get("integration"), str)
        and isinstance(entry.get("sent"), str)
    ]
    days: dict[str, Any] = {}
    stored = part.get("days") if isinstance(part.get("days"), dict) else {}
    for day, table in stored.items():
        if not _day_ok(day) or not isinstance(table, dict):
            continue
        rows = {}
        for integration, counts in list(table.items())[:_INTEGRATIONS_MOST]:
            row = _count_row(counts)
            if row is not None and isinstance(integration, str):
                rows[integration[:64]] = row
        days[day] = rows
    return {"log": log, "days": days}


def trim_study(record: dict[str, Any], today: str) -> None:
    """Fourteen days, twenty commands an integration, two hundred in all."""
    try:
        first = datetime.fromordinal(
            datetime.strptime(today, "%Y-%m-%d").date().toordinal() - (RESPONSE_STUDY_DAYS - 1)
        ).date().isoformat()
    except ValueError:
        return
    for day in [d for d in record["days"] if d < first or d > today]:
        del record["days"][day]
    kept: list[dict[str, Any]] = []
    per: dict[str, int] = {}
    # Newest first, so the newest are the ones kept.
    for entry in reversed(record["log"]):
        if str(entry.get("sent", ""))[:10] < first:
            continue
        name = entry["integration"]
        if per.get(name, 0) >= RESPONSE_STUDY_PER_INTEGRATION or len(kept) >= RESPONSE_STUDY_TOTAL:
            continue
        per[name] = per.get(name, 0) + 1
        kept.append(entry)
    kept.reverse()
    record["log"] = kept


class ResponseStudyMixin:
    """The coordinator's side of the Response Times study."""

    def response_studying(self) -> bool:
        """Whether the person chose the Response Times study."""
        try:
            return RESPONSE_STUDY_KEY in self.studied  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - an unreadable choice is no choice
            return False

    def _resp_study(self) -> dict[str, Any]:
        raw = self.data.get(DATA_RESPONSE_STUDY)  # type: ignore[attr-defined]
        if isinstance(raw, dict) and id(raw) == self.__dict__.get("_resp_study_checked"):
            return raw
        record = clean_study(raw)
        self.data[DATA_RESPONSE_STUDY] = record  # type: ignore[attr-defined]
        self._resp_study_checked = id(record)
        return record

    @staticmethod
    def _resp_today() -> str:
        return dt_util.as_local(dt_util.utcnow()).date().isoformat()

    def _resp_study_row(self, integration: str) -> dict[str, Any]:
        days = self._resp_study()["days"]
        today = days.setdefault(self._resp_today(), {})
        if integration not in today and len(today) >= _INTEGRATIONS_MOST:
            integration = "other"
        row = today.get(integration)
        if row is None:
            row = today[integration] = {**dict.fromkeys(_COUNT_KEYS, 0), "skipped": {}}
        return row

    def _resp_study_seen(self, integration: str | None, reason: str | None) -> None:
        """One entity a command named: followed, or not and why."""
        if not self.response_studying():
            return
        row = self._resp_study_row(str(integration or "unknown")[:64])
        row["seen"] += 1
        if reason is None:
            row["followed"] += 1
        elif reason in row["skipped"] or len(row["skipped"]) < _REASONS_MOST:
            row["skipped"][reason] = row["skipped"].get(reason, 0) + 1
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    def _resp_study_state(self, pending: dict[str, Any], new_state: Any, at: datetime) -> None:
        """A state written while the command waited, as the log keeps it."""
        if not pending.get("study"):
            return
        states = pending.setdefault("states", [])
        if len(states) >= RESPONSE_STUDY_STATES:
            return
        attrs = getattr(new_state, "attributes", None) or {}
        states.append({
            "at": at,
            "state": _text(getattr(new_state, "state", None)),
            "values": {name: _plain(attrs.get(name)) for name in pending.get("study_attrs") or ()},
            "from_command": getattr(getattr(new_state, "context", None), "id", None) == pending["context_id"],
        })

    def _resp_study_end(self, pending: dict[str, Any], payload: dict[str, Any], ms: float | None) -> None:
        """The command's whole story into the log, and its outcome counted."""
        if not pending.get("study") or not self.response_studying():
            return
        try:
            record = self._resp_study()
            stamp = _stamp_of
            entry = {
                "integration": pending["integration"],
                "proven": bool(pending.get("proven")),
                "counted": bool(pending.get("counted")),
                "entity_id": pending["entity_id"],
                "device_id": pending["device_id"],
                "service": pending["service"],
                "want": want_shown(pending["want"]),
                "limit_s": pending["limit"],
                "sent": payload["sent"],
                "set_message": payload["set_message"],
                "states": [
                    {**state, "at": stamp(state["at"])} for state in pending.get("states") or ()
                ],
                "reported": payload["reported"],
                "gave_up": payload["gave_up"],
                "outcome": payload["outcome"],
                "ms": round(ms, 1) if ms is not None else None,
                "upstream_down": payload["upstream_down"],
                "clock_stepped": payload["clock_stepped"],
                **({"extra": pending["extra"]} if pending.get("extra") else {}),
            }
            record["log"].append(entry)
            key = _OUTCOME_KEYS.get(payload["outcome"])
            if key is not None:
                self._resp_study_row(pending["integration"])[key] += 1
            trim_study(record, self._resp_today())
            self._mark_cold_dirty()  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - the study never stops a measurement
            LOGGER.debug("Device Sentinel: a command was not kept for the study: %s", err)

    def response_study_fold(self) -> None:
        """Trim to fourteen days, or drop everything once the choice is off."""
        if not self.response_studying():
            if DATA_RESPONSE_STUDY in self.data:  # type: ignore[attr-defined]
                self.data.pop(DATA_RESPONSE_STUDY, None)  # type: ignore[attr-defined]
                self._mark_cold_dirty()  # type: ignore[attr-defined]
            return
        record = self._resp_study()
        before = (len(record["log"]), len(record["days"]))
        trim_study(record, self._resp_today())
        if (len(record["log"]), len(record["days"])) != before:
            self._mark_cold_dirty()  # type: ignore[attr-defined]

    def response_study_download(self) -> dict[str, Any]:
        """The study for the diagnostics download (rule STACK-24)."""
        record = self._resp_study()
        trim_study(record, self._resp_today())
        state = self._resp_state()  # type: ignore[attr-defined]
        return {
            "days_kept": RESPONSE_STUDY_DAYS,
            "listening": bool(state.get("listening")),
            "measuring": bool(self.response_enabled()),  # type: ignore[attr-defined]
            "waiting": len(state.get("pending") or {}),
            "zigbee2mqtt_bridges_heard": sorted(state.get("subscribed") or {}),
            "tasmota_devices_heard": len(state.get("tasmota_subs") or {}),
            "counts": {day: record["days"][day] for day in sorted(record["days"])},
            "commands": list(record["log"]),
        }


def _stamp_of(moment: Any) -> str | None:
    if not isinstance(moment, datetime):
        return None
    return dt_util.as_local(moment).isoformat(timespec="microseconds")
