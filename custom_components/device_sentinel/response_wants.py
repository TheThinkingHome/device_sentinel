# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/response_wants.py, Version: 0.31.6 (2026-12-12)

"""What a command asks of a device, and which state answers it
(rules SIG-22, SIG-23).

Each followed service is read into a want: the states that answer it,
and the attributes that must reach a value. A want is None when the
command asks for nothing the entity does not already have, or asks in a
way no report could be judged against.

Values are judged close rather than equal where Zigbee and Home
Assistant count differently: brightness within 2 of its 255 steps,
colour temperature within 2 mireds, a colour within 2 degrees of hue and
2 points of saturation. A cover or valve answers at its first movement,
not the end of its travel: a curtain can take half a minute to close,
and timing that measures the motor rather than the network.
"""

from __future__ import annotations

import math
from typing import Any

from homeassistant.util import color as color_util

# The services followed, by domain.
SERVICES: dict[str, frozenset[str]] = {
    "light": frozenset({"turn_on", "turn_off", "toggle"}),
    "switch": frozenset({"turn_on", "turn_off", "toggle"}),
    "fan": frozenset({"turn_on", "turn_off", "toggle", "set_percentage", "set_preset_mode", "oscillate", "set_direction"}),
    "cover": frozenset({
        "open_cover", "close_cover", "set_cover_position", "toggle",
        "open_cover_tilt", "close_cover_tilt", "set_cover_tilt_position",
    }),
    "valve": frozenset({"open_valve", "close_valve", "set_valve_position", "toggle"}),
    "lock": frozenset({"lock", "unlock", "open"}),
    "climate": frozenset({
        "set_temperature", "set_hvac_mode", "set_preset_mode", "set_fan_mode",
        "set_swing_mode", "set_humidity", "turn_on", "turn_off",
    }),
    "number": frozenset({"set_value"}),
    "select": frozenset({"select_option"}),
}

# How close is answered.
BRIGHTNESS_STEPS = 2
MIRED_STEPS = 2
HUE_DEGREES = 2.0
SATURATION_POINTS = 2.0
POSITION_STEPS = 2
PERCENT_STEPS = 2

_BAD = frozenset({"unavailable", "unknown"})
_MOVING = frozenset({"opening", "closing"})


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        try:
            value = float(value)  # a number sent as text, as automations often do
        except (TypeError, ValueError):
            return None
    value = float(value)
    return value if math.isfinite(value) else None


def _near(a: Any, b: Any, steps: float) -> bool:
    x, y = _num(a), _num(b)
    return x is not None and y is not None and abs(x - y) <= steps


def _hs_near(a: Any, b: Any) -> bool:
    try:
        hue = abs(float(a[0]) - float(b[0])) % 360.0
        return min(hue, 360.0 - hue) <= HUE_DEGREES and abs(float(a[1]) - float(b[1])) <= SATURATION_POINTS
    except (TypeError, ValueError, IndexError):
        return False


def _mired(kelvin: Any) -> float | None:
    value = _num(kelvin)
    return 1_000_000.0 / value if value and value > 0 else None


def _target_hs(data: dict[str, Any]) -> tuple[float, float] | None | bool:
    """The colour asked for as hue and saturation; None for no colour
    asked; False for a colour asked in a form that cannot be judged."""
    try:
        if "hs_color" in data:
            hue, sat = data["hs_color"]
            return float(hue), float(sat)
        if "rgb_color" in data:
            return color_util.color_RGB_to_hs(*[float(v) for v in data["rgb_color"]])
        if "xy_color" in data:
            x, y = data["xy_color"]
            return color_util.color_xy_to_hs(float(x), float(y))
        if "color_name" in data:
            return color_util.color_RGB_to_hs(*color_util.color_name_to_rgb(str(data["color_name"])))
        if "rgbw_color" in data:
            return color_util.color_RGB_to_hs(*color_util.color_rgbw_to_rgb(*[int(v) for v in data["rgbw_color"]]))
    except (TypeError, ValueError, IndexError, KeyError):
        return False
    if "rgbww_color" in data:
        return False
    return None


def _opposite(state: str, on: str = "on", off: str = "off") -> str:
    return off if state == on else on


def _want(states: set[str] | None = None) -> dict[str, Any]:
    return {"states": sorted(states) if states else None, "checks": []}


def want_for(domain: str, service: str, data: Any, current: Any) -> dict[str, Any] | None:
    """What this command asks of the entity in state `current`, or None
    when it asks for nothing new or for nothing a report could show."""
    if not isinstance(data, dict):
        data = {}
    if current is None or current.state in _BAD:
        return None
    reader = _WANTS.get(domain)
    if reader is None or service not in SERVICES.get(domain, ()):
        return None
    try:
        want = reader(service, data, current)
    except (TypeError, ValueError, KeyError, IndexError, ZeroDivisionError):
        return None
    if want is None or (not want["states"] and not want["checks"]):
        return None
    # A command whose every part already holds asks the device for nothing.
    if answered(want, current):
        return None
    return want


def answered(want: dict[str, Any], new: Any) -> bool:
    """Whether the state `new` answers the want.

    Asked of the state the command found, it says whether the command
    asks for anything new: a colour or a position that has not moved
    never answers.
    """
    if new is None or new.state in _BAD:
        return False
    moving = want.get("or_states")
    if moving and new.state in moving:
        return True
    states = want["states"]
    if states and new.state not in states:
        return False
    attrs = new.attributes
    for check in want["checks"]:
        kind = check[0]
        if kind == "near":
            _, attr, target, steps = check
            if not _near(attrs.get(attr), target, steps):
                return False
        elif kind == "mired":
            _, target = check
            if not _near(_mired(attrs.get("color_temp_kelvin")), target, MIRED_STEPS):
                return False
        elif kind == "colour":
            _, target, was = check
            here = attrs.get("hs_color")
            if _hs_near(here, target):
                continue
            # Zigbee keeps a colour in its own space and Home Assistant
            # converts it back, so a colour that came back changed is the
            # device answering even where the conversion moved it.
            if here is None or here == was or (was is not None and _hs_near(here, was)):
                return False
        elif kind == "equals":
            _, attr, value = check
            if attrs.get(attr) != value:
                return False
        elif kind == "moves":
            # A cover or valve answers at its first movement toward the
            # target, or once there.
            _, attr, target, was = check
            here = _num(attrs.get(attr))
            if _near(here, target, POSITION_STEPS):
                continue
            if here is None or was is None:
                return False
            if not ((target > was and here > was) or (target < was and here < was)):
                return False
        elif kind == "number_state":
            _, target, steps = check
            if not _near(new.state, target, steps):
                return False
        else:
            return False
    return True


# ------------------------------------------------------------------ domains


def _light(service: str, data: dict[str, Any], current: Any) -> dict[str, Any] | None:
    if service == "turn_off":
        return _want({"off"})
    if service == "toggle":
        return _want({_opposite(current.state)})
    if current.state not in ("on", "off"):
        return None
    # A flash or an effect is over before it can be judged, and a fade
    # reaches its brightness only at its end: only whether a light that
    # was off came on is timed.
    fading = (_num(data.get("transition")) or 0) > 0
    if fading or any(key in data for key in ("flash", "effect", "profile", "white")):
        return _want({"on"}) if current.state == "off" else None
    checks: list[tuple[Any, ...]] = []
    attrs = current.attributes
    now = _num(attrs.get("brightness")) if current.state == "on" else 0.0
    target: float | None = None
    if "brightness" in data:
        target = _num(data["brightness"])
    elif "brightness_pct" in data:
        pct = _num(data["brightness_pct"])
        target = round(pct * 255 / 100) if pct is not None else None
    elif "brightness_step" in data and now is not None:
        step = _num(data["brightness_step"])
        target = now + step if step is not None else None
    elif "brightness_step_pct" in data and now is not None:
        step = _num(data["brightness_step_pct"])
        target = now + round(step * 255 / 100) if step is not None else None
    if target is not None:
        target = max(0.0, min(255.0, target))
        if target <= 0:
            return _want({"off"})
        checks.append(("near", "brightness", target, BRIGHTNESS_STEPS))
    kelvin = data.get("color_temp_kelvin", data.get("kelvin"))
    if kelvin is not None:
        mired = _mired(kelvin)
        if mired is None:
            return None
        checks.append(("mired", mired))
    hs = _target_hs(data)
    if hs is False:
        hs = None
    if hs is not None:
        checks.append(("colour", list(hs), attrs.get("hs_color")))
    return {"states": ["on"], "checks": [list(c) for c in checks]}


def _switch(service: str, data: dict[str, Any], current: Any) -> dict[str, Any] | None:
    if current.state not in ("on", "off"):
        return None
    if service == "toggle":
        return _want({_opposite(current.state)})
    return _want({"on" if service == "turn_on" else "off"})


def _fan(service: str, data: dict[str, Any], current: Any) -> dict[str, Any] | None:
    if current.state not in ("on", "off"):
        return None
    attrs = current.attributes
    if service == "toggle":
        return _want({_opposite(current.state)})
    if service == "turn_off":
        return _want({"off"})
    step = max(PERCENT_STEPS, (_num(attrs.get("percentage_step")) or 0) / 2)
    checks: list[tuple[Any, ...]] = []
    if service in ("turn_on", "set_percentage"):
        pct = _num(data.get("percentage")) if "percentage" in data else None
        if pct is not None:
            if pct <= 0:
                return _want({"off"})
            checks.append(("near", "percentage", pct, step))
        if "preset_mode" in data:
            checks.append(("equals", "preset_mode", data["preset_mode"]))
        if service == "set_percentage" and pct is None:
            return None
        return {"states": ["on"], "checks": [list(c) for c in checks]}
    if service == "set_preset_mode":
        return {"states": ["on"], "checks": [["equals", "preset_mode", data.get("preset_mode")]]}
    if service == "oscillate":
        return {"states": None, "checks": [["equals", "oscillating", bool(data.get("oscillating"))]]}
    if service == "set_direction":
        return {"states": None, "checks": [["equals", "direction", data.get("direction")]]}
    return None


def _travel(current: Any, attr: str, target: float, opening: str, closing: str, done_open: str, done_closed: str) -> dict[str, Any] | None:
    """A cover or valve moving toward a position: answered by the moving
    state, by the position moving its way, or by arriving."""
    was = _num(current.attributes.get(attr))
    if was is not None and _near(was, target, POSITION_STEPS):
        return None
    if was is None:
        # No position kept: the state alone says it moved.
        return _want({opening, done_open} if target > 50 else {closing, done_closed})
    moving = opening if target > was else closing
    done = done_open if target >= 100 else done_closed if target <= 0 else None
    # Either a moving state, or a position that moved its way.
    return {"states": None, "checks": [["moves", attr, target, was]], "or_states": sorted({moving, done} - {None})}


def _cover(service: str, data: dict[str, Any], current: Any) -> dict[str, Any] | None:
    state = current.state
    if service == "toggle":
        service = "close_cover" if state in ("open", "opening") else "open_cover"
    if service == "open_cover":
        if state == "open" and _num(current.attributes.get("current_position")) in (None, 100.0):
            return None
        return _travel(current, "current_position", 100.0, "opening", "closing", "open", "closed")
    if service == "close_cover":
        if state == "closed":
            return None
        return _travel(current, "current_position", 0.0, "opening", "closing", "open", "closed")
    if service == "set_cover_position":
        target = _num(data.get("position"))
        if target is None:
            return None
        return _travel(current, "current_position", target, "opening", "closing", "open", "closed")
    tilt = {"open_cover_tilt": 100.0, "close_cover_tilt": 0.0}.get(service)
    if service == "set_cover_tilt_position":
        tilt = _num(data.get("tilt_position"))
    if tilt is None or _num(current.attributes.get("current_tilt_position")) is None:
        return None
    was = _num(current.attributes.get("current_tilt_position"))
    if _near(was, tilt, POSITION_STEPS):
        return None
    return {"states": None, "checks": [["moves", "current_tilt_position", tilt, was]]}


def _valve(service: str, data: dict[str, Any], current: Any) -> dict[str, Any] | None:
    state = current.state
    if service == "toggle":
        service = "close_valve" if state in ("open", "opening") else "open_valve"
    if service == "open_valve":
        if state == "open" and _num(current.attributes.get("current_position")) in (None, 100.0):
            return None
        return _travel(current, "current_position", 100.0, "opening", "closing", "open", "closed")
    if service == "close_valve":
        if state == "closed":
            return None
        return _travel(current, "current_position", 0.0, "opening", "closing", "open", "closed")
    target = _num(data.get("position"))
    if target is None:
        return None
    return _travel(current, "current_position", target, "opening", "closing", "open", "closed")


def _lock(service: str, data: dict[str, Any], current: Any) -> dict[str, Any] | None:
    state = current.state
    if service == "lock":
        return None if state == "locked" else _want({"locking", "locked"})
    if service == "unlock":
        return None if state in ("unlocked", "open") else _want({"unlocking", "unlocked", "opening", "open"})
    return None if state == "open" else _want({"opening", "open"})


def _climate(service: str, data: dict[str, Any], current: Any) -> dict[str, Any] | None:
    attrs = current.attributes
    tolerance = max(0.05, (_num(attrs.get("target_temp_step")) or 0.1) / 2)
    if service == "turn_off":
        return _want({"off"})
    if service == "turn_on":
        if current.state != "off":
            return None
        modes = [m for m in (attrs.get("hvac_modes") or []) if isinstance(m, str) and m != "off"]
        return _want(set(modes)) if modes else None
    if service == "set_hvac_mode":
        mode = data.get("hvac_mode")
        return _want({mode}) if isinstance(mode, str) else None
    if service == "set_temperature":
        checks: list[list[Any]] = []
        for key in ("temperature", "target_temp_low", "target_temp_high"):
            if key in data:
                value = _num(data[key])
                if value is None:
                    return None
                checks.append(["near", key if key != "temperature" else "temperature", value, tolerance])
        mode = data.get("hvac_mode")
        return {"states": [mode] if isinstance(mode, str) else None, "checks": checks}
    if service == "set_humidity":
        value = _num(data.get("humidity"))
        return {"states": None, "checks": [["near", "humidity", value, 1.0]]} if value is not None else None
    attr = {"set_preset_mode": "preset_mode", "set_fan_mode": "fan_mode", "set_swing_mode": "swing_mode"}[service]
    value = data.get(attr)
    return {"states": None, "checks": [["equals", attr, value]]} if value is not None else None


def _number(service: str, data: dict[str, Any], current: Any) -> dict[str, Any] | None:
    value = _num(data.get("value"))
    if value is None or _num(current.state) is None:
        return None
    step = _num(current.attributes.get("step")) or 0.0
    return {"states": None, "checks": [["number_state", value, max(step / 2, 1e-6)]]}


def _select(service: str, data: dict[str, Any], current: Any) -> dict[str, Any] | None:
    option = data.get("option")
    return _want({option}) if isinstance(option, str) else None


_WANTS = {
    "light": _light,
    "switch": _switch,
    "fan": _fan,
    "cover": _cover,
    "valve": _valve,
    "lock": _lock,
    "climate": _climate,
    "number": _number,
    "select": _select,
}
