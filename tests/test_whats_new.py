# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_whats_new.py, Version: 0.32.12 (2026-12-26)

"""The What's New tab (rules DASH-21, REL-18).

After an update the tab shows every release the house has not seen,
from the last page it opened. The hide tick holds until the installed
version changes; the setting turns the tab off permanently. A new
install sees a welcome. The page's switches write the same settings as
the Extended Diagnostics screen, and its GitHub addresses fill the
issue forms by the forms' own field ids.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    CONF_SHARE_NAMES,
    CONF_STUDY_HARDWARE,
    CONF_WHATS_NEW,
    DATA_WHATS_NEW,
    WHATS_NEW_FROM,
    WHATS_NEW_HIDDEN,
    WHATS_NEW_SEEN,
    WHATS_NEW_WELCOME,
)
from custom_components.device_sentinel.whats_new import (
    WHATS_NEW_FILES,
    WHATS_NEW_FILE,
    load_whats_new,
    note_version,
    version_tuple,
)
from tests.helpers import setup_coordinator

ROOT = Path(__file__).resolve().parent.parent
PANEL = ROOT / "custom_components" / "device_sentinel" / "frontend" / "panel.js"
MANIFEST = ROOT / "custom_components" / "device_sentinel" / "manifest.json"
TEMPLATES = ROOT / ".github" / "ISSUE_TEMPLATE"


async def _call(client, **message):
    await client.send_json_auto_id(message)
    return await client.receive_json()


def _lines(*versions: str) -> dict:
    return {
        "welcome": "What you will see here.",
        "looking_for": ["**Lutron.**"],
        "releases": [
            {"version": v, "line": f"**Line {v}.**", "breaking": [f"Break {v}."] if v.endswith("8") else []}
            for v in versions
        ],
    }


# The record kept across starts


def test_release_numbers_compare_as_numbers():
    assert version_tuple("0.30.19") > version_tuple("0.30.9")
    assert version_tuple("0.31.0") > version_tuple("0.30.19")
    assert version_tuple(None) == (0,)
    assert version_tuple("0.30.x") == (0,)


def test_an_update_opens_the_page_from_the_version_before():
    record = note_version({}, "0.28.13", "0.30.19", True)
    assert record[WHATS_NEW_FROM] == "0.28.13"
    assert record[WHATS_NEW_HIDDEN] is False
    assert record[WHATS_NEW_WELCOME] is False


def test_an_update_starts_from_the_last_page_opened():
    # Hidden on 0.30.17 without ever opening its page, then updated
    # twice: the page shows everything since the page last opened.
    record = {WHATS_NEW_FROM: "0.30.15", WHATS_NEW_SEEN: "0.30.16", WHATS_NEW_HIDDEN: True, WHATS_NEW_WELCOME: False}
    record = note_version(record, "0.30.17", "0.30.19", True)
    assert record[WHATS_NEW_FROM] == "0.30.16"
    assert record[WHATS_NEW_HIDDEN] is False


def test_a_restart_on_the_same_version_keeps_the_hide():
    record = {WHATS_NEW_FROM: "0.30.18", WHATS_NEW_SEEN: "0.30.19", WHATS_NEW_HIDDEN: True, WHATS_NEW_WELCOME: False}
    assert note_version(record, "0.30.19", "0.30.19", True) == record


def test_a_new_install_sees_the_welcome():
    record = note_version(None, None, "0.30.19", False)
    assert record[WHATS_NEW_WELCOME] is True
    assert record[WHATS_NEW_FROM] is None


def test_a_house_from_before_the_tab_is_not_new():
    # Devices learned, but no version recorded: an update, not an install.
    record = note_version(None, None, "0.30.19", True)
    assert record[WHATS_NEW_WELCOME] is False


# What the page shows


async def test_the_page_shows_each_release_since_newest_first(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    coord.version = "0.30.19"
    coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: "0.30.16"}
    view = coord.whats_new_view(_lines("0.30.15", "0.30.16", "0.30.17", "0.30.18", "0.30.19", "0.30.20"))
    assert [row["version"] for row in view["releases"]] == ["0.30.19", "0.30.18", "0.30.17"]
    assert view["breaking"] == [{"version": "0.30.18", "text": "Break 0.30.18."}]
    assert view["since"] == "0.30.16"
    assert view["welcome"] is None
    assert view["version"] == "0.30.19"


async def test_an_update_to_a_latest_shows_its_summary_from_any_version(hass: HomeAssistant):
    """From the Latest before, from inside the line, or from the last
    pre-release: the same summary, with no version on each line."""
    coord = await setup_coordinator(hass)
    lines = load_whats_new()
    # The newest Latest, which a pre-release after it does not change.
    row = next(r for r in lines["releases"] if r.get("latest") is True)
    running = row["version"]
    coord.version = running
    for came_from in ("0.27.17", "0.29.8", "0.30.4", "0.30.20", "0.30.21", "0.30.22"):
        coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: came_from}
        view = coord.whats_new_view(lines)
        assert view["latest"] is True, came_from
        assert [r["line"] for r in view["releases"]] == row["lines"], came_from
        assert [b["text"] for b in view["breaking"]] == row["summary_breaking"], came_from
        assert view["since"] == came_from


def test_the_fix_release_carries_the_latest_summary_unchanged():
    """A fix release goes Latest with the summary before it word for
    word and its bug fix line last, so nobody reads a different story
    (rule REL-18)."""
    lines = load_whats_new()
    rows = {r["version"]: r for r in lines["releases"]}
    fix, before = rows["0.30.22"], rows["0.30.21"]
    assert fix["latest"] is True
    assert fix["lines"][:-1] == before["lines"]
    assert fix["lines"][-1].startswith("**Fixed: Recommendations that would not load.**")
    assert fix["summary_breaking"] == before["summary_breaking"]
    assert fix["breaking"] == []
    assert fix["line"] == fix["lines"][-1]


def test_the_0_31_line_latest_carries_its_summary():
    """0.31.12 goes Latest with its seven lines, its own fix line last,
    and the line's one breaking change in its summary list, none of its
    own (rules DASH-21, REL-18)."""
    rows = {r["version"]: r for r in load_whats_new()["releases"]}
    latest = rows["0.31.12"]
    assert latest["latest"] is True
    assert len(latest["lines"]) == 7
    assert latest["line"] == latest["lines"][-1] and latest["line"].startswith("**Fixed.**")
    assert latest["breaking"] == []
    assert [text.split(":**")[0] for text in latest["summary_breaking"]] == ["**More Recommendations in Simple Mode"]


async def test_an_update_to_the_0_32_latest_shows_its_summary(hass: HomeAssistant):
    """0.32.12 gathers the 0.32 line as Latest: from the 0.31 Latest or
    any 0.32 pre-release, its six lines and the
    line's five breaking changes, once each (rules DASH-21, REL-18)."""
    coord = await setup_coordinator(hass)
    lines = load_whats_new()
    row = next(r for r in lines["releases"] if r["version"] == "0.32.12")
    assert row["latest"] is True and row["breaking"] == [] and "\n" not in row["line"]
    coord.version = "0.32.12"
    for came_from in ("0.30.23", "0.31.12", "0.32.0", "0.32.10", "0.32.11"):
        coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: came_from}
        view = coord.whats_new_view(lines)
        assert view["latest"] is True, came_from
        assert len(view["releases"]) == 6, came_from
        assert len(view["breaking"]) == 5, came_from
    # These went out as pre-releases, so neither is a Latest here.
    for version in ("0.32.10", "0.32.11"):
        earlier = next(r for r in lines["releases"] if r["version"] == version)
        assert not {"latest", "lines", "summary_breaking"} & set(earlier) and earlier["line"], version


async def test_an_update_to_the_0_31_latest_shows_one_breaking_change(hass: HomeAssistant):
    """From the 0.30 Latest or any 0.31 pre-release, the same seven lines
    and the one breaking change (rules DASH-21, REL-18)."""
    coord = await setup_coordinator(hass)
    lines = load_whats_new()
    coord.version = "0.31.12"
    for came_from in ("0.30.21", "0.30.23", "0.31.4", "0.31.11"):
        coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: came_from}
        view = coord.whats_new_view(lines)
        assert view["latest"] is True, came_from
        assert len(view["releases"]) == 7, came_from
        assert len(view["breaking"]) == 1, came_from


def test_the_second_fix_release_adds_its_own_line_last():
    """The next fix release keeps the summary and the first fix, word for
    word, and adds its own fix line last (rule REL-18)."""
    lines = load_whats_new()
    rows = {r["version"]: r for r in lines["releases"]}
    fix, before = rows["0.30.23"], rows["0.30.22"]
    assert fix["latest"] is True
    assert fix["lines"][:-1] == before["lines"]
    assert fix["lines"][-1].startswith("**Fixed: Wi-Fi watching after a restart.**")
    assert fix["summary_breaking"] == before["summary_breaking"]
    assert fix["breaking"] == []
    assert fix["line"] == fix["lines"][-1]


async def test_a_restart_on_a_latest_shows_nothing_new(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    lines = load_whats_new()
    coord.version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: coord.version}
    view = coord.whats_new_view(lines)
    assert view["latest"] is False and view["releases"] == [] and view["breaking"] == []


async def test_a_pre_release_keeps_its_release_lines(hass: HomeAssistant):
    """A Latest's summary is only for the Latest itself: a later
    pre-release shows the release lines, the Latest's own line among them."""
    coord = await setup_coordinator(hass)
    lines = _lines("0.30.20", "0.30.22")
    lines["releases"].append({
        "version": "0.30.21", "latest": True, "line": "**Latest.**",
        "lines": ["**One.**", "**Two.**"], "breaking": [], "summary_breaking": ["Break."],
    })
    coord.version = "0.30.22"
    coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: "0.30.20"}
    view = coord.whats_new_view(lines)
    assert view["latest"] is False
    assert [r["line"] for r in view["releases"]] == ["**Line 0.30.22.**", "**Latest.**"]
    # The Latest's summary list is not its own release's change.
    assert view["breaking"] == []
    coord.version = "0.30.21"
    view = coord.whats_new_view(lines)
    assert view["latest"] is True
    assert [r["line"] for r in view["releases"]] == ["**One.**", "**Two.**"]
    assert view["breaking"] == [{"version": "0.30.21", "text": "Break."}]


async def test_a_pre_release_after_latests_lists_each_change_once(hass: HomeAssistant):
    """A house that last opened the page on 0.30.21, 0.30.22 or 0.30.23
    and updates to 0.31.11 sees only the one breaking change of the 0.31
    line, from 0.31.4. The Latests' summary lists restate the 0.30 line it
    was already shown, so they are not listed again, twice over (rules
    DASH-21, REL-18)."""
    coord = await setup_coordinator(hass)
    lines = load_whats_new()
    coord.version = "0.31.11"
    for came_from, versions in (
        ("0.30.21", ["0.31.4"]),
        ("0.30.22", ["0.31.4"]),
        ("0.30.23", ["0.31.4"]),
        ("0.31.7", []),
    ):
        coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: came_from}
        view = coord.whats_new_view(lines)
        assert view["latest"] is False, came_from
        assert [row["version"] for row in view["breaking"]] == versions, came_from


async def test_a_change_named_by_two_releases_is_listed_once(hass: HomeAssistant):
    """The same words in two releases show once, under the newer (rule
    DASH-21)."""
    coord = await setup_coordinator(hass)
    lines = _lines("0.30.16", "0.30.17", "0.30.18", "0.30.19")
    lines["releases"][1]["breaking"] = ["Same."]
    lines["releases"][3]["breaking"] = ["Same.", "Other."]
    coord.version = "0.30.19"
    coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: "0.30.16"}
    view = coord.whats_new_view(lines)
    assert [(row["version"], row["text"]) for row in view["breaking"]] == [
        ("0.30.19", "Same."), ("0.30.19", "Other."), ("0.30.18", "Break 0.30.18."),
    ]


async def test_a_new_install_of_a_latest_sees_the_welcome(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    coord.version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: None, WHATS_NEW_WELCOME: True}
    view = coord.whats_new_view(load_whats_new())
    assert view["welcome"] and view["latest"] is False


async def test_a_new_install_shows_the_welcome(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    coord.data[DATA_WHATS_NEW] = {WHATS_NEW_FROM: None, WHATS_NEW_WELCOME: True}
    view = coord.whats_new_view(_lines("0.30.19"))
    assert view["welcome"] == "What you will see here."


async def test_the_tick_hides_the_tab_and_the_setting_turns_it_off(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    assert coord.whats_new_shown() is True
    coord.whats_new_hide(True)
    assert coord.whats_new_shown() is False
    coord.whats_new_hide(False)
    hass.config_entries.async_update_entry(coord.entry, options={**coord.entry.options, CONF_WHATS_NEW: False})
    await hass.async_block_till_done()
    assert coord.whats_new_shown() is False


async def test_a_damaged_file_shows_nothing_new(hass: HomeAssistant, tmp_path):
    broken = tmp_path / "whats_new.json"
    broken.write_text("{not json", encoding="utf-8")
    assert load_whats_new(broken) == {}
    coord = await setup_coordinator(hass)
    view = coord.whats_new_view({})
    assert view["releases"] == [] and view["breaking"] == [] and view["looking_for"] == []


# The commands


async def test_opening_the_page_marks_it_seen(hass: HomeAssistant, hass_ws_client):
    coord = await setup_coordinator(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/whats_new")
    assert reply["success"], reply
    assert coord.data[DATA_WHATS_NEW].get(WHATS_NEW_SEEN) is None
    reply = await _call(client, type="device_sentinel/whats_new", seen=True)
    assert reply["success"], reply
    assert coord.data[DATA_WHATS_NEW][WHATS_NEW_SEEN] == coord.version
    status = (await _call(client, type="device_sentinel/status"))["result"]
    assert status["whats_new"] is True


async def test_the_hide_command_hides_the_tab(hass: HomeAssistant, hass_ws_client):
    await setup_coordinator(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/whats_new_hide", hidden=True)
    assert reply["success"] and reply["result"] == {"shown": False}
    status = (await _call(client, type="device_sentinel/status"))["result"]
    assert status["whats_new"] is False


async def test_only_hardware_this_house_has_is_offered(hass: HomeAssistant, hass_ws_client):
    MockConfigEntry(domain="tado").add_to_hass(hass)
    await setup_coordinator(hass)
    client = await hass_ws_client(hass)
    study = (await _call(client, type="device_sentinel/whats_new"))["result"]["study"]
    labels = [row["label"] for row in study]
    assert "Tado" in labels
    # Problem Sensors and Polling is run by the Extended Diagnostics
    # switch, not offered as a box.
    assert "Problem Sensors and Polling" not in labels
    assert "Sonos" not in labels


async def test_a_switch_on_the_page_is_the_setting(hass: HomeAssistant, hass_ws_client):
    MockConfigEntry(domain="tado").add_to_hass(hass)
    coord = await setup_coordinator(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/whats_new_switch", extended=True)
    assert reply["success"], reply
    await hass.async_block_till_done()
    reply = await _call(client, type="device_sentinel/whats_new_switch", study="Tado", on=True)
    assert reply["success"], reply
    await hass.async_block_till_done()
    assert coord.entry.options[CONF_STUDY_HARDWARE] == ["Tado"]
    study = (await _call(client, type="device_sentinel/whats_new"))["result"]["study"]
    assert {"label": "Tado", "on": True} in study
    await _call(client, type="device_sentinel/whats_new_switch", study="Tado", on=False)
    await hass.async_block_till_done()
    assert coord.entry.options[CONF_STUDY_HARDWARE] == []
    await _call(client, type="device_sentinel/whats_new_switch", share_names=False)
    await hass.async_block_till_done()
    assert coord.entry.options[CONF_SHARE_NAMES] is False


async def test_hardware_the_house_lacks_cannot_be_switched_on(hass: HomeAssistant, hass_ws_client):
    coord = await setup_coordinator(hass)
    client = await hass_ws_client(hass)
    reply = await _call(client, type="device_sentinel/whats_new_switch", study="Sonos", on=True)
    assert not reply["success"]
    assert not coord.entry.options.get(CONF_STUDY_HARDWARE)


# The shipped lines (rule REL-18)


def test_the_running_release_has_its_line():
    version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    lines = load_whats_new(WHATS_NEW_FILE)
    assert version in [row["version"] for row in lines["releases"]]
    assert isinstance(lines["welcome"], str) and lines["welcome"]


def test_every_line_is_one_line_with_a_bold_lead():
    for row in load_whats_new(WHATS_NEW_FILE)["releases"]:
        assert re.fullmatch(r"\d+\.\d+\.\d+", row["version"]), row
        assert row["line"].startswith("**") and "\n" not in row["line"], row
        assert "—" not in row["line"], row
        for text in [*(row.get("breaking") or []), *(row.get("summary_breaking") or [])]:
            assert "—" not in text, row
        if not row.get("latest"):
            assert "summary_breaking" not in row, row
        for text in row.get("lines") or []:
            assert text.startswith("**") and "\n" not in text and "—" not in text, row
        if row.get("latest"):
            assert row.get("lines"), row


# The GitHub forms the page fills (rule DASH-21)


def _field_ids(name: str) -> set[str]:
    form = yaml.safe_load((TEMPLATES / name).read_text(encoding="utf-8"))
    return {item["id"] for item in form["body"] if "id" in item}


def _page_forms() -> dict:
    panel = PANEL.read_text(encoding="utf-8")
    start = panel.index("const WN_FORMS = ") + len("const WN_FORMS = ")
    end = panel.index(";\n// end WN_FORMS")
    return json.loads(panel[start:end])


def _form(name: str) -> dict:
    return yaml.safe_load((TEMPLATES / name).read_text(encoding="utf-8"))


# GitHub fills only text boxes from an address, never a dropdown or a
# tick box, so the page leaves those to GitHub (rule DASH-21).
FILLED_BY_GITHUB_ONLY = {"dropdown"}


def _items(template: str) -> list[dict]:
    return [item for item in _form(template)["body"] if "id" in item]


def test_the_page_has_every_field_of_each_form_in_its_order():
    """A field the form adds later, or one renamed, fails here rather than
    leaving the person with a GitHub box the page never asked about. A
    dropdown is asked only on GitHub, since an address cannot fill it."""
    forms = _page_forms()
    for kind, template in (("problem", "bug_report.yml"), ("feature", "feature_request.yml"), ("contribute", "contribution.yml")):
        page = forms[kind]
        assert page["template"] == template
        ids = [item["id"] for item in _items(template) if item["type"] not in FILLED_BY_GITHUB_ONLY]
        shown = [field["id"] for field in page["fields"] if field["kind"] != "title"]
        assert shown == ids, (kind, shown, ids)
        required = {item["id"] for item in _items(template)
                    if (item.get("validations") or {}).get("required") and item["type"] not in FILLED_BY_GITHUB_ONLY}
        marked = {field["id"] for field in page["fields"] if field.get("required") and field["kind"] != "title"}
        assert marked == required, (kind, marked, required)


def test_the_page_never_fills_a_dropdown_or_tick_box():
    """A choice made on the page came out as "None" on GitHub, since an
    address fills only text boxes. The page asks only what it can fill."""
    forms = _page_forms()
    for kind, template in (("problem", "bug_report.yml"), ("feature", "feature_request.yml"), ("contribute", "contribution.yml")):
        types = {item["id"]: item["type"] for item in _items(template)}
        for field in forms[kind]["fields"]:
            assert field["kind"] != "choice", (kind, field)
            if field["kind"] in ("title", "line", "text", "versions"):
                assert types.get(field["id"], "input") in ("input", "textarea"), (kind, field["id"], types.get(field["id"]))
    panel = PANEL.read_text(encoding="utf-8")
    assert '"choice"' not in panel


def test_the_contribution_forms_dropdown_stays_on_github():
    kind = next(item for item in _form("contribution.yml")["body"] if item.get("id") == "kind")
    assert kind["type"] == "dropdown"
    assert all(field["id"] != "kind" for field in _page_forms()["contribute"]["fields"])


def test_a_form_without_a_set_title_asks_for_one():
    forms = _page_forms()
    for kind, template in (("problem", "bug_report.yml"), ("feature", "feature_request.yml")):
        assert not _form(template).get("title")
        assert forms[kind]["fields"][0]["kind"] == "title"
    assert _form("contribution.yml")["title"] == forms["contribute"]["title_prefix"]


def test_the_page_downloads_only_files_the_server_may_give():
    named = {name for form in _page_forms().values() for field in form["fields"] for name in field.get("files", [])}
    assert named == set(WHATS_NEW_FILES)


async def test_a_forms_file_is_downloaded_from_device_sentinels_folder(hass: HomeAssistant, hass_ws_client):
    await setup_coordinator(hass)
    folder = Path(hass.config.path("device_sentinel"))
    await hass.async_add_executor_job(lambda: folder.mkdir(parents=True, exist_ok=True))
    await hass.async_add_executor_job((folder / "classification.md").write_text, "# Classification\n", "utf-8")
    client = await hass_ws_client(hass)
    view = (await _call(client, type="device_sentinel/whats_new"))["result"]
    assert view["files"].get("classification.md") == len("# Classification\n")
    reply = await _call(client, type="device_sentinel/whats_new_file", name="classification.md")
    assert reply["success"] and reply["result"]["text"] == "# Classification\n"
    reply = await _call(client, type="device_sentinel/whats_new_file", name="stack_probe.md.2")
    assert not reply["success"] and reply["error"]["code"] == "not_found"


async def test_no_other_file_can_be_asked_for(hass: HomeAssistant, hass_ws_client):
    await setup_coordinator(hass)
    client = await hass_ws_client(hass)
    for name in ("../secrets.yaml", "device_sentinel.storage", "/config/secrets.yaml"):
        reply = await _call(client, type="device_sentinel/whats_new_file", name=name)
        assert not reply["success"], name


def test_every_link_in_the_shipped_lines_opens_a_published_wiki_page():
    """A wrong page name opens a blank create-this-page screen, so each
    link is pinned like the integration's other wiki links (rule REL-14)."""
    from tests.test_hardening import PUBLISHED_PAGES, _page_of  # noqa: PLC0415

    lines = load_whats_new(WHATS_NEW_FILE)
    texts = [lines["welcome"], lines.get("help_intro") or "", *lines["looking_for"]]
    for row in lines["releases"]:
        texts += [row["line"], *(row.get("breaking") or []), *(row.get("summary_breaking") or [])]
    links = [url for text in texts for url in re.findall(r"\]\((https://[^)\s]+)\)", text)]
    assert links, "the welcome links the wiki"
    # The help card may also link the repository itself, its review
    # discussion and Latency Sentinel's repository, each written out here
    # so a slip in any is caught.
    outside = {
        "https://github.com/TheThinkingHome/device_sentinel",
        "https://github.com/TheThinkingHome/device_sentinel/discussions/63",
        "https://github.com/TheThinkingHome/latency_sentinel",
    }
    for url in links:
        if url in outside:
            continue
        assert url.startswith("https://github.com/TheThinkingHome/device_sentinel/wiki/"), url
        assert _page_of(url) in PUBLISHED_PAGES, url


def test_the_help_card_ships_its_title_sentence_and_three_items():
    """The help card's words live in the shipped file, so they can change
    with a release without touching the page (rule DASH-21)."""
    lines = load_whats_new(WHATS_NEW_FILE)
    assert lines["help_title"] == "From the Developers"
    assert lines["help_intro"].startswith("Device Sentinel is almost out of beta")
    assert len(lines["looking_for"]) == 3
    assert all(text.startswith("**") for text in lines["looking_for"])
    # The help link in the card's title opens the review discussion.
    assert lines["discussion"] == "https://github.com/TheThinkingHome/device_sentinel/discussions/63"


def test_the_latency_sentinel_item_links_its_repository():
    """The second project is named with a link to its repository, now that
    it has a release to install."""
    lines = load_whats_new(WHATS_NEW_FILE)
    item = next(text for text in lines["looking_for"] if "Latency Sentinel" in text)
    assert "](https://github.com/TheThinkingHome/latency_sentinel)" in item


def test_a_removed_card_is_shown_as_a_breaking_change():
    """The release that took the Confirm Battery Replacement card off
    Recommendations says so in What's New, where an updater reads it
    before anything else (rules DASH-21, BAT-07)."""
    row = next(r for r in load_whats_new(WHATS_NEW_FILE)["releases"] if r["version"] == "0.32.4")
    assert any("Confirm Battery Replacement card is gone" in text for text in row["breaking"])
