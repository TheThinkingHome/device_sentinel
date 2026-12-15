# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/big_numbers.py, Version: 0.31.10 (2026-12-15)

"""Whole numbers too large to save, read as decimals (rule STOR-08).

Home Assistant writes its files with a writer that refuses a whole
number beyond 64 bits. Python reads one from a file without complaint,
so a hand-edited or damaged file that holds one starts normally, and
then every save of that file fails, and everything learned after it is
lost at the next restart. Each file is checked as it is read: such a
number is kept as a decimal of the same size, which the writer takes
and every reader already reads. One too large even for a decimal is
emptied. Nothing else is changed.
"""

from __future__ import annotations

from typing import Any

from .const import LOGGER

_HIGHEST = 2**63 - 1
_LOWEST = -(2**63)


def _fitted(value: int) -> float | None:
    try:
        return float(value)
    except OverflowError:
        return None


def fit_numbers(node: Any, where: str) -> int:
    """Put right, in place, every whole number in `node` the writer
    refuses, and say how many in the log. Returns how many."""
    count = 0
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            items = list(current.items())
        elif isinstance(current, list):
            items = list(enumerate(current))
        else:
            continue
        for key, value in items:
            if type(value) is int:
                if value > _HIGHEST or value < _LOWEST:
                    current[key] = _fitted(value)
                    count += 1
            elif isinstance(value, (dict, list)):
                stack.append(value)
    if count:
        LOGGER.warning(
            "Device Sentinel: %s held %d whole number%s too large to save, now kept as decimals",
            where, count, "" if count == 1 else "s",
        )
    return count
