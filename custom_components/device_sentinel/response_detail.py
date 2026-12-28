# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/response_detail.py, Version: 0.33.2 (2026-12-28)

"""Which entity of a device missed or was slow to carry out a command,
and the newest of those commands (rule SIG-30).

A block is {"entities": {registry id: [[day, commands, slow, missed]]},
"last": [[when, registry id, service, outcome, milliseconds]]}. Entities
are kept by registry id, so a renamed one keeps its rows. Plain
functions with no Home Assistant state, so the storage check can use the
same shape test the writer does.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .const import RESPONSE_LAST_KEEP, RESPONSE_WINDOW_DAYS

# How a command in the list ended.
MISSED = "missed"
SENT_AGAIN = "sent_again"
SLOW = "slow"
OUTCOMES = frozenset({MISSED, SENT_AGAIN, SLOW})

# A block of damaged storage cannot grow past these.
_ENTITIES_MAX = 200
_TEXT_MAX = 255


def _day(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2**53


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 2**53


def _text(value: Any) -> bool:
    return isinstance(value, str) and 0 < len(value) <= _TEXT_MAX


def _rows_ok(rows: Any) -> bool:
    if not isinstance(rows, list) or not 0 < len(rows) <= RESPONSE_WINDOW_DAYS:
        return False
    if not all(
        isinstance(row, list) and len(row) == 4 and _day(row[0]) is not None and all(_count(n) for n in row[1:])
        for row in rows
    ):
        return False
    days = [row[0] for row in rows]
    return days == sorted(set(days))


def _last_ok(row: Any) -> bool:
    return (
        isinstance(row, list) and len(row) == 5
        and _number(row[0]) and row[0] < 2**33
        and _text(row[1]) and _text(row[2])
        and isinstance(row[3], str) and row[3] in OUTCOMES
        and (row[4] is None or _number(row[4]))
    )


def detail_ok(block: Any) -> bool:
    """A device's detail block, or None (rule STOR-07)."""
    if block is None:
        return True
    if not isinstance(block, dict) or set(block) != {"entities", "last"}:
        return False
    entities, last = block["entities"], block["last"]
    if not isinstance(entities, dict) or len(entities) > _ENTITIES_MAX:
        return False
    if not all(_text(key) and _rows_ok(rows) for key, rows in entities.items()):
        return False
    return isinstance(last, list) and len(last) <= RESPONSE_LAST_KEEP and all(_last_ok(row) for row in last)


def window_start(today: str) -> str:
    """The first of the days added up, today being the last."""
    return (date.fromisoformat(today) - timedelta(days=RESPONSE_WINDOW_DAYS - 1)).isoformat()


def count_command(
    block: Any, day: str, entity: str, service: str, when: float, outcome: str | None, ms: float | None
) -> dict[str, Any]:
    """Count one command, `outcome` None when it was carried out in good
    time, and return the block."""
    if block is None or not detail_ok(block):
        block = {"entities": {}, "last": []}
    first = window_start(day)
    entities = block["entities"]
    if entity in entities or len(entities) < _ENTITIES_MAX:
        rows = entities.setdefault(entity, [])
        if not rows or rows[-1][0] != day:
            # The clock can step back over midnight: that day's row is
            # found, not written twice.
            held = next((row for row in rows if row[0] == day), None)
            if held is None:
                rows.append([day, 0, 0, 0])
                rows.sort(key=lambda row: row[0])
                held = next(row for row in rows if row[0] == day)
        else:
            held = rows[-1]
        held[1] += 1
        if outcome == SLOW:
            held[2] += 1
        elif outcome is not None:
            held[3] += 1
    # Entities not commanded for a week go here too.
    for key in list(entities):
        kept = [row for row in entities[key] if row[0] >= first][-RESPONSE_WINDOW_DAYS:]
        if kept:
            entities[key] = kept
        else:
            del entities[key]
    if outcome is not None:
        block["last"] = [*block["last"], [when, entity, service, outcome, ms]][-RESPONSE_LAST_KEEP:]
    return block


def entity_totals(block: Any, today: str) -> dict[str, dict[str, int]]:
    """Each entity's commands over the days added up."""
    if block is None or not detail_ok(block):
        return {}
    first = window_start(today)
    found = {}
    for key, rows in block["entities"].items():
        kept = [row for row in rows if first <= row[0] <= today]
        if kept:
            found[key] = {
                "commands": sum(row[1] for row in kept),
                "slow": sum(row[2] for row in kept),
                "missed": sum(row[3] for row in kept),
            }
    return found
