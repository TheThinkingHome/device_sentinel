# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: problem_text.py, Version: 0.33.0 (2026-12-27)

"""What a Problem List item says: its reason and its details.

A person looking down the list wants the one thing that put each device
on it, so every item leads with a short reason, "Dead battery" or
"Unavailable", for the worst of its problems (rule LIST-15). What else
is known follows as details, in whole sentences. The dashboard, the
Daily Brief and Home Assistant's to-do list all read both from here.

A phone alert keeps the brief's own sentence (rule NOTE-01).
"""

from __future__ import annotations

from typing import Any

from homeassistant.util import dt as dt_util

from .battery_level import WEAK_SWINGS, level_text
from .const import (
    BROKER_LABEL,
    DATA_DEVICES,
    DEV_BATTERY_VALUE,
    DEV_SIGNAL_VALUE,
    SHORT_DROPS_GROUP,
    SHORT_DROPS_GROUP_LABEL,
    STACK_DISPLAY_NAMES,
    TODO_DESCRIPTION,
    TODO_DEVICE_ID,
    TODO_KIND_FALLING_BATTERY,
    TODO_KIND_FAMILIES,
    TODO_KIND_FROZEN,
    TODO_KIND_LOW_BATTERY,
    TODO_KIND_NEVER_REPORTED,
    TODO_KIND_RAILED_SIGNAL,
    TODO_KIND_SEVERITY,
    TODO_KIND_UNAVAILABLE,
    TODO_KIND_UNKNOWN,
    TODO_KINDS,
    TODO_SORT_NAME,
    TODO_SUMMARY,
    UPSTREAM_KIND,
    WIFI_KEY,
)
from .durations import compact_span
from .report_battery import battery_stopped

# A device that is not working, or one that works and needs attention.
TONE_BAD = "bad"
TONE_WARN = "warn"

REASON_HUB = "Hub down"
REASON_NETWORK = "Network down"
REASON_BROKER = "Broker down"
REASON_INTEGRATION = "Integration down"
REASON_STALLED = "Stopped updating"
REASON_DEAD = "Dead battery"
REASON_POSSIBLY_DEAD = "Possible dead battery"
REASON_RECOVERING = "Recovering"
REASON_DROPS = SHORT_DROPS_GROUP_LABEL

_KIND_REASON = {
    TODO_KIND_FROZEN: "Stopped reporting",
    TODO_KIND_UNAVAILABLE: "Unavailable",
    # Home Assistant holds no value for it: it cannot be used either way.
    TODO_KIND_UNKNOWN: "Unavailable",
    TODO_KIND_NEVER_REPORTED: "Never reported",
    TODO_KIND_LOW_BATTERY: "Low battery",
    TODO_KIND_FALLING_BATTERY: "Battery falling",
    TODO_KIND_RAILED_SIGNAL: "Signal railed",
}

# Worst first: the order the REASON column sorts in.
REASON_ORDER = (
    REASON_HUB,
    REASON_NETWORK,
    REASON_BROKER,
    REASON_INTEGRATION,
    REASON_STALLED,
    REASON_DEAD,
    REASON_POSSIBLY_DEAD,
    "Stopped reporting",
    "Unavailable",
    "Never reported",
    REASON_RECOVERING,
    "Low battery",
    "Battery falling",
    REASON_DROPS,
    "Signal railed",
)

_WARNING_REASONS = frozenset(
    (REASON_RECOVERING, "Low battery", "Battery falling", REASON_DROPS, "Signal railed")
)


def reason_tone(reason: str) -> str:
    """Red for a device that is not working, amber for one that is."""
    return TONE_WARN if reason in _WARNING_REASONS else TONE_BAD


def _in_order(kinds: Any) -> list[str]:
    """An item's kinds, worst first."""
    return [kind for kind in TODO_KIND_SEVERITY if kind in (kinds or {}) and kind in _KIND_REASON]


def _down(kind: str) -> bool:
    return TODO_KIND_FAMILIES.get(kind) == "down"


class ProblemTextMixin:
    """The words of a Problem List item."""

    # ---------------------------------------------------------- the reason

    def _battery_dead(self, device_id: str | None, kinds: Any) -> bool:
        """Whether a silent device's battery is taken as empty: it was low,
        and the device has been unavailable or frozen for two days or more
        (rules BAT-15, LIST-15)."""
        if device_id is None or TODO_KIND_LOW_BATTERY not in (kinds or {}):
            return False
        if not any(kind in kinds for kind in (TODO_KIND_FROZEN, TODO_KIND_UNAVAILABLE)):
            return False
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
        return isinstance(record, dict) and battery_stopped(record, dt_util.utcnow().timestamp())

    def _battery_possibly_dead(self, device_id: str | None, kinds: Any) -> bool:
        """Whether a low battery is the likely cause of a device's silence,
        in the two days before it is taken as empty: it was low, and then
        the device froze or went unavailable. Not while its hub is down,
        or is back and its devices are reconnecting (rule LIST-15)."""
        if device_id is None or TODO_KIND_LOW_BATTERY not in (kinds or {}):
            return False
        if not any(kind in kinds for kind in (TODO_KIND_FROZEN, TODO_KIND_UNAVAILABLE)):
            return False
        if self.hub_problem_words(device_id) or self.hub_return_words(device_id):  # type: ignore[attr-defined]
            return False
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
        if isinstance(record, dict) and self.reads_renewed(device_id, record.get(DEV_BATTERY_VALUE)):  # type: ignore[attr-defined]
            # A new battery's level came in before it went.
            return False
        return not self._battery_dead(device_id, kinds)

    def _upstream_reason(self, name: str) -> str:
        """The reason of a row that stands in for its devices."""
        if name == SHORT_DROPS_GROUP:
            return REASON_DROPS
        if name == WIFI_KEY:
            return REASON_NETWORK if self.wifi_recovering_at is None else REASON_RECOVERING  # type: ignore[attr-defined]
        if self.integration_stalled(name):  # type: ignore[attr-defined]
            return REASON_STALLED
        if self.upstream_recovering_at(name) is not None:  # type: ignore[attr-defined]
            return REASON_RECOVERING
        if name == BROKER_LABEL:
            return REASON_BROKER
        return REASON_NETWORK if name in self._stacks or name in self._bridge_readers else REASON_INTEGRATION  # type: ignore[attr-defined]

    def _upstream_label(self, name: str) -> str:
        """The name of what went down, as its row shows it; for short
        drop-outs, how many devices have them (rule SIG-29)."""
        if name == SHORT_DROPS_GROUP:
            count = self.group_count()  # type: ignore[attr-defined]
            return "1 device" if count == 1 else f"{count} devices"
        if name in STACK_DISPLAY_NAMES or name == BROKER_LABEL:
            return STACK_DISPLAY_NAMES.get(name, name)
        return self._integration_title(name) or name  # type: ignore[attr-defined]

    def problem_reasons(self, device_id: str | None, kinds: Any) -> list[tuple[str, str]]:
        """Each reason an item stands for with the kind that gives it,
        worst first. A dead battery, or a possible one, is one reason for
        two kinds."""
        found: list[tuple[str, str]] = []
        dead = self._battery_dead(device_id, kinds)
        possible = self._battery_possibly_dead(device_id, kinds)
        for kind in _in_order(kinds):
            reason = _KIND_REASON[kind]
            if (dead or possible) and kind in (TODO_KIND_FROZEN, TODO_KIND_UNAVAILABLE):
                reason = REASON_DEAD if dead else REASON_POSSIBLY_DEAD
            elif (dead or possible) and kind == TODO_KIND_LOW_BATTERY:
                continue
            elif kind == TODO_KIND_UNAVAILABLE and self.hub_problem_words(device_id):  # type: ignore[attr-defined]
                reason = REASON_HUB
            if reason not in [said for said, _kind in found]:
                found.append((reason, kind))
        return found

    # --------------------------------------------------------- the details

    def _battery_buy(self, device_id: str | None) -> str:
        """"2× AAA", or "its battery" where the type is not known."""
        words = self.power_text(device_id) if device_id is not None else None  # type: ignore[attr-defined]
        power = self.power_of(device_id) if device_id is not None else None  # type: ignore[attr-defined]
        named = words and power and power.get("kind") == "battery" and power.get("type") != "Rechargeable"
        return str(words) if named else "its battery"

    def _low_sentences(self, device_id: str | None, level: Any, since: Any) -> list[str]:
        """A battery that crossed its threshold, on a device still heard."""
        shown = self.battery_level_words(device_id, level) if level is not None else ""  # type: ignore[attr-defined]
        reading, swing = self.battery_reading_words(device_id) if device_id is not None else ("", False)  # type: ignore[attr-defined]
        # Below the threshold is why it is listed; what is new here is
        # where the level is going.
        state = reading
        for lead in ("Below the threshold", "Crossed the threshold"):
            state = state.removeprefix(lead)
        state = state.removeprefix(",").strip()
        for joint in ("and ", "but "):
            state = state.removeprefix(joint)
        if self.reads_renewed(device_id, level):  # type: ignore[attr-defined]
            # A new or charged battery, in the minute before its item goes
            # (rules BAT-03, LIST-06).
            return [
                self._crossed_sentence(device_id, since),
                f"It reads {shown} now, so its battery looks replaced or recharged.",
            ]
        if self.reads_above(device_id, level):  # type: ignore[attr-defined]
            # Its threshold first, then the level: 20% beside a 10%
            # threshold looks like a mistake until the drop is told.
            return [
                self._crossed_sentence(device_id, since),
                f"It reads {shown} now{WEAK_SWINGS}.",
                *([f"It is {state[:1].lower()}{state[1:]}."] if state else []),
                f"Replace or recharge {self._battery_buy(device_id)}.",
            ]
        said = f"Battery {shown}" if shown else "Battery low"
        return [
            f"{said}, {state[:1].lower()}{state[1:]}." if state else f"{said}.",
            self._crossed_sentence(device_id, since),
            *(["Its readings swing widely."] if swing else []),
            f"Replace or recharge {self._battery_buy(device_id)}.",
        ]

    def _crossed_sentence(self, device_id: str | None, since: Any) -> str:
        day = self._low_crossed_day(since)  # type: ignore[attr-defined]
        return f"It {self.crossed_words(device_id, f'on {day}' if day else '')}."  # type: ignore[attr-defined]

    def _falling_sentences(self, device_id: str | None, level: Any, left: str | None) -> list[str]:
        """A battery falling and speeding up, or a coin cell's voltage."""
        clause = left or "falling and speeding up"
        if clause.startswith("voltage"):
            said = f"Battery {clause}."
        else:
            shown = level_text(level)
            head, joint, end = clause.partition(", ")
            said = f"Battery {shown}, {head}." if shown else f"Battery {head}."
            if joint:
                said += f" {end[:1].upper()}{end[1:]}."
        buy = self._battery_buy(device_id)
        return [said] + ([f"It takes {buy}."] if buy != "its battery" else [])

    def _silent_sentences(
        self, device_id: str | None, kind: str, since: Any, dated: bool, led: bool = False
    ) -> list[str]:
        """A device that is not reporting. `dated` says when, for a place
        that shows no time beside it. `led` is the problem the reason
        beside the details names: where nothing more is known than that
        reason, nothing is said again (rule LIST-15)."""
        when = self._plausible_time(since) if dated else None  # type: ignore[attr-defined]
        if kind == TODO_KIND_NEVER_REPORTED:
            if when:
                return [f"Never reported, discovered {when}."]
            return [] if led else ["It has never reported since Device Sentinel first saw it."]
        if kind == TODO_KIND_UNKNOWN:
            return [f"Unknown since {when}." if when else "Home Assistant has no reading for it."]
        if kind == TODO_KIND_UNAVAILABLE:
            hub = self.hub_problem_line(device_id, when) if device_id is not None else None  # type: ignore[attr-defined]
            if hub:
                if when:
                    return [hub]
                count = len(self.hub_members(device_id))  # type: ignore[attr-defined]
                devices = "The device it controls" if count == 1 else f"The {count} devices it controls"
                return [f"{devices} can't be reached until it is back."]
            said = [f"Unavailable since {when}."] if when else [] if led else ["Home Assistant shows it as unavailable."]
            back = self.hub_return_words(device_id)  # type: ignore[attr-defined]
            if back:
                # "its hub came back at 11:55; it may be slow to reconnect"
                tail = back.removeprefix("unavailable, ")
                said.append(f"{tail[:1].upper()}{tail[1:]}.")
            return said
        said = [f"Stopped reporting on {when}."] if when else []
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
        rhythm = self._rhythm_in_use(record) if isinstance(record, dict) else None  # type: ignore[attr-defined]
        if rhythm:
            said.append(f"It normally reports within {compact_span(float(rhythm))}.")
        return said or ([] if led else ["It stopped reporting."])

    def _dead_sentences(
        self, device_id: str | None, kind: str, kinds: dict[str, Any], level: Any, dated: bool
    ) -> list[str]:
        """A device that went silent with its battery low."""
        when = self._plausible_time(kinds.get(kind)) if dated else None  # type: ignore[attr-defined]
        said = "Unavailable" if kind == TODO_KIND_UNAVAILABLE else "Stopped reporting"
        if when:
            said += f" since {when}," if kind == TODO_KIND_UNAVAILABLE else f" on {when},"
        shown = self.battery_level_words(device_id, level) if level is not None else ""  # type: ignore[attr-defined]
        return [
            f"{said} with its battery at {shown}." if shown else f"{said} with its battery low.",
            self._crossed_sentence(device_id, kinds.get(TODO_KIND_LOW_BATTERY)),
            f"Replace or recharge {self._battery_buy(device_id)}.",
        ]

    def _check_battery(self, device_id: str | None) -> str:
        """What to do about a battery that may be empty: "check and replace
        3× AA", or no type where it is not known or is rechargeable."""
        buy = self._battery_buy(device_id)
        return "check its battery, and replace or recharge it" if buy == "its battery" else f"check and replace {buy}"

    def _possible_sentences(
        self, device_id: str | None, kind: str, kinds: dict[str, Any], level: Any, dated: bool
    ) -> list[str]:
        """A device that went silent with its battery low, in the first two
        days: the level is the last one the device reported."""
        when = self._plausible_time(kinds.get(kind)) if dated else None  # type: ignore[attr-defined]
        away = kind == TODO_KIND_UNAVAILABLE
        lead = [] if not when else [f"Unavailable since {when}." if away else f"Stopped reporting on {when}."]
        went = "" if when else " when it became unavailable" if away else " when it stopped reporting"
        shown = self.battery_level_words(device_id, level) if level is not None else ""  # type: ignore[attr-defined]
        if shown and self.reads_above(device_id, level):  # type: ignore[attr-defined]
            crossed = self._crossed_sentence(device_id, kinds.get(TODO_KIND_LOW_BATTERY)).removeprefix("It ").rstrip(".")
            said = f"Its battery {crossed}, and was at {shown}{went}."
        else:
            said = f"Its battery was at {shown}{went}." if shown else f"Its battery was low{went}."
        todo = self._check_battery(device_id)
        return [*lead, said, f"{todo[:1].upper()}{todo[1:]}."]

    def possible_battery_tail(self, device_id: str, kind: str) -> str | None:
        """What a phone alert adds when a device goes silent with its
        battery low: "Its battery was at 7%: check and replace 2× AAA."
        (rules LIST-15, NOTE-10)."""
        item = next(
            (row for row in self.todo_items if row.get(TODO_DEVICE_ID) == device_id), None  # type: ignore[attr-defined]
        )
        kinds = {**((item or {}).get(TODO_KINDS) or {}), kind: None}
        if not self._battery_possibly_dead(device_id, kinds) and not self._battery_dead(device_id, kinds):
            return None
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id) or {}  # type: ignore[attr-defined]
        shown = self.battery_level_words(device_id, record.get(DEV_BATTERY_VALUE))  # type: ignore[attr-defined]
        said = f"Its battery was at {shown}" if shown else "Its battery was low"
        return f"{said}: {self._check_battery(device_id)}."

    def problem_details(
        self,
        device_id: str | None,
        kinds: dict[str, Any],
        level: Any,
        left: str | None = None,
        *,
        dated: bool = False,
    ) -> str:
        """An item's details, in whole sentences, worst problem first."""
        lines: list[str] = []
        order = _in_order(kinds)
        dead = self._battery_dead(device_id, kinds)
        possible = self._battery_possibly_dead(device_id, kinds)
        told_dead = False
        for kind in order:
            since = kinds.get(kind)
            if (dead or possible) and kind in (TODO_KIND_FROZEN, TODO_KIND_UNAVAILABLE):
                if not told_dead:
                    say = self._dead_sentences if dead else self._possible_sentences
                    lines += say(device_id, kind, kinds, level, dated)
                told_dead = True
            elif _down(kind):
                lines += self._silent_sentences(device_id, kind, since, dated, kind == order[0])
                if kind == TODO_KIND_UNAVAILABLE and device_id is not None:
                    # Its alert waits for its hub, and the item may still
                    # go under the hub's (rule STACK-22).
                    note = self.hub_wait_words(device_id, since, dt_util.utcnow().timestamp())  # type: ignore[attr-defined]
                    if note:
                        lines.append(note)
            elif kind == TODO_KIND_LOW_BATTERY:
                if not dead and not possible:
                    lines += self._low_sentences(device_id, level, since)
            elif kind == TODO_KIND_FALLING_BATTERY:
                if TODO_KIND_LOW_BATTERY not in order:
                    lines += self._falling_sentences(device_id, level, left)
            elif kind == TODO_KIND_RAILED_SIGNAL:
                lines.append(self._railed_sentence(device_id))
        # What the stack says about the same device, where it can say
        # anything. A second opinion rather than the verdict: it confirms
        # or it doubts, and never changes what stands above it (rule
        # STACK-03).
        if device_id is not None and any(_down(kind) for kind in order):
            phrase = self.reachability_phrase(device_id)  # type: ignore[attr-defined]
            if phrase:
                lines.append(phrase)
        # No line says the device runs on a battery (rule NOTE-10).
        return " ".join(lines)

    def _railed_sentence(self, device_id: str | None) -> str:
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
        value = record.get(DEV_SIGNAL_VALUE) if isinstance(record, dict) else None
        at = f" at {value:g}" if isinstance(value, (int, float)) and not isinstance(value, bool) else ""
        return (
            f"Its signal reading has been stuck{at} for three days or more, "
            f"so its signal is not being measured."
        )

    # ------------------------------------------------------------ the item

    def _problem_item_text(
        self,
        name: str,
        kinds: dict[str, float | None],
        level: Any,
        left: str | None = None,
        device_id: str | None = None,
    ) -> tuple[str, str]:
        """The summary and description of one to-do item (rule LIST-15).

        "Door 2nd Bedroom: Dead battery", and under it the details with
        when each problem began, since a to-do card shows no time of its
        own there. An upstream's row says what went down and counts what
        went with it (rule UP-11).
        """
        if UPSTREAM_KIND in kinds:
            return self._upstream_item_text(name, kinds, level)  # type: ignore[attr-defined]
        reasons = self.problem_reasons(device_id, kinds)
        reason = reasons[0][0] if reasons else "Needs attention"
        return f"{name}: {reason}", self.problem_details(device_id, kinds, level, left, dated=True)

    def problem_view(self, item: dict[str, Any], lefts: dict[str, str | None] | None = None) -> dict[str, Any]:
        """One item as the dashboard and the brief show it: its name,
        reason, tone, details, and when the problem it names began (rules
        LIST-10, LIST-15). `lefts` is each falling battery's clause, read
        once for a whole list."""
        device_id = item.get(TODO_DEVICE_ID)
        kinds = item.get(TODO_KINDS) or {}
        name = item.get(TODO_SORT_NAME) or ""
        if UPSTREAM_KIND in kinds:
            key = str(device_id or "").removeprefix("upstream:") or name
            reason, kind = self._upstream_reason(key), UPSTREAM_KIND
            name = self._upstream_label(key)
            details = item.get(TODO_DESCRIPTION) or item.get(TODO_SUMMARY) or ""
        else:
            reasons = self.problem_reasons(device_id, kinds)
            reason, kind = reasons[0] if reasons else ("Needs attention", "")
            record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
            level = record.get(DEV_BATTERY_VALUE) if isinstance(record, dict) else None
            left = (self.falling_clauses() if lefts is None else lefts).get(str(device_id))
            details = self.problem_details(device_id, kinds, level, left)
        return {
            "name": name,
            "reason": reason,
            "tone": reason_tone(reason),
            "rank": REASON_ORDER.index(reason) if reason in REASON_ORDER else len(REASON_ORDER),
            "details": details,
            "kind": kind,
            "since": self._began_of(kinds, kind),
        }

    def falling_clauses(self) -> dict[str, str | None]:
        """Each falling battery's clause, by device."""
        return {
            row["device_id"]: row.get("words")
            for row in self.battery_falling_list  # type: ignore[attr-defined]
        }

    @staticmethod
    def _began_of(kinds: Any, kind: str) -> float | None:
        """When the problem an item names began; the oldest of its
        problems where that one carries no time (rule LIST-10)."""
        def moment(value: Any) -> float | None:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return None
            return float(value)

        own = moment((kinds or {}).get(kind))
        if own is not None:
            return own
        return min((at for value in (kinds or {}).values() if (at := moment(value)) is not None), default=None)
