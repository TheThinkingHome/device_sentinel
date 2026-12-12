# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_json_library.py, Version: 0.31.5 (2026-12-12)

"""Device Sentinel writes JSON only through Home Assistant's own helpers.

Home Assistant chooses the JSON library and can change it, as it did
when orjson was found unsafe. Device Sentinel names no JSON library of
its own, so it always uses the one Home Assistant uses, and the history
file's digest and read-back check agree with the encoder the file is
written with.
"""

from __future__ import annotations

import ast
import datetime
import hashlib
import json
from pathlib import Path

import orjson
import pytest

from custom_components.device_sentinel import history_file

from tests.conftest import FLEET_ABSENT, fleet_data, fleet_path

PACKAGE = Path(__file__).parent.parent / "custom_components" / "device_sentinel"
NAMED_LIBRARIES = {"orjson", "meteorjson", "ujson", "simplejson", "rapidjson"}


def _imported_modules(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names


def test_no_file_names_a_json_library() -> None:
    """No module imports a JSON library of its own."""
    found = {
        path.name: sorted(_imported_modules(path.read_text(encoding="utf-8")) & NAMED_LIBRARIES)
        for path in sorted(PACKAGE.rglob("*.py"))
    }
    assert {name: libs for name, libs in found.items() if libs} == {}


def _old_digest(part: dict) -> str:
    encoded = orjson.dumps(part, option=orjson.OPT_SORT_KEYS | orjson.OPT_NON_STR_KEYS)
    return hashlib.blake2b(encoded, digest_size=16).hexdigest()


def _old_round_trip(part: dict) -> dict:
    return json.loads(orjson.dumps(part, option=orjson.OPT_NON_STR_KEYS))


def _fleet_params() -> list:
    params = []
    for house in ("reference", "second", "fourth", "fifth", "sixth", "seventh", "eighth"):
        for name in ("device_sentinel.storage", "device_sentinel_storage.json"):
            path = fleet_path(house, name)
            if path.exists():
                params.append(pytest.param(path, id=house))
                break
    return params or [
        pytest.param(None, id="no-fleet", marks=pytest.mark.skip(reason=FLEET_ABSENT))
    ]


@pytest.mark.parametrize("path", _fleet_params())
def test_history_digest_unchanged_on_real_houses(path: Path) -> None:
    """A real house's history part digests exactly as before the change.

    So a history file written by an earlier release is not seen as
    changed, and not rewritten, after the update.
    """
    _view, part = history_file.split(fleet_data(path))
    if path.parent.name == "reference":
        assert not history_file.is_empty(part)
    assert history_file.digest(part) == _old_digest(part)
    assert history_file.same_content(_old_round_trip(part), part)


def test_digest_keeps_number_keys_and_sorts() -> None:
    """Number keys are written as text and key order does not matter."""
    first = {"b": {2: [1.5, None]}, "a": {"y": 1, "x": 2}}
    second = {"a": {"x": 2, "y": 1}, "b": {2: [1.5, None]}}
    assert history_file.digest(first) == history_file.digest(second) == _old_digest(first)
    assert history_file.same_content(_old_round_trip(first), first)


def test_value_the_old_encoder_refused_is_written_as_text() -> None:
    """A date or a set no longer stops the save; it is written as the file is."""
    part = {"when": datetime.date(2026, 12, 12), "kinds": {"low"}}
    with pytest.raises(TypeError):
        _old_digest(part)
    assert isinstance(history_file.digest(part), str)
    assert history_file.same_content({"when": "2026-12-12", "kinds": ["low"]}, part)


def test_unknown_object_still_refused() -> None:
    """Anything with no plain JSON form is still refused, never guessed at."""
    with pytest.raises(TypeError):
        history_file.digest({"thing": object()})
