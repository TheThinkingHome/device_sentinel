# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/recommendation_steps.py, Version: 0.32.5 (2026-12-21)

"""A new install's recommendations, given in steps (rule REC-16).

A house that installs Device Sentinel gets its setup recommendations a
step at a time over its first two weeks, so the first visit is not a
wall of cards. Each step holds certain cards and written lines. A step
opens on its day once every step before it is finished or skipped, and
on the last day every step is open. A problem, as opposed to a part of
setting up, is never held back: it has no step.

A step is finished when none of its recommendations is left
unacknowledged, and skipped when the person acknowledges the step's
own card, which acknowledges every card and line in it. A step once
open stays open. "Show all recommendations" opens every step for the
house. A house that already ran Device Sentinel before steps existed
sees everything, as before.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from .const import DATA_RECOMMENDATION_STEPS, LOGGER

# The day every step is open, counting the install day as day 1.
STEPS_LAST_DAY = 14

# Each step: its number, the day it may open, its title and words, and
# the device cards (by kind) and written lines (by the start of their
# key) it holds.
RECOMMENDATION_STEPS: tuple[dict[str, Any], ...] = (
    {
        "number": 1, "day": 1,
        "title": "Turn On the Sensors Home Assistant Switched Off by Default",
        "words": (
            "Device Sentinel needs last seen, battery and signal sensors turned on in order to "
            "detect when a device has stopped reporting, its battery is running low, or when a "
            "device's signal is poor. When a device is added to Home Assistant, some of these "
            "are switched off by default. We need them turned on for Device Sentinel to work at "
            "its best."
        ),
        "cards": ("switch_on_to_watch", "last_seen", "battery_off", "node_status_off", "hub_link_off", "signal_off",
                  "voltage_off"),
        "lines": ("z2m_availability",),
    },
    {
        "number": 2, "day": 1,
        "title": "Enable Wi-Fi Detection",
        "words": (
            "Device Sentinel hears a Wi-Fi outage best through your server's own Wi-Fi adapter. "
            "Answer the question at the top of the Networks tab."
        ),
        "cards": (),
        "lines": (),
        # The Networks tab's Wi-Fi adapter card, while it asks (rule DASH-23).
        "adapter_card": True,
    },
    {
        "number": 3, "day": 3,
        "title": "Exclude Integrations That Aren't Hardware",
        "words": (
            "By day 3, Device Sentinel has been watching your integrations for a few days and "
            "can make recommendations to eliminate some of the noise. Some integrations are "
            "service or helper integrations and have no hardware of their own. Watching these "
            "has no value, and the proper thing to do is exclude them."
        ),
        "cards": (),
        "lines": ("offer:", "router:", "noisy:"),
    },
    {
        "number": 4, "day": 7,
        "title": "Set Each Device's Battery or Power Source",
        "words": (
            "Device Sentinel reads most of your devices' battery types from the Battery Notes "
            "library. Mains power (110V AC) can't always be detected, and not all battery "
            "devices are in the Battery Notes library. Entering your devices' power "
            "information now will help Device Sentinel give you accurate recommendations and "
            "alerts."
        ),
        "cards": ("power", "other_power"),
        "lines": (),
    },
    {
        "number": 5, "day": STEPS_LAST_DAY,
        "title": "Everything Else",
        "words": (
            "Enter your missing device types, areas and names for easier sorting and better "
            "descriptions in alerts and recommendations."
        ),
        "cards": ("type", "mixed_types", "area", "names"),
        "lines": (),
    },
)
STEP_COUNT = len(RECOMMENDATION_STEPS)


def step_of_card(kind: str) -> int | None:
    """The step a device card belongs to, or None for one never held."""
    for step in RECOMMENDATION_STEPS:
        if kind in step["cards"]:
            return int(step["number"])
    return None


def step_of_line(key: str) -> int | None:
    """The step a written line belongs to, or None for one never held."""
    for step in RECOMMENDATION_STEPS:
        for start in step["lines"]:
            if key == start or (start.endswith(":") and key.startswith(start)):
                return int(step["number"])
    return None


def new_steps_record(now: datetime | None) -> dict[str, Any]:
    """The record a house starts with: steps from now for a new install,
    none for one that ran Device Sentinel before steps existed."""
    return {"from": now.isoformat() if now else None, "all": False, "skipped": [], "reached": 1}


class RecommendationStepsMixin:
    """The steps on the Recommendations tab, for the coordinator."""

    def _steps_record(self) -> dict[str, Any]:
        """The stored record, each field read with care (rule STOR-09).
        A missing or damaged record means no steps."""
        raw = self.data.get(DATA_RECOMMENDATION_STEPS)  # type: ignore[attr-defined]
        if not isinstance(raw, dict):
            return new_steps_record(None)
        start = raw.get("from")
        if not isinstance(start, str) or dt_util.parse_datetime(start) is None:
            start = None
        skipped = raw.get("skipped")
        reached = raw.get("reached")
        return {
            "from": start,
            "all": raw.get("all") is True,
            "skipped": sorted({n for n in skipped if isinstance(n, int) and not isinstance(n, bool)
                               and 1 <= n <= STEP_COUNT}) if isinstance(skipped, list) else [],
            "reached": reached if isinstance(reached, int) and not isinstance(reached, bool)
            and 1 <= reached <= STEP_COUNT else 1,
        }

    def steps_day(self, now: datetime | None = None) -> int | None:
        """Today's day of the steps, the install day being day 1, or None
        for a house without steps."""
        start = self._steps_record()["from"]
        if start is None:
            return None
        began = dt_util.parse_datetime(start)
        if began is None:
            return None
        today = dt_util.as_local(now or dt_util.utcnow()).date()
        return max(1, (today - dt_util.as_local(began).date()).days + 1)

    def _steps_state(
        self, lines: list[dict[str, Any]], cards: list[dict[str, Any]], now: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Each step's members, what is left in it, and how far the steps
        have come. None for a house without steps."""
        day = self.steps_day(now)
        if day is None:
            return None
        record = self._steps_record()
        left = {step["number"]: 0 for step in RECOMMENDATION_STEPS}
        members = {step["number"]: 0 for step in RECOMMENDATION_STEPS}
        for line in lines:
            number = step_of_line(str(line.get("key", "")))
            if number is not None:
                members[number] += 1
                if not line.get("acknowledged"):
                    left[number] += 1
        for card in cards:
            number = step_of_card(str(card.get("kind", "")))
            if number is not None:
                members[number] += 1
                if not card.get("card_acknowledged") and any(
                    not row.get("acknowledged") for row in card.get("devices") or []
                ):
                    left[number] += 1
        # The Wi-Fi adapter card belongs to its step while it asks; a No
        # answers it (rules DASH-23, REC-16).
        if getattr(self, "_adapter_card_seen", None) and (self._adapter_card_seen or {}).get("case"):
            for step in RECOMMENDATION_STEPS:
                if step.get("adapter_card"):
                    members[step["number"]] += 1
                    if not (self._adapter_card_seen or {}).get("declined"):
                        left[step["number"]] += 1
        skipped = set(record["skipped"])
        finished = {n: left[n] == 0 or n in skipped for n in left}
        # A step opens on its day once each step before it is finished,
        # and never closes again (rule REC-16).
        reached = record["reached"]
        while reached < STEP_COUNT:
            following = RECOMMENDATION_STEPS[reached]
            if day < following["day"] or not all(finished[n] for n in range(1, reached + 1)):
                break
            reached += 1
        everything = record["all"] or day >= STEPS_LAST_DAY
        opened = {n for n in left if everything or n <= reached}
        return {"day": day, "record": record, "left": left, "members": members,
                "finished": finished, "skipped": skipped, "reached": reached, "open": opened,
                "everything": everything}

    def mark_held(
        self, lines: list[dict[str, Any]], cards: list[dict[str, Any]], now: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Mark each line and card with its step and whether it is held
        back, and return the steps for the tab, or None when it shows no
        steps (rule REC-16)."""
        state = self._steps_state(lines, cards, now)
        for line in lines:
            number = step_of_line(str(line.get("key", "")))
            line["step"] = number
            line["held"] = bool(state and number is not None and number not in state["open"])
        for card in cards:
            number = step_of_card(str(card.get("kind", "")))
            card["step"] = number
            card["held"] = bool(state and number is not None and number not in state["open"])
        if state is None:
            return None
        current = next((n for n in range(1, STEP_COUNT + 1)
                        if n in state["open"] and not state["finished"][n]), None)
        steps = [{
            "number": step["number"],
            "title": step["title"],
            "words": step["words"],
            "day": step["day"],
            "open": step["number"] in state["open"],
            "left": state["left"][step["number"]],
            "empty": state["members"][step["number"]] == 0,
            "skipped": step["number"] in state["skipped"],
            "finished": state["finished"][step["number"]],
            "current": step["number"] == current,
            # Its question is on the Networks tab, not below (rule DASH-23).
            "networks": bool(step.get("adapter_card")),
        } for step in RECOMMENDATION_STEPS]
        # The steps card shows through the last day, while a step is
        # left, unless the person chose to see everything.
        shown = (not state["record"]["all"] and state["day"] <= STEPS_LAST_DAY
                 and not all(state["finished"].values()))
        return {"day": state["day"], "last_day": STEPS_LAST_DAY, "all": state["record"]["all"],
                "shown": shown, "steps": steps, "reached": state["reached"]}

    def _steps_write(self, record: dict[str, Any]) -> None:
        """Keep the record and save it soon."""
        self.data[DATA_RECOMMENDATION_STEPS] = record  # type: ignore[attr-defined]
        self.hass.async_create_task(self._save_now())  # type: ignore[attr-defined]

    def advance_recommendation_steps(self, lines: list[dict[str, Any]], cards: list[dict[str, Any]]) -> None:
        """Keep how far the steps have come, so a step once open stays
        open when a new card joins an earlier one. On Home Assistant's
        own thread only."""
        state = self._steps_state(lines, cards)
        if state is None or state["reached"] == state["record"]["reached"]:
            return
        record = dict(state["record"])
        record["reached"] = state["reached"]
        self._steps_write(record)

    def set_recommendation_steps_all(self, on: bool) -> None:
        """Show every recommendation at once, or go back to the steps."""
        record = self._steps_record()
        if record["from"] is None:
            raise ValueError("This house has no recommendation steps")
        if record["all"] == on:
            return
        record["all"] = on
        self._steps_write(record)
        self._mark_changed()  # type: ignore[attr-defined]

    def set_recommendation_step_ack(self, number: int, on: bool) -> None:
        """Skip a step by acknowledging its card, which acknowledges each
        card and line in it; unticking takes them back (rule REC-16)."""
        record = self._steps_record()
        if record["from"] is None or not 1 <= number <= STEP_COUNT:
            raise ValueError("That step is not shown")
        acks = self._acks()  # type: ignore[attr-defined]
        lines = self.recommendation_lines()  # type: ignore[attr-defined]
        cards = self.device_recommendations()  # type: ignore[attr-defined]
        for line in lines:
            if step_of_line(str(line["key"])) == number:
                acks.setdefault("lines", {})[line["key"]] = on
        for card in cards:
            if step_of_card(str(card["kind"])) == number:
                if on:
                    acks.setdefault("cards", {})[card["kind"]] = True
                else:
                    acks.setdefault("cards", {}).pop(card["kind"], None)
        skipped = set(record["skipped"])
        if on:
            skipped.add(number)
        else:
            skipped.discard(number)
        record["skipped"] = sorted(skipped)
        self._steps_write(record)
        self._answers_save()  # type: ignore[attr-defined]
        self._mark_changed()  # type: ignore[attr-defined]
        LOGGER.debug("Device Sentinel: recommendation step %s %s", number, "skipped" if on else "taken back")
