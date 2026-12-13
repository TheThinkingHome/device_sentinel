# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_wants.py, Version: 0.31.6 (2026-12-12)

"""What each kind of command asks of a device, and which report answers
it (rules SIG-22, SIG-23): dimmers and colour, fans, covers, valves,
locks, thermostats, numbers and selects."""

from __future__ import annotations

import pytest
from homeassistant.core import State

from custom_components.device_sentinel.response_wants import SERVICES, answered, want_for


def _s(state: str, **attrs) -> State:
    return State("x.y", state, attrs)


def _asks(domain, service, data, current):
    return want_for(domain, service, data, current)


# --------------------------------------------------------------- dimmers


@pytest.mark.parametrize(
    ("data", "report", "ok"),
    [
        ({"brightness": 128}, _s("on", brightness=127), True),  # Zigbee's 254 steps
        ({"brightness": 128}, _s("on", brightness=130), True),
        ({"brightness": 128}, _s("on", brightness=125), False),
        ({"brightness_pct": 50}, _s("on", brightness=128), True),
        ({"brightness_pct": 50}, _s("on", brightness=64), False),
        ({"brightness": "200"}, _s("on", brightness=199), True),  # sent as text
    ],
)
def test_a_dimmer_answers_within_two_steps(data, report, ok):
    want = _asks("light", "turn_on", data, _s("on", brightness=20))
    assert want is not None
    assert answered(want, report) is ok


def test_a_dimmer_already_there_is_not_asked():
    assert _asks("light", "turn_on", {"brightness": 128}, _s("on", brightness=127)) is None
    assert _asks("light", "turn_on", {"brightness_pct": 100}, _s("on", brightness=255)) is None


def test_a_dimmer_turned_on_from_off_must_be_on_and_bright():
    want = _asks("light", "turn_on", {"brightness": 200}, _s("off"))
    assert not answered(want, _s("on", brightness=20))
    assert not answered(want, _s("off"))
    assert answered(want, _s("on", brightness=201))


def test_a_brightness_step_is_from_where_it_is():
    want = _asks("light", "turn_on", {"brightness_step_pct": -10}, _s("on", brightness=200))
    assert answered(want, _s("on", brightness=175))
    assert not answered(want, _s("on", brightness=200))


def test_a_brightness_of_nothing_turns_it_off():
    want = _asks("light", "turn_on", {"brightness": 0}, _s("on", brightness=200))
    assert want["states"] == ["off"]
    assert _asks("light", "turn_on", {"brightness_step": -300}, _s("off")) is None


def test_colour_temperature_within_two_mireds():
    want = _asks("light", "turn_on", {"color_temp_kelvin": 2700}, _s("on", brightness=100, color_temp_kelvin=4000))
    assert answered(want, _s("on", brightness=100, color_temp_kelvin=2710))  # 370.4 to 369.0 mireds
    assert not answered(want, _s("on", brightness=100, color_temp_kelvin=3000))
    assert _asks("light", "turn_on", {"color_temp_kelvin": 2700}, _s("on", color_temp_kelvin=2702)) is None


@pytest.mark.parametrize(
    "data",
    [{"hs_color": [240, 100]}, {"rgb_color": [0, 0, 255]}, {"xy_color": [0.136, 0.04]}, {"color_name": "blue"}],
)
def test_a_colour_answers_near_or_changed(data):
    was = (30.0, 80.0)
    want = _asks("light", "turn_on", data, _s("on", hs_color=was))
    assert want is not None
    assert answered(want, _s("on", hs_color=(240.0, 100.0))) or answered(want, _s("on", hs_color=(238.9, 99.5)))
    # Zigbee's own colour space moved it, but it moved: the device answered.
    assert answered(want, _s("on", hs_color=(232.0, 96.0)))
    # Still the old colour: no answer.
    assert not answered(want, _s("on", hs_color=was))


def test_a_hue_near_zero_wraps():
    want = _asks("light", "turn_on", {"hs_color": [359, 100]}, _s("on", hs_color=(120.0, 100.0)))
    assert answered(want, _s("on", hs_color=(0.5, 100.0)))


def test_a_colour_already_there_is_not_asked():
    assert _asks("light", "turn_on", {"hs_color": [240, 100]}, _s("on", hs_color=(239.0, 99.0))) is None


@pytest.mark.parametrize("key", ["flash", "effect", "profile", "white"])
def test_a_flash_or_effect_is_judged_by_on_alone(key):
    assert _asks("light", "turn_on", {key: "long"}, _s("on")) is None
    assert _asks("light", "turn_on", {key: "long"}, _s("off"))["states"] == ["on"]


def test_a_colour_form_that_cannot_be_judged_keeps_the_rest():
    want = _asks("light", "turn_on", {"rgbww_color": [1, 2, 3, 4, 5], "brightness": 100}, _s("on", brightness=10))
    assert want["checks"] == [["near", "brightness", 100.0, 2]]


# ------------------------------------------------------------------- fans


def test_a_fan_speed_within_its_step():
    want = _asks("fan", "set_percentage", {"percentage": 66}, _s("on", percentage=33, percentage_step=33.33))
    assert answered(want, _s("on", percentage=67))
    assert not answered(want, _s("on", percentage=33))
    assert _asks("fan", "set_percentage", {"percentage": 0}, _s("on", percentage=33))["states"] == ["off"]
    assert _asks("fan", "set_percentage", {"percentage": 33}, _s("on", percentage=33)) is None


def test_fan_modes_and_switches():
    assert answered(_asks("fan", "set_preset_mode", {"preset_mode": "auto"}, _s("on", preset_mode="low")), _s("on", preset_mode="auto"))
    assert _asks("fan", "oscillate", {"oscillating": True}, _s("on", oscillating=True)) is None
    assert _asks("fan", "toggle", {}, _s("on"))["states"] == ["off"]


# ----------------------------------------------------------------- covers


def test_a_cover_answers_at_its_first_movement():
    want = _asks("cover", "close_cover", {}, _s("open", current_position=100))
    assert answered(want, _s("closing", current_position=100))
    assert answered(want, _s("open", current_position=96))  # a motor that only reports position
    assert not answered(want, _s("open", current_position=100))
    assert not answered(want, _s("opening", current_position=100))


def test_a_cover_position_toward_the_target():
    want = _asks("cover", "set_cover_position", {"position": 30}, _s("open", current_position=80))
    assert answered(want, _s("open", current_position=70))
    assert not answered(want, _s("open", current_position=90))
    assert answered(want, _s("open", current_position=31))
    assert _asks("cover", "set_cover_position", {"position": 30}, _s("open", current_position=31)) is None


def test_a_cover_with_no_position_answers_by_state():
    want = _asks("cover", "open_cover", {}, _s("closed"))
    assert answered(want, _s("opening"))
    assert answered(want, _s("open"))
    assert not answered(want, _s("closed"))


def test_a_cover_already_there_or_moving_there_is_not_asked():
    assert _asks("cover", "close_cover", {}, _s("closed", current_position=0)) is None
    assert _asks("cover", "open_cover", {}, _s("open", current_position=100)) is None
    assert _asks("cover", "close_cover", {}, _s("closing", current_position=50)) is None


def test_a_tilt():
    want = _asks("cover", "set_cover_tilt_position", {"tilt_position": 0}, _s("open", current_tilt_position=60))
    assert answered(want, _s("open", current_tilt_position=40))
    assert _asks("cover", "open_cover_tilt", {}, _s("open")) is None  # no tilt kept


def test_a_valve_like_a_cover():
    want = _asks("valve", "close_valve", {}, _s("open"))
    assert answered(want, _s("closing"))
    assert answered(want, _s("closed"))
    assert _asks("valve", "open_valve", {}, _s("open")) is None


# ------------------------------------------------------------------ locks


def test_a_lock_answers_when_it_starts_to_lock():
    want = _asks("lock", "lock", {}, _s("unlocked"))
    assert answered(want, _s("locking"))
    assert answered(want, _s("locked"))
    assert not answered(want, _s("jammed"))
    assert _asks("lock", "lock", {}, _s("locked")) is None
    assert _asks("lock", "unlock", {}, _s("unlocked")) is None


# ------------------------------------------------------------ thermostats


def test_a_setpoint_within_half_its_step():
    current = _s("heat", temperature=19.0, target_temp_step=0.5, hvac_modes=["off", "heat"])
    want = _asks("climate", "set_temperature", {"temperature": 21}, current)
    assert answered(want, _s("heat", temperature=21.0))
    assert answered(want, _s("heat", temperature=21.2))
    assert not answered(want, _s("heat", temperature=20.5))
    assert _asks("climate", "set_temperature", {"temperature": 19.1}, current) is None


def test_thermostat_modes():
    current = _s("off", hvac_modes=["off", "heat", "auto"])
    assert answered(_asks("climate", "turn_on", {}, current), _s("heat"))
    assert _asks("climate", "set_hvac_mode", {"hvac_mode": "off"}, current) is None
    assert answered(_asks("climate", "set_hvac_mode", {"hvac_mode": "heat"}, current), _s("heat"))
    assert answered(_asks("climate", "set_preset_mode", {"preset_mode": "eco"}, _s("heat", preset_mode="comfort")), _s("heat", preset_mode="eco"))


# ------------------------------------------------------ numbers and selects


def test_a_number_within_half_its_step():
    want = _asks("number", "set_value", {"value": 30}, _s("10", step=1))
    assert answered(want, _s("30"))
    assert answered(want, _s("30.4"))
    assert not answered(want, _s("31"))
    assert _asks("number", "set_value", {"value": 10}, _s("10", step=1)) is None


def test_a_select():
    want = _asks("select", "select_option", {"option": "previous"}, _s("off"))
    assert answered(want, _s("previous"))
    assert not answered(want, _s("on"))
    assert _asks("select", "select_option", {"option": "off"}, _s("off")) is None


# ---------------------------------------------------------------- hostile


@pytest.mark.parametrize(
    ("domain", "service", "data"),
    [
        ("light", "turn_on", {"brightness": "loud"}),
        ("light", "turn_on", {"hs_color": "red"}),
        ("light", "turn_on", {"xy_color": [1]}),
        ("light", "turn_on", {"color_temp_kelvin": 0}),
        ("light", "turn_on", {"color_temp_kelvin": float("inf")}),
        ("cover", "set_cover_position", {"position": None}),
        ("climate", "set_temperature", {"temperature": "warm"}),
        ("number", "set_value", {"value": float("nan")}),
        ("select", "select_option", {"option": 5}),
        ("fan", "set_preset_mode", {}),
        ("light", "turn_on", None),
        ("light", "explode", {}),
        ("camera", "turn_on", {}),
    ],
)
def test_a_command_that_cannot_be_judged_is_not_followed_and_never_raises(domain, service, data):
    current = _s("on", brightness=5, hs_color=(1, 1), current_position=50, temperature=20, step=1)
    want = want_for(domain, service, data, current)
    if want is not None:
        assert isinstance(want["checks"], list)


@pytest.mark.parametrize("bad", ["unavailable", "unknown"])
def test_nothing_is_asked_of_an_entity_that_is_away(bad):
    assert want_for("switch", "turn_on", {}, _s(bad)) is None
    want = want_for("switch", "turn_on", {}, _s("off"))
    assert not answered(want, _s(bad))


def test_buttons_scenes_and_text_are_not_followed():
    assert "button" not in SERVICES and "scene" not in SERVICES and "text" not in SERVICES


def test_a_fade_is_timed_only_from_off_to_on():
    assert _asks("light", "turn_on", {"brightness": 200, "transition": 5}, _s("on", brightness=20)) is None
    assert _asks("light", "turn_on", {"brightness": 200, "transition": 5}, _s("off"))["states"] == ["on"]
    assert _asks("light", "turn_on", {"brightness": 200, "transition": 0}, _s("on", brightness=20)) is not None
