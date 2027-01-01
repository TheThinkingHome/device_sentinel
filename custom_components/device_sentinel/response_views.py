# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/response_views.py, Version: 0.33.15 (2027-01-01)

"""The Response card of a device's page and of a network's page: the
commands missed and the commands slow, a day at a time (rules SIG-30,
SIG-31).

A command is missed when the device did not carry it out, or had not by
the time it was sent again. Both cards add up the same days, today
included, from the rows each device keeps (rule SIG-24).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    DATA_DEVICES,
    DATA_RESPONSE_OLDER,
    DEV_RESPONSE,
    DEV_RESPONSE_DETAIL,
    LOGGER,
    NC_WIFI_OWN,
    RESPONSE_CONFIRMED,
    RESPONSE_OTHERS_MIN,
    RESPONSE_WINDOW_DAYS,
    RESPONSE_WORST_MIN,
    WIFI_KEY,
)
from .network_changes import EVENTS_MOST, around_changes, beside_changes
from .response_days import (
    OLDER_COMMANDS,
    OLDER_DAY,
    OLDER_NONE,
    OLDER_SLOW,
    OLDER_USUAL,
    ROW_COMMANDS,
    ROW_DAY,
    ROW_NONE,
    ROW_SLOW,
    block_ok,
    is_slow,
    older_row_ok,
)
from .response_detail import MISSED, SENT_AGAIN, SLOW, count_command, detail_ok, entity_totals, window_start

_KEYS = ("commands", "slow", "missed")


def _none() -> dict[str, int]:
    return dict.fromkeys(_KEYS, 0)


def _add(into: dict[str, int], row: dict[str, int]) -> None:
    for key in _KEYS:
        into[key] += row[key]


def day_counts(block: Any, older: Any = None) -> dict[str, dict[str, int]]:
    """Each day's commands from a device's block, today's included, and
    from its days older than those (rule SIG-24)."""
    if block is None or not block_ok(block):
        return {}
    found = {
        row[OLDER_DAY]: {"commands": row[OLDER_COMMANDS], "slow": row[OLDER_SLOW], "missed": row[OLDER_NONE]}
        for row in (older if isinstance(older, list) else ()) if older_row_ok(row)
    }
    found |= {
        row[ROW_DAY]: {"commands": row[ROW_COMMANDS], "slow": row[ROW_SLOW], "missed": row[ROW_NONE]}
        for row in block["days"]
    }
    today = block["today"]
    if today["n"]:
        found[today["day"]] = {"commands": today["n"], "slow": today["slow"], "missed": today["none"]}
    return found


def _between(days: dict[str, dict[str, int]], first: date, last: date) -> dict[str, int]:
    total = _none()
    for day, row in days.items():
        if first.isoformat() <= day <= last.isoformat():
            _add(total, row)
    return total


def windows(days: dict[str, dict[str, int]], today: date) -> dict[str, Any]:
    """The last days added up, and the days before them. "before_days" is
    how many of those there are records for, so a house a week old is not
    compared with days it was not watched."""
    first = today - timedelta(days=RESPONSE_WINDOW_DAYS - 1)
    earlier = first - timedelta(days=RESPONSE_WINDOW_DAYS)
    kept = [day for day in days if earlier.isoformat() <= day < first.isoformat()]
    return {
        "window": _between(days, first, today),
        "window_days": RESPONSE_WINDOW_DAYS,
        "before": _between(days, earlier, first - timedelta(days=1)),
        "before_days": (first - date.fromisoformat(min(kept))).days if kept else 0,
    }


def laid_out(days: dict[str, dict[str, int]], today: date, keep: int) -> dict[str, Any]:
    """The days one slot each, from the first recorded to today, which
    ends the chart. A day with no command is a slot with none. No more
    than `keep` days: a device used once a week has rows from months
    ago, and a clock that was wrong has one from another year."""
    earliest = (today - timedelta(days=keep)).isoformat()
    shown = [day for day in days if earliest <= day <= today.isoformat()]
    if not shown:
        return {"first": None, "commands": [], "slowed": [], "missed": []}
    first = date.fromisoformat(min(shown))
    slots = [(first + timedelta(days=i)).isoformat() for i in range((today - first).days + 1)]
    return {
        "first": first.isoformat(),
        "commands": [days.get(day, _none())["commands"] for day in slots],
        "slowed": [days.get(day, _none())["slow"] for day in slots],
        "missed": [days.get(day, _none())["missed"] for day in slots],
    }


def _slots(chart: dict[str, Any]) -> list[str]:
    """The day of each slot of a chart."""
    return [(date.fromisoformat(chart["first"]) + timedelta(days=i)).isoformat() for i in range(len(chart["commands"]))]


class ResponseViewsMixin:
    """What the Response cards show, and the detail behind them."""

    # -------------------------------------------------------- recording

    def response_detail_count(
        self, record: dict[str, Any], entity_id: str, pending: dict[str, Any],
        outcome: str, again: bool, ms: float | None, usual: float | None,
    ) -> None:
        """Keep which entity a counted command was for (rule SIG-30)."""
        if outcome == RESPONSE_CONFIRMED:
            if ms is None:
                return
            ended = SLOW if is_slow(ms, usual) else None
        else:
            ended = SENT_AGAIN if again else MISSED
        entry = er.async_get(self.hass).async_get(entity_id)  # type: ignore[attr-defined]
        if entry is None:
            return
        record[DEV_RESPONSE_DETAIL] = count_command(
            record.get(DEV_RESPONSE_DETAIL), dt_util.now().date().isoformat(), entry.id, pending["service"],
            pending["sent"].timestamp(), ended, round(ms, 1) if ended == SLOW and ms is not None else None,
        )

    # ---------------------------------------------------------- reading

    def _response_days(self, device_id: str) -> dict[str, dict[str, int]]:
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
        if not isinstance(record, dict):
            return {}
        return day_counts(record.get(DEV_RESPONSE), self._response_older(device_id))

    def _response_older(self, device_id: str) -> list[Any]:
        """A device's days older than its block holds (rule SIG-24)."""
        table = self.data.get(DATA_RESPONSE_OLDER)  # type: ignore[attr-defined]
        rows = table.get(device_id) if isinstance(table, dict) else None
        return rows if isinstance(rows, list) else []

    def _response_entity_name(self, entry: Any, device_name: str) -> str:
        """An entity's name on its own device's page, without the
        device's before it."""
        state = self.hass.states.get(entry.entity_id)  # type: ignore[attr-defined]
        for name in (entry.name, getattr(entry, "original_name", None), state.name if state is not None else None):
            if not isinstance(name, str) or not name.strip():
                continue
            name = name.strip()
            if device_name and name.lower().startswith(device_name.lower() + " "):
                name = name[len(device_name):].strip()
            if name and name.lower() != device_name.lower():
                return name
        return entry.entity_id

    def _response_detail(self, device_id: str, today: date) -> dict[str, Any]:
        """Which entity, and the newest that went wrong, newest first."""
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
        block = record.get(DEV_RESPONSE_DETAIL) if isinstance(record, dict) else None
        if block is None or not detail_ok(block):
            return {"entities": [], "entities_from": None, "last": []}
        registry = er.async_get(self.hass)  # type: ignore[attr-defined]
        known = {entry.id: entry for entry in er.async_entries_for_device(registry, device_id, True)}
        name = self._device_name(device_id)  # type: ignore[attr-defined]
        named = {key: self._response_entity_name(entry, name) for key, entry in known.items()}
        entities = [
            {"name": named[key], "entity_id": known[key].entity_id, **row}
            for key, row in entity_totals(block, today.isoformat()).items() if key in known
        ]
        entities.sort(key=lambda row: (-(row["missed"] + row["slow"]), row["name"].casefold()))
        begun = min((row[0] for rows in block["entities"].values() for row in rows), default="")
        return {
            "entities": entities,
            # The day they began to be kept, for a week they do not cover.
            "entities_from": begun if begun > window_start(today.isoformat()) else None,
            "last": [
                {
                    "at": dt_util.utc_from_timestamp(when).isoformat(), "name": named.get(key),
                    "service": service.partition(".")[2] or service, "outcome": outcome, "ms": ms,
                }
                for when, key, service, outcome, ms in reversed(block["last"])
            ],
        }

    def _response_others(self, device_id: str, slots: list[str], own: dict[str, dict[str, int]], today: date) -> dict[str, Any] | None:
        """The average of the other devices on its network: how many of
        this device's commands would have been missed or slow at their
        share, each day. None where it is on no network, or alone there."""
        keys = self.device_networks(device_id)  # type: ignore[attr-defined]
        if not keys:
            return None
        key = keys[0]
        members = self._network_members().get(key, [])  # type: ignore[attr-defined]
        others: dict[str, dict[str, int]] = {}
        measured = 0
        for other in members:
            days = self._response_days(other) if other != device_id else {}
            measured += bool(days)
            for day, row in days.items():
                _add(others.setdefault(day, _none()), row)
        if not measured:
            return None
        expected: list[float | None] = []
        for day in slots:
            row, mine = others.get(day), own.get(day)
            expected.append(
                round(mine["commands"] * (row["slow"] + row["missed"]) / row["commands"], 2)
                if row and mine and row["commands"] >= RESPONSE_OTHERS_MIN else None
            )
        return {
            "network": self.network_name(key),  # type: ignore[attr-defined]
            "devices": measured,
            **windows(others, today),
            "commands": [others.get(day, _none())["commands"] for day in slots],
            "failed": [others.get(day, _none())["slow"] + others.get(day, _none())["missed"] for day in slots],
            "expected": expected,
        }

    def response_page(self, device_id: str) -> dict[str, Any] | None:
        """The device page's Response card (rule SIG-30), or None for a
        device whose commands are not measured."""
        view = self.response_view(device_id)  # type: ignore[attr-defined]
        if view is None:
            return None
        today = dt_util.now().date()
        days = self._response_days(device_id)
        chart = laid_out(days, today, int(self.retention_days))  # type: ignore[attr-defined]
        slots = _slots(chart)
        try:
            others = self._response_others(device_id, slots, days, today)
        except Exception as err:  # noqa: BLE001 - the card is shown without its line
            LOGGER.debug("The network's average for %s not read: %s", device_id, err)
            others = None
        usual = {row[OLDER_DAY]: row[OLDER_USUAL] for row in self._response_older(device_id) if older_row_ok(row)}
        usual.update({row["day"]: row["usual_ms"] for row in view["days"]})
        usual[view["today"]["day"]] = view["today"]["usual_ms"]
        return {
            **{key: view[key] for key in ("usual_ms", "learning", "learned", "learn_needed", "slow_line_ms")},
            **windows(days, today),
            **chart,
            "needless": self._response_needless([device_id], slots),
            "usual": [usual.get(day) for day in slots],
            "others": others,
            **self._response_detail(device_id, today),
        }

    def _response_needless(self, device_ids: list[str], slots: list[str]) -> list[int]:
        """The commands that got no answer and asked for what the device was
        already doing, for each day of a chart, or nothing where there were
        none."""
        try:
            days = self.needless_days(device_ids)  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - the chart is drawn without them
            LOGGER.debug("The needless commands were not read: %s", err)
            return []
        return [days.get(day, 0) for day in slots] if any(day in days for day in slots) else []

    def network_response(self, key: str, members: list[str]) -> dict[str, Any] | None:
        """A network page's Response card and its Worst Offenders (rule
        SIG-31). None where none of its devices has had a command timed."""
        if not self.response_enabled():  # type: ignore[attr-defined]
            return None
        today = dt_util.now().date()
        total: dict[str, dict[str, int]] = {}
        worst: list[dict[str, Any]] = []
        measured = 0
        for device_id in members:
            days = self._response_days(device_id)
            if not days:
                continue
            measured += 1
            for day, row in days.items():
                _add(total.setdefault(day, _none()), row)
            added = windows(days, today)
            row = added["window"]
            if row["slow"] + row["missed"] < RESPONSE_WORST_MIN:
                continue
            last = self._response_detail(device_id, today)["last"]
            wrong = [day for day, one in days.items() if one["slow"] + one["missed"]]
            worst.append({
                "device_id": device_id, "name": self._device_name(device_id), **row,  # type: ignore[attr-defined]
                "before": added["before"], "before_days": added["before_days"],
                # Its time from the list of the newest, else the day alone,
                # from before that list was kept.
                "at": last[0]["at"] if last else None, "day": max(wrong) if wrong else None,
            })
        if not measured:
            return None
        worst.sort(key=lambda row: (-(row["slow"] + row["missed"]), -row["missed"], str(row["name"]).casefold()))
        try:
            updates = sorted(self._network_updates(key, None), key=lambda row: row["when"])  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - the card is shown without its lines
            LOGGER.debug("Updates of %s not read: %s", key, err)
            updates = []
        updates = [{k: v for k, v in row.items() if k != "when"} for row in updates]
        try:
            events = [{k: v for k, v in row.items() if k != "when"} for row in self.network_events(key, members)[:EVENTS_MOST]]  # type: ignore[attr-defined]
            outages = self._network_outage_lines(key)
        except Exception as err:  # noqa: BLE001 - the card is shown without them
            LOGGER.debug("What else happened around %s not read: %s", key, err)
            events, outages = [], []
        # A router that picks its own Wi-Fi channel can move every day or
        # two: drawn on the Wi-Fi's page, with nothing to compare.
        compare = [row for row in updates if key != WIFI_KEY or row.get("kind") != NC_WIFI_OWN]
        around = around_changes(total, compare, today)
        try:
            beside_changes(around, self.network_messages(key), compare, today)  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - the commands are compared without them
            LOGGER.debug("The messages of %s not compared: %s", key, err)
        try:
            beside_changes(around, self.network_bad_hours(key), compare, today, "bad_hours")  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - as above
            LOGGER.debug("The bad hours of %s not compared: %s", key, err)
        chart = laid_out(total, today, int(self.retention_days))  # type: ignore[attr-defined]
        return {
            "measured": measured,
            **windows(total, today),
            **chart,
            "needless": self._response_needless(members, _slots(chart)),
            "worst": worst,
            "worst_min": RESPONSE_WORST_MIN,
            "updates": updates,
            "around": around,
            "events": events,
            "outages": outages,
        }

    def _network_outage_lines(self, key: str) -> list[dict[str, Any]]:
        """A network's own outages, as a device page's charts draw them:
        without those a restart of Home Assistant caused. One still open is
        left to the page's status."""
        restarted = self.restart_spans()  # type: ignore[attr-defined]
        return [
            {"start": row["went_down"], "minutes": round(row["duration"] / 60), "what": row["what"],
             "worst": row["worst"], "devices": row["devices"]}
            for row in self.network_outages(key, int(self.retention_days))  # type: ignore[attr-defined]
            if row["duration"] is not None and "worst" in row
            and not any(a <= dt_util.as_timestamp(row["went_down"]) <= b for a, b in restarted)
        ]


