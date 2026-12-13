# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_rhythm_spread.py, Version: 0.31.6 (2026-12-12)

"""The Log-Normal rhythm's spread in plain floating point gives what the
exact fractions gave (rule FRZ-05): the same days kept, and no figure
moved by more than a few parts in a million million."""

from __future__ import annotations

import math
import statistics

import pytest

from custom_components.device_sentinel import rhythm_rules

from .conftest import FLEET_ABSENT, fleet_data, fleet_path

HOUSES = ["reference", "second", "fourth", "fifth", "sixth", "seventh", "eighth"]


def _exact(daily):
    """The rhythm as the exact fractions worked it out."""
    saved = rhythm_rules._spread
    rhythm_rules._spread = statistics.pstdev
    try:
        return rhythm_rules._lognormal_compute(daily)
    finally:
        rhythm_rules._spread = saved


def _same(a, b) -> None:
    assert (a is None) == (b is None)
    if a is None:
        return
    assert a.keys() == b.keys()
    for key, value in a.items():
        if isinstance(value, float):
            assert math.isclose(value, b[key], rel_tol=1e-12), key
        else:
            assert value == b[key], key


@pytest.mark.parametrize(
    "daily",
    [
        [600.0] * 40,
        [600.0, 610.0, 590.0, 30000.0, 605.0] * 8,
        [float(60 + i % 7) for i in range(120)],
        [1e-3, 1e6, 3.0, 9e5, 42.0] * 6,
        [3600.0 * (1 + (i % 11) / 10) for i in range(180)],
    ],
)
def test_the_float_spread_matches_the_exact(daily):
    _same(rhythm_rules._lognormal_compute(daily), _exact(daily))


@pytest.mark.parametrize("house", HOUSES)
def test_every_saved_house_reads_the_same(house):
    path = fleet_path(house, "device_sentinel.storage")
    if not path.exists():
        path = fleet_path(house, "device_sentinel_storage.json")
    if not path.exists():
        pytest.skip(FLEET_ABSENT)
    devices = fleet_data(path).get("devices") or {}
    checked = 0
    for record in devices.values():
        daily = record.get("daily_max") if isinstance(record, dict) else None
        if isinstance(daily, list) and daily:
            _same(rhythm_rules._lognormal_compute(daily), _exact(daily))
            checked += 1
    assert checked or house != "reference"
