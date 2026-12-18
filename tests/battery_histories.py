# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/battery_histories.py, Version: 0.32.0 (2026-12-18)

"""Real battery histories the battery tests share, one level a day,
oldest first, ending yesterday."""

from __future__ import annotations

# Door 2nd Bedroom, two AAA cells run to their end on purpose: 153 days to
# a reading of 6.5%. Flat near 25 for weeks, then falling, with the
# readings swinging wider as it ran down, and one day read at 0% while
# the battery was still in use.
DOOR_2ND_BEDROOM = [
    32.0, 32.5, 31.5, 32.5, 32.5, 31.5, 31.0, 32.0, 32.5, 31.5, 21.5, 30.0, 28.0, 23.5, 22.0,
    21.0, 12.0, 23.5, 24.0, 23.5, 24.5, 24.5, 25.0, 25.0, 24.5, 23.0, 24.5, 25.0, 24.5, 25.0,
    25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 24.5, 24.0, 24.5, 24.5, 24.0, 24.5, 24.5, 24.5,
    24.0, 24.0, 24.0, 24.5, 24.0, 23.5, 23.0, 23.0, 23.0, 22.5, 23.0, 23.5, 23.0, 23.0, 23.0,
    22.0, 23.0, 22.0, 23.5, 22.5, 23.5, 23.0, 22.0, 22.5, 23.0, 21.0, 21.5, 22.5, 21.5, 21.0,
    21.0, 20.5, 20.5, 20.0, 19.5, 19.0, 19.0, 17.0, 19.5, 19.0, 17.0, 17.5, 15.0, 15.0, 18.0,
    18.0, 17.5, 16.5, 17.0, 15.0, 14.5, 15.5, 14.5, 18.0, 16.5, 16.0, 11.0, 15.0, 14.0, 13.0,
    14.0, 13.5, 15.0, 16.5, 14.5, 14.0, 12.0, 12.5, 13.0, 12.5, 10.5, 13.0, 11.0, 13.0, 12.0,
    11.0, 10.5, 10.0, 11.0, 2.5, 13.0, 14.0, 13.5, 14.0, 13.0, 12.0, 11.0, 9.5, 10.0, 9.5,
    13.0, 13.5, 14.0, 10.0, 11.0, 10.0, 9.0, 9.0, 12.0, 12.0, 14.0, 11.0, 0.0, 10.0, 8.0,
    7.5, 8.0, 7.0,
]
# Its reading on the morning the history above ends.
DOOR_2ND_BEDROOM_NOW = 6.5

# The same history 15 points higher: falling and speeding up, its line
# ending near 21.7% over a threshold of 15, reaching it in about 1 to 3
# weeks. For tests that need a battery speeding up that is not yet low.
SPEEDING_UP = [round(level + 15.0, 1) for level in DOOR_2ND_BEDROOM]
SPEEDING_UP_NOW = 21.5
