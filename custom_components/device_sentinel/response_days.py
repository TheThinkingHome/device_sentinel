# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/response_days.py, Version: 0.33.5 (2026-12-29)

"""A device's response figures: the day in progress, the day rows, and
the normal and slow judgments read from them (rules SIG-23, SIG-24).

Plain functions with no Home Assistant state, so the storage check can
use the same shape test the follower writes to.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .const import (
    RESPONSE_DAY_MIN_CONFIRMED,
    RESPONSE_DAYS_KEEP,
    RESPONSE_LEARN_COMMANDS,
    RESPONSE_LEARN_DAYS,
    RESPONSE_NORMAL_DAYS,
    RESPONSE_SLOW_DAY_COUNT,
    RESPONSE_SLOW_EXTRA_MS,
    RESPONSE_SLOW_FACTOR,
)
from .psquare import psquare_read, psquare_state_ok

# A day row: day, usual ms, slowest ms, commands, confirmed, slow, no response.
ROW_LENGTH = 7
ROW_DAY, ROW_USUAL, ROW_MAX, ROW_COMMANDS, ROW_CONFIRMED, ROW_SLOW, ROW_NONE = range(7)


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and abs(value) != float("inf")


def _count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _day_ok(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def row_ok(row: Any) -> bool:
    """One day row as the fold writes it."""
    if not isinstance(row, list) or len(row) != ROW_LENGTH:
        return False
    if not _day_ok(row[ROW_DAY]):
        return False
    for index in (ROW_USUAL, ROW_MAX):
        if row[index] is not None and not (_number(row[index]) and row[index] >= 0):
            return False
    return all(_count(row[index]) for index in (ROW_COMMANDS, ROW_CONFIRMED, ROW_SLOW, ROW_NONE))


def today_ok(today: Any) -> bool:
    """The day in progress as the follower writes it."""
    if not isinstance(today, dict):
        return False
    if set(today) != {"day", "p50", "max", "n", "ok", "slow", "none"}:
        return False
    if not _day_ok(today["day"]):
        return False
    if today["p50"] is not None and not (
        isinstance(today["p50"], list) and all(_number(x) for x in today["p50"]) and psquare_state_ok(today["p50"])
    ):
        return False
    if today["max"] is not None and not (_number(today["max"]) and today["max"] >= 0):
        return False
    return all(_count(today[key]) for key in ("n", "ok", "slow", "none"))


def block_ok(block: Any) -> bool:
    """A device's response block, or None (rule STOR-07)."""
    if block is None:
        return True
    if not isinstance(block, dict) or set(block) != {"today", "days"}:
        return False
    if not today_ok(block["today"]):
        return False
    days = block["days"]
    if not isinstance(days, list) or len(days) > RESPONSE_DAYS_KEEP:
        return False
    if not all(row_ok(row) for row in days):
        return False
    stamps = [row[ROW_DAY] for row in days]
    return stamps == sorted(set(stamps))


def _new_today(day: str) -> dict[str, Any]:
    return {"day": day, "p50": None, "max": None, "n": 0, "ok": 0, "slow": 0, "none": 0}


def new_block(day: str) -> dict[str, Any]:
    return {"today": _new_today(day), "days": []}


# An older row, out of the block: day, usual ms, commands, slow, no response.
OLDER_LENGTH = 5
OLDER_DAY, OLDER_USUAL, OLDER_COMMANDS, OLDER_SLOW, OLDER_NONE = range(5)


def older_row_ok(row: Any) -> bool:
    """One row of a device's older days (rule SIG-24)."""
    return (
        isinstance(row, list) and len(row) == OLDER_LENGTH and _day_ok(row[OLDER_DAY])
        and (row[OLDER_USUAL] is None or (_number(row[OLDER_USUAL]) and row[OLDER_USUAL] >= 0))
        and all(_count(row[index]) for index in (OLDER_COMMANDS, OLDER_SLOW, OLDER_NONE))
    )


def older_ok(table: Any) -> bool:
    """The older days of each device, by device id (rule STOR-07)."""
    return isinstance(table, dict) and all(
        isinstance(device, str) and isinstance(rows, list) and all(older_row_ok(row) for row in rows)
        for device, rows in table.items()
    )


def fold_block(block: dict[str, Any], before: str, older: list[list[Any]] | None = None) -> bool:
    """Close every day in progress older than `before` into a row.

    Returns whether anything changed. A day with no command leaves no
    row. Only RESPONSE_DAYS_KEEP rows are kept in the block; the rows
    that leave it are added to `older`.
    """
    today = block["today"]
    if today["day"] >= before:
        return False
    if today["n"]:
        usual = psquare_read(today["p50"], 0.5) if today["p50"] else None
        row = [
            today["day"],
            round(usual, 1) if usual is not None else None,
            round(today["max"], 1) if today["max"] is not None else None,
            today["n"],
            today["ok"],
            today["slow"],
            today["none"],
        ]
        days = [r for r in block["days"] if r[ROW_DAY] != today["day"]]
        days.append(row)
        days.sort(key=lambda r: r[ROW_DAY])
        block["days"] = days[-RESPONSE_DAYS_KEEP:]
        if older is not None:
            older.extend(
                [one[ROW_DAY], one[ROW_USUAL], one[ROW_COMMANDS], one[ROW_SLOW], one[ROW_NONE]]
                for one in days[:-RESPONSE_DAYS_KEEP]
            )
    block["today"] = _new_today(before)
    return True


def usual_ms(block: Any) -> float | None:
    """The device's normal, or None while it is still learning (rule SIG-24).

    The median of the daily figures of the last RESPONSE_NORMAL_DAYS
    days that had at least RESPONSE_DAY_MIN_CONFIRMED confirmed commands.
    Learning lasts until RESPONSE_LEARN_COMMANDS confirmed commands
    across at least RESPONSE_LEARN_DAYS days, today included.
    """
    if not isinstance(block, dict):
        return None
    days = block.get("days") or []
    today = block.get("today") or {}
    confirmed = sum(row[ROW_CONFIRMED] for row in days) + int(today.get("ok") or 0)
    spoken = sum(1 for row in days if row[ROW_CONFIRMED]) + (1 if today.get("ok") else 0)
    if confirmed < RESPONSE_LEARN_COMMANDS or spoken < RESPONSE_LEARN_DAYS:
        return None
    figures = sorted(
        row[ROW_USUAL] for row in days[-RESPONSE_NORMAL_DAYS:]
        if row[ROW_USUAL] is not None and row[ROW_CONFIRMED] >= RESPONSE_DAY_MIN_CONFIRMED
    )
    if not figures:
        return None
    middle = len(figures) // 2
    if len(figures) % 2:
        return float(figures[middle])
    return (figures[middle - 1] + figures[middle]) / 2.0


def is_slow(ms: float, usual: float | None) -> bool:
    """Slow: more than three times the normal and a second over it."""
    if usual is None:
        return False
    return ms > usual * RESPONSE_SLOW_FACTOR and ms > usual + RESPONSE_SLOW_EXTRA_MS


def slow_day(row: list[Any]) -> bool:
    """A day with three slow commands, or any with no response."""
    return row[ROW_SLOW] >= RESPONSE_SLOW_DAY_COUNT or row[ROW_NONE] > 0


def learning_progress(block: Any) -> tuple[int, int]:
    """Confirmed commands so far and the number learning needs."""
    if not isinstance(block, dict):
        return 0, RESPONSE_LEARN_COMMANDS
    days = block.get("days") or []
    today = block.get("today") or {}
    done = sum(row[ROW_CONFIRMED] for row in days) + int(today.get("ok") or 0)
    return min(done, RESPONSE_LEARN_COMMANDS), RESPONSE_LEARN_COMMANDS
