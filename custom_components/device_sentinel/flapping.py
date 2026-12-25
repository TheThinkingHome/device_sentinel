# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: flapping.py, Version: 0.32.10 (2026-12-24)

"""A device with short drop-outs (rule SIG-17).

A short drop is a device going unavailable and coming back on its own
within its limit (rule SIG-16): its freeze margin, never more than the
Short Drop-Out Limit setting. Two short drops within 12 hours
put a device in the Daily Brief's Short Drop-Outs section; it stays
there until 12 hours pass with no short drop, each short drop starting
the 12 hours again. It is not on the Problem List and nothing reaches
the phone: a device that comes back on its own each time is one to look
at when there is time, and several at once are one cause to find. The
bus hears one fault when it starts and one recovery when it ends, for
automations.

While a device has short drop-outs, a drop that has not yet outlasted
its limit is not reported, because it may still prove short. A
drop that outlasts it is reported as the device becoming unavailable,
dated from when it went, as any other.

Short drop-outs are a signal problem: the Signal mute silences them,
and the Unavailable mute does not. The state is kept on the device's
record, read from the stored drops.
"""

from __future__ import annotations

from typing import Any

from homeassistant.util import dt as dt_util

from . import clock
from .const import (
    ACTION_MUTED,
    ACTION_REMOVED,
    ACTION_SET_ASIDE,
    CONF_SHORT_DROP_ALERT,
    DATA_DEVICES,
    DATA_SHORT_DROPS,
    DATA_TODO_ITEMS,
    DEFAULT_SHORT_DROP_ALERT,
    DEV_DOWN_FROM,
    DEV_FLAP_BACK,
    DEV_FLAP_DROPS,
    DEV_FLAP_LONGEST,
    DEV_FLAP_SINCE,
    DEV_FLAP_TOLD,
    DEV_REMOVED_SINCE,
    DROP_DEVICE_ID,
    DROP_LENGTH,
    DROP_WENT,
    INCIDENT_ACTION,
    INCIDENT_OPENED,
    NOTIFY_FAMILY_SIGNAL,
    SHORT_DROPS_GROUP_ID,
    SHORT_DROPS_GROUP_LABEL,
    SHORT_DROPS_GROUP_NAMED,
    SHORT_DROPS_GROUP_QUIET,
    SHORT_DROPS_GROUP_SETTLE,
    SHORT_DROPS_TO_START,
    SHORT_DROP_ALERT_MAX,
    SHORT_DROP_CAUSES,
    SHORT_DROP_DAY_HOURS,
    SHORT_DROP_HOURS,
    SHORT_DROP_KEEP_DAYS,
    SHORT_DROP_TOGETHER_SECONDS,
    SHORT_DROP_WITH_NAMED,
    TODO_DEVICE_ID,
    TODO_KINDS,
    TODO_KIND_FLAPPING,
    UPSTREAM_KIND,
    WITHDRAWN_REASON_MUTED,
    WITHDRAWN_REASON_REMOVED,
    WITHDRAWN_REASON_SET_ASIDE,
)
from .push_lines import named
from .short_drops import is_short


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


class FlapMixin:
    """Say which devices have short drop-outs, and since when."""

    def _short_drops_by_device(self) -> dict[str, list[tuple[float, float]]]:
        """Each device's short drops, as (went, came back), oldest first.

        Built once for the table as it stands and kept until a drop is
        added or the table is folded, since the list, the push and each
        device's words all read it on every pass."""
        table = self.data.get(DATA_SHORT_DROPS) or []
        cap = self._short_drop_cap()  # type: ignore[attr-defined]
        # The Short Drop-Out Limit is part of the key, so a changed
        # setting is read at once (rule SIG-16).
        # The hubs are part of the key too, since a device behind a hub
        # has none counted (rule SIG-16) and the hubs change with the
        # registry.
        key = (id(table), len(table), id(table[-1]) if table else None, cap, id(getattr(self, "_hub_of", None)))
        cached = getattr(self, "_short_drops_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        found: dict[str, list[tuple[float, float]]] = {}
        for row in table:
            if not isinstance(row, dict) or not is_short(row, cap):
                continue
            device_id = row.get(DROP_DEVICE_ID)
            went = _number(row.get(DROP_WENT))
            length = _number(row.get(DROP_LENGTH))
            if not isinstance(device_id, str) or went is None or length is None:
                continue
            if not self.drops_counted(device_id):  # type: ignore[attr-defined]
                continue
            found.setdefault(device_id, []).append((went, went + length))
        for drops in found.values():
            drops.sort()
        self._short_drops_cache = (key, found)
        return found

    def _track_flaps(self, now: float) -> None:
        """Start or end each device's short drop-outs (rule SIG-17), read
        from the stored drops."""
        hold = SHORT_DROP_HOURS * 3600.0
        by_device = self._short_drops_by_device()
        for device_id, record in self.data[DATA_DEVICES].items():
            if not isinstance(record, dict):
                continue
            if record.get(DEV_REMOVED_SINCE) is not None:
                # Held after its removal, so not judged (rule WATCH-07).
                continue
            drops = by_device.get(device_id) or []
            since = _number(record.get(DEV_FLAP_SINCE))
            if since is None and not drops and not record.get(DEV_FLAP_DROPS):
                continue
            before = (since, list(record.get(DEV_FLAP_DROPS) or []), record.get(DEV_FLAP_BACK))
            recent = [drop for drop in drops if now - drop[0] <= hold]
            if since is None:
                if len(recent) >= SHORT_DROPS_TO_START:
                    since = recent[0][0]
            else:
                ran = [drop for drop in drops if drop[0] >= since]
                last_back = max((back for _went, back in ran), default=since)
                # None of its drops counts as short any more, as when the
                # Short Drop-Out Limit is lowered below them: there is
                # nothing to list (rule SIG-16).
                if not ran or now - last_back > hold:
                    since = None
            record[DEV_FLAP_SINCE] = since
            record[DEV_FLAP_DROPS] = [went for went, _back in drops if since is not None and went >= since]
            record[DEV_FLAP_BACK] = max((back for _w, back in drops), default=None) if since is not None else None
            record[DEV_FLAP_LONGEST] = 0.0
            if before != (since, record[DEV_FLAP_DROPS], record[DEV_FLAP_BACK]):
                self._dirty = True
                self._critical = True

    def _take_flaps_off_the_list(self) -> None:
        """Short drop-outs standing on the Problem List from a release
        that kept them there leave it, with no push and no event: they
        still stand, and their fault was told when they were listed
        (rule SIG-17). An item with another problem keeps it."""
        items = self.data.get(DATA_TODO_ITEMS)
        if not isinstance(items, list):
            return
        kept, moved = [], False
        for item in items:
            kinds = item.get(TODO_KINDS) if isinstance(item, dict) else None
            if not isinstance(kinds, dict) or TODO_KIND_FLAPPING not in kinds:
                kept.append(item)
                continue
            moved = True
            since = _number(kinds.pop(TODO_KIND_FLAPPING))
            device_id = item.get(TODO_DEVICE_ID)
            record = self.data[DATA_DEVICES].get(device_id) if isinstance(device_id, str) else None
            if isinstance(record, dict) and _number(record.get(DEV_FLAP_TOLD)) is None:
                record[DEV_FLAP_TOLD] = since if since is not None else dt_util.utcnow().timestamp()
            if kinds:
                kept.append(item)
        if moved:
            self.data[DATA_TODO_ITEMS] = kept
            self._dirty = True
            self._critical = True

    def _tell_flaps(self, now: float) -> None:
        """Tell the timeline and the bus which devices began or stopped
        having short drop-outs, and nobody's phone (rule SIG-17).

        What was told is kept on the device's record, so a restart tells
        nothing twice. An end that is no recovery, because the device was
        muted, set aside or removed, is told as a withdrawal. One that
        begins inside the startup grace is told when the grace closes."""
        self._take_flaps_off_the_list()
        self._track_flaps(now)
        listed = {row["device_id"]: row for row in self.flapping_list}
        for device_id, record in self.data[DATA_DEVICES].items():
            if not isinstance(record, dict):
                continue
            told = _number(record.get(DEV_FLAP_TOLD))
            row = listed.get(device_id)
            if (told is None) == (row is None):
                continue
            if row is not None and self._in_startup_grace():  # type: ignore[attr-defined]
                # No fault reaches the bus inside the startup grace, so it
                # is told once the grace closes (rule SIG-17).
                continue
            self._dirty = True
            self._critical = True
            if row is not None:
                record[DEV_FLAP_TOLD] = row["since"]
                name = row["name"] or device_id
                self._record_incident(  # type: ignore[attr-defined]
                    device_id, name, TODO_KIND_FLAPPING, INCIDENT_OPENED, since=row["since"],
                )
                self.fire_fault(  # type: ignore[attr-defined]
                    device_id, name, [TODO_KIND_FLAPPING],
                    dt_util.utc_from_timestamp(row["since"])
                    .astimezone(dt_util.DEFAULT_TIME_ZONE)
                    .isoformat(),
                )
                continue
            record[DEV_FLAP_TOLD] = None
            name = self._device_name(device_id) or device_id  # type: ignore[attr-defined]
            withdrawn = self._flaps_withdrawn(device_id, record)
            if withdrawn is not None:
                cause, reason = withdrawn
                self._record_incident(  # type: ignore[attr-defined]
                    device_id, name, TODO_KIND_FLAPPING, INCIDENT_ACTION, cause=cause,
                )
                self.fire_withdrawn(device_id, name, [TODO_KIND_FLAPPING], reason)  # type: ignore[attr-defined]
                continue
            # Read before the resolve, which closes it.
            opened = self._incident_opened_at(device_id, TODO_KIND_FLAPPING)  # type: ignore[attr-defined]
            opened = told if opened is None else opened
            down = self._down_for(device_id, TODO_KIND_FLAPPING, opened, now)  # type: ignore[attr-defined]
            self._resolve_incident(  # type: ignore[attr-defined]
                device_id, name, TODO_KIND_FLAPPING, now, opened_at=opened, down_for=down, at=now,
            )
            self.fire_recovered(device_id, name, TODO_KIND_FLAPPING, down, None)  # type: ignore[attr-defined]

    # ------------------------------------------------- several at once

    def short_drop_alert_at(self) -> int:
        """How many devices with short drop-outs at once are worth an
        alert (rule SIG-29): the Short Drop-Out Alert setting, 0 for
        never."""
        raw = self.entry.options.get(CONF_SHORT_DROP_ALERT, DEFAULT_SHORT_DROP_ALERT)  # type: ignore[attr-defined]
        value = _number(raw)
        if value is None or not 0 <= value <= SHORT_DROP_ALERT_MAX:
            return DEFAULT_SHORT_DROP_ALERT
        return int(value)

    def _group_item(self) -> dict[str, Any] | None:
        """The row that stands for several devices, or None."""
        for item in self.data.get(DATA_TODO_ITEMS) or []:
            if isinstance(item, dict) and item.get(TODO_DEVICE_ID) == SHORT_DROPS_GROUP_ID:
                return item
        return None

    def _group_problem(self, now: float) -> dict[str, Any] | None:
        """The one Problem List row for several devices with short
        drop-outs at once, or None (rule SIG-29).

        One device that drops out is for the brief. As many at once as
        the setting names probably share a cause, so they make one row
        and one alert, whichever they are. The row stays while that many
        have them, with the devices it names kept up to date.

        The alert waits a few minutes, since devices come back one after
        another and the first moment the number is reached always counts
        exactly that many. Nothing is sent when the row goes: fewer
        devices with short drop-outs can mean that they recovered, that a
        person muted or excluded one, or that they died. Inside the
        startup grace a row that stands is kept as it is and none is
        added, since nothing is pushed there (rule NOTE-03)."""
        needed = self.short_drop_alert_at()
        standing = self._group_item()
        if self._in_startup_grace():  # type: ignore[attr-defined]
            if standing is None or needed == 0:
                return None
            rows = self.flapping_list
        else:
            rows = self._group_rows()
            if needed == 0 or len(rows) < needed:
                self._drop_hold((SHORT_DROPS_GROUP_ID, UPSTREAM_KIND))  # type: ignore[attr-defined]
                return None
            if standing is None and SHORT_DROPS_GROUP_ID not in self._hand_deleted:  # type: ignore[attr-defined]
                last = getattr(self, "_group_alerted_at", None)
                if last is None or not 0 <= now - last < SHORT_DROPS_GROUP_QUIET:
                    self._hold_alert(  # type: ignore[attr-defined]
                        (SHORT_DROPS_GROUP_ID, UPSTREAM_KIND), NOTIFY_FAMILY_SIGNAL,
                        self._group_line(rows), SHORT_DROPS_GROUP_SETTLE,
                    )
        began = _number((standing.get(TODO_KINDS) or {}).get(UPSTREAM_KIND)) if standing else None
        return {
            "name": SHORT_DROPS_GROUP_LABEL,
            "kinds": {UPSTREAM_KIND: began if began is not None else now},
            "level": len(rows),
            "left": None,
        }

    def _group_rows(self) -> list[dict[str, Any]]:
        """The devices the row counts: those with short drop-outs that are
        not on the list for being down. Such a device did not come back,
        and its own row says so (rule SIG-29)."""
        down = {row["device_id"] for row in self.reportable_down_rows}  # type: ignore[attr-defined]
        return [row for row in self.flapping_list if row["device_id"] not in down]

    def group_count(self) -> int:
        """How many devices the row stands for, the same number wherever it
        is said: the list, the brief and the phone's summary."""
        return len(self._group_rows() or self.flapping_list)

    def _group_alert(self) -> str | None:
        """The alert as it stands when its wait is over, or None when the
        row has no devices left to tell of."""
        rows = self._group_rows()
        if not rows:
            return None
        self._group_alerted_at = dt_util.utcnow().timestamp()
        return self._group_line(rows)

    def _group_names(self, rows: list[dict[str, Any]], area: bool = False) -> str:
        """"A, B and C", the first few by name and the rest counted."""
        return named([
            self._with_area(row["device_id"], row["name"] or row["device_id"])  # type: ignore[attr-defined]
            if area else str(row["name"] or row["device_id"])
            for row in rows
        ], SHORT_DROPS_GROUP_NAMED)

    def _group_line(self, rows: list[dict[str, Any]]) -> str:
        """The alert when the row is added."""
        at = clock.time_text(dt_util.now())
        names = self._group_names(rows, area=True)
        if len(rows) == 1:
            return f"At {at}, {names} has short drop-outs. Check its signal, its power, and the router it connects through."
        return f"At {at}, {len(rows)} devices have short drop-outs: {names}. Look for something they have in common."

    def group_item_text(self) -> tuple[str, str]:
        """The row's summary and details (rules SIG-29, LIST-15)."""
        rows = self._group_rows() or self.flapping_list
        count = len(rows)
        if not rows:
            # Only inside the startup grace, before the devices are read.
            return SHORT_DROPS_GROUP_LABEL, "Several devices lost their connection for a few minutes and came back."
        names = self._group_names(rows)
        if count == 1:
            return f"{SHORT_DROPS_GROUP_LABEL}: 1 device", (
                f"{names} lost its connection for a few minutes and came back, twice or more in "
                f"{SHORT_DROP_HOURS} hours. Check its signal, its power, and the router it connects through."
            )
        return f"{SHORT_DROPS_GROUP_LABEL}: {count} devices", (
            f"{names} each lost their connection for a few minutes and came back, twice or more in "
            f"{SHORT_DROP_HOURS} hours. Look for something they have in common: {SHORT_DROP_CAUSES}."
        )

    def _flaps_withdrawn(self, device_id: str, record: dict[str, Any]) -> tuple[str, str] | None:
        """Why short drop-outs stopped being told though they did not end:
        the device was removed, set aside or muted. None for an end."""
        if record.get(DEV_REMOVED_SINCE) is not None:
            return ACTION_REMOVED, WITHDRAWN_REASON_REMOVED
        if device_id not in self._watched:
            return ACTION_SET_ASIDE, WITHDRAWN_REASON_SET_ASIDE
        if device_id in self._muted_devices or self._signal_muted(device_id):
            return ACTION_MUTED, WITHDRAWN_REASON_MUTED
        return None

    def is_flapping(self, device_id: str) -> bool:
        """Return whether a device has short drop-outs."""
        record = self.data[DATA_DEVICES].get(device_id)
        return isinstance(record, dict) and _number(record.get(DEV_FLAP_SINCE)) is not None

    def short_drop_waiting(self, device_id: str, since: Any, now: float) -> bool:
        """Whether a device that went unavailable at `since` is still
        inside the wait of a device with short drop-outs: its drop has
        not yet outlasted its limit (rules SIG-16, SIG-17)."""
        if not self.is_flapping(device_id):
            return False
        # Only while it is listed: a device muted for signal, or for
        # everything, is off the list, and its drop is not held (rule
        # SIG-17).
        if device_id in getattr(self, "_muted_devices", {}) or self._signal_muted(device_id):  # type: ignore[attr-defined]
            return False
        record = self.data[DATA_DEVICES].get(device_id)
        if not isinstance(record, dict):
            return False
        # When the device itself went, saved with the record (rule
        # UNAV-07), or the verdict's own moment.
        went = _number(record.get(DEV_DOWN_FROM))
        if went is None:
            went = _number(since)
        if went is None:
            return False
        limit = self._short_drop_limit(record)  # type: ignore[attr-defined]
        if limit is None:
            return False
        return now - went <= limit

    @property
    def flapping_list(self) -> list[dict[str, Any]]:
        """The devices with short drop-outs, for the pages and the brief. Muted devices are left out, as they are from every
        other problem; the Signal mute takes short drop-outs and the
        Unavailable mute does not (rule MUTE-06)."""
        rows = []
        now = dt_util.utcnow().timestamp()
        for device_id, record in self.data[DATA_DEVICES].items():
            if not isinstance(record, dict):
                continue
            since = _number(record.get(DEV_FLAP_SINCE))
            if since is None:
                continue
            if device_id not in self._watched or device_id in self._muted_devices:
                continue
            if self._signal_muted(device_id):
                continue
            count, _longest = self._recent_short_drops(device_id, now)
            rows.append({
                "device_id": device_id,
                "name": self._device_name(device_id),
                "since": since,
                "drops": count,
            })
        rows.sort(key=lambda row: row["since"])
        return rows

    def _recent_short_drops(self, device_id: str, now: float) -> tuple[int, float]:
        """How many short drops ended in the last 12 hours, and the
        longest: the same 12 hours that keep the device listed, so a
        listed device never reads none."""
        line = now - SHORT_DROP_HOURS * 3600.0
        drops = [
            back - went for went, back in self._short_drops_by_device().get(device_id, [])
            if back >= line
        ]
        return len(drops), max(drops, default=0.0)

    def short_drop_count_words(self, device_id: str) -> str:
        """The device page's words beside "Short drop-outs": "3 in the
        last 12 hours" (rule SIG-17)."""
        count, _longest = self._recent_short_drops(device_id, dt_util.utcnow().timestamp())
        return f"{count} in the last {SHORT_DROP_HOURS} hours"

    def short_drop_rows(self, moment: float | None = None) -> list[dict[str, Any]]:
        """The Short Drop-Outs section's rows, most drops first (rule
        BRIEF-19): each device that has them at `moment`, now by default,
        with how many in the 24 hours before it, the longest, the last,
        and which devices dropped at the same time.

        A day gone by is read again from the stored drops, which are kept
        SHORT_DROP_KEEP_DAYS, by the same rule."""
        at = dt_util.utcnow().timestamp() if moment is None else moment
        line = at - SHORT_DROP_DAY_HOURS * 3600.0
        by_device = {
            device_id: [drop for drop in drops if drop[1] <= at]
            for device_id, drops in self._short_drops_by_device().items()
            if device_id in self._watched
            and device_id not in self._muted_devices
            and not self._signal_muted(device_id)
        }
        listed = (
            [row["device_id"] for row in self.flapping_list]
            if moment is None
            else [device_id for device_id, drops in by_device.items() if _listed_at(drops, at)]
        )
        day = {
            device_id: [drop for drop in drops if drop[1] >= line]
            for device_id, drops in by_device.items()
        }
        rows = []
        for device_id in listed:
            drops = day.get(device_id) or []
            if not drops:
                continue
            rows.append({
                "device_id": device_id,
                "name": self._device_name(device_id),
                "network": self._integration_name_of(device_id),  # type: ignore[attr-defined]
                "times": len(drops),
                "longest": max(back - went for went, back in drops),
                "last": max(went for went, _back in drops),
                "with": self._dropped_with(device_id, drops, day),
            })
        rows.sort(key=lambda row: (-row["times"], str(row["name"]).lower()))
        return rows

    def _dropped_with(
        self,
        device_id: str,
        mine: list[tuple[float, float]],
        day: dict[str, list[tuple[float, float]]],
    ) -> str:
        """The devices that dropped at the same time as this one at least
        half the times it did, or "alone". Devices that drop together
        usually share a cause; one shared drop out of many is chance."""
        together = []
        for other, drops in day.items():
            if other == device_id:
                continue
            shared = sum(
                1 for went, _b in mine
                if any(abs(went - theirs) <= SHORT_DROP_TOGETHER_SECONDS for theirs, _o in drops)
            )
            if shared * 2 >= len(mine):
                together.append(str(self._device_name(other)))
        if not together:
            return "alone"
        together.sort(key=str.lower)
        named = together[:SHORT_DROP_WITH_NAMED]
        more = len(together) - len(named)
        return ", ".join(named) + (f" and {more} more" if more else "")

    def short_drops_known_at(self, moment: float) -> bool:
        """Whether the drops a past day's section needs are still kept."""
        kept_from = dt_util.utcnow().timestamp() - SHORT_DROP_KEEP_DAYS * 86400.0
        return moment - SHORT_DROP_DAY_HOURS * 3600.0 >= kept_from


def _listed_at(drops: list[tuple[float, float]], at: float) -> bool:
    """Whether these drops, oldest first, had the device listed at `at`:
    two within 12 hours list it, and 12 hours without one end it."""
    hold = SHORT_DROP_HOURS * 3600.0
    listed = False
    run: list[tuple[float, float]] = []
    for went, back in drops:
        if listed and went - run[-1][1] > hold:
            listed, run = False, []
        run = [drop for drop in run if listed or back - drop[0] <= hold]
        run.append((went, back))
        listed = listed or len(run) >= SHORT_DROPS_TO_START
    return listed and at - run[-1][1] <= hold
