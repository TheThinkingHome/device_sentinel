# Device Sentinel Rulebook: Code and Tests (CODE)

*Version: rulebook, 30 December 2026, on Device Sentinel 0.33.12. Index and how the IDs work: [Main__Rulebook.md](Main__Rulebook.md).*

This section covers how Device Sentinel's code is written and checked: the code standard, comments and the rule IDs they cite, the header on each file, the linters and the type checker, and how tests are written, pinned and fed. How a release is proven and shipped is under [REL](Rulebook__19_REL_Releases.md); how stored files are checked is under [STOR](Rulebook__18_STOR_Storage.md).

### CODE-01 Docstrings and Comments

**Each module and each function that is not trivial opens with a docstring in plain English that gives the decision and the reason for it.** The same text is never repeated in a comment block.
- **Inline comments:** say why, never narrate what the line does.
- **Names:** written out in full, except the standard Python short names such as `err`, `msg` and `ent`.
- **Standing alone:** a comment or docstring stands on its own. The reason comes first in plain words, and the ID of the rule in this rulebook follows at the end as a bookmark, written "(rule [UP-05](Rulebook__07_UP_Upstream_Outages.md#up-05-devices-of-a-down-upstream))".
- **What is cited:** comments and docstrings cite rule IDs and nothing else: no decision number, review, release history, person or date, since the rulebook and its record hold those.
- **Version numbers:** a version number stays only where the code itself compares with that version.
- **The code's own text:** its log lines, report wording, test messages and names carry no decision number either.
- **The tools:** `tools/check_comments.py` lists any line that breaks this, a phrase split across two lines included. `tools/compare_code.py` proves a change to comments alone changes no code, or with `--text`, that a change to words alone changes no logic.

*Proof:* [`test_rule_citations.py`](../tests/test_rule_citations.py).

### CODE-02 Citations Are Checked

**Each rule ID cited in the code or the tests must exist in the rulebook, and a test checks it. The check proves that a cited rule exists, not that it is the right one.**

*Proof:* [`test_rule_citations.py`](../tests/test_rule_citations.py).

### CODE-03 The Header on Each File

**Each Python, JavaScript and YAML file opens with a header above its docstring.** A new file carries it from the start.
- **What the header holds:** the copyright line, the GPL-3.0-or-later line pointing at the repository's LICENSE, the project line naming The Thinking Home and xeazy.com, the article link where the file has one, the repository link, and the stamp line naming the file, the release and the date.
- **JSON files:** these have no comments, and are covered by the LICENSE and the README.

*Proof:* [`tools/check_comments.py`](../tools/check_comments.py) reads the stamp line; no test checks the header.

### CODE-04 Lint and the Type Checker

**A rule nobody checks is not a rule.**
- **Lint:** GitHub lints the integration and its tests on each push. The linter's version is pinned, so a new linter release cannot turn an unrelated push red.
- **The type checker:** runs on the build, and must report no new error against the previous release.
- **Stale annotations:** a type annotation that no longer describes the code is a defect. It is fixed by making the code say what it does, never by silencing the checker.

*Proof:* `.github/workflows/lint.yml`, `tools/setup_container.sh`.

### CODE-05 Each Workflow Runs Read-Only

**Each GitHub workflow is limited to reading the repository's contents. So it never holds more access than its check needs, even if the repository's default is widened later. The one exception is the CodeQL workflow, which may also write security events, because it cannot post its findings without that.**

*Proof:* `.github/workflows/lint.yml`, `test.yml`, `validate.yml`, `codeql.yml`.

### CODE-06 The Event Loop and Background Jobs

**No file or folder is touched from Home Assistant's event loop.**
- **At setup:** a question about the file system asked during setup goes to a background job, once, with the look and the change in the same job.
- **When a job fails:** a background job's own failure is never left to Home Assistant. The code that starts it catches the failure, logs it with what started it, and carries on. So a report that cannot be written is a missing report, not a broken integration.
- **The Daily Brief:** a Daily Brief whose write failed is not emailed.
- **The dashboard:** a dashboard page is built from what is in memory. Anything a page needs from a file is read at setup, on a worker thread. The Brief tab once read the settings labels on the event loop, and Home Assistant logged a blocking call after each restart ([issue #34](https://github.com/TheThinkingHome/device_sentinel/issues/34)).

*Proof:* [`test_hardening.py`](../tests/test_hardening.py), [`test_reports.py`](../tests/test_reports.py), [`test_www_retired.py`](../tests/test_www_retired.py), [`test_dashboard_event_loop.py`](../tests/test_dashboard_event_loop.py).

### CODE-07 Pairing Two Lists States Its Intent

**Where two lists are walked side by side, the code says what a difference in length means. Lists built together in one function must match, and a mismatch is an error. Lists read from storage may differ, and the code says why beside it.**

*Proof:* [`test_hardening.py`](../tests/test_hardening.py).

### CODE-08 An Accepted Value Is Used

**A function that accepts a value uses it, or it does not accept it. The exception is a value that Home Assistant or a shared interface requires a function to accept, such as `hass` in a platform's setup or `user_input` in a settings step.**

*Proof:* [`test_trim.py`](../tests/test_trim.py).

### CODE-09 Setup Survives Information That Has Not Arrived

**A feature that reads other entities' states at setup must still work on a boot where those states have not yet arrived. It looks again only while information is still arriving, and stops either way once it has. An entity it creates once can be created late, when the feature becomes possible.**
- **A router integration that answers late (since 0.32.7):** the ties to its trackers are looked for each minute for 30 minutes after the first look. After that they are built when one of its trackers has a state again, however late, and not at the next registry change. While none has, nothing is rebuilt.

*Proof:* [`test_wifi_medium.py`](../tests/test_wifi_medium.py), [`test_wifi_outage.py`](../tests/test_wifi_outage.py), [`test_wifi_late_router.py`](../tests/test_wifi_late_router.py).

### CODE-10 Device Names Are Escaped

**A device, integration or area name may come from the device itself rather than the person, so it is escaped wherever Device Sentinel writes it: a page, a report file or a notification card.**

- **Since 0.28.11:** the brief sent to the persistent notification escapes its square and angle brackets, and the shared-address repair card escapes each name, as the state card does. Both are shown as Markdown. A push to `notify.persistent_notification` and the brief sent there are escaped the same way.
- **Files written beside others (since 0.28.11):** a report's temporary file and the probe file are opened so that a link left at their name is refused, never written through, as the storage copies are ([STOR-04](Rulebook__18_STOR_Storage.md#stor-04-last-good-copies)). A last-good copy that is a symbolic link is never read or restored from.
- **Owner only (since 0.29.0):** the report files and the probe file are created readable and writable by their owner alone (mode 600), as the storage copies are. They name the house's devices and when they failed, and nothing else on the host needs them. A probe file an earlier release made readable to all is narrowed at its next write.

*Proof:* [`test_hostile_names.py`](../tests/test_hostile_names.py), [`test_device_labels.py`](../tests/test_device_labels.py), [`test_wifi_addresses.py`](../tests/test_wifi_addresses.py).

### CODE-11 A File Is Split by Measuring

**A large file is split where counting the calls between its parts shows a seam, not where a guess puts one.**
- **What goes where:** each report is its own file, except the maintainer reports, which share one file. Recording and wording live apart, because they never call each other.
- **Tests first:** before a file is split, the tests are searched for imports from it. Where a thing has moved, the test imports it from its new home, rather than the old file pretending it is still there.
- **Proving a split:** each function is compared before and after, the suite passes, and each report is written again from real house data and matches byte for byte.
- **One name, one part (since 0.33.2):** the coordinator is made of many parts, and no two define the same name, except where one hands over to the other on purpose.

*Proof:* [`test_coordinator_parts.py`](../tests/test_coordinator_parts.py).

### CODE-12 Tests Are Named for Their Subject

**Each test file is named for the subject it proves, never for a release or a round of work. A large test file is split by subject, with each helper copied to each file that uses it, so each file reads on its own. The proof is that the collected test names are the same before and after.**

*Proof:* none found.

### CODE-13 No Test Depends on the Clock

**A test that reads the time of day is pinned to a clock of its own, or keeps its offsets on the past side of the moment it runs.**
- **Proving a pin:** a pin is proved by running the test at several hours of the day.
- **Why it matters:** a test that passes at one hour and fails at another is worse than no test, because it teaches that a red suite can be ignored.

*Proof:* [`test_brief_stitching.py`](../tests/test_brief_stitching.py), [`test_brief_window.py`](../tests/test_brief_window.py), [`test_learning_rhythm.py`](../tests/test_learning_rhythm.py), [`test_storage_timing.py`](../tests/test_storage_timing.py), [`test_untrusted_gaps.py`](../tests/test_untrusted_gaps.py).

### CODE-14 Each Settings Screen Is Checked Against Its Words

**Each settings screen is tested both ways: the fields it offers and the fields its text names are the same set. A section names and explains itself; its fields need a label and nothing more.**

*Proof:* [`test_hardening.py`](../tests/test_hardening.py).

### CODE-15 Tests Run With the Real Registry Wait

**Each test runs with the same short wait after a device or entity change that a running system has; no test gets instant updates. A test that changes the registry and then reads Device Sentinel's view of it lets the wait finish first.**

*Proof:* [`test_registry_bursts.py`](../tests/test_registry_bursts.py), [`helpers.py`](../tests/helpers.py).

### CODE-16 Panel Checks Use a Real House's Data

**A dashboard check is built from replies captured from a real house, not from samples made by hand.**

*Proof:* [`tools/panel_checks/check_real_device.js`](../tools/panel_checks/check_real_device.js), `check_device_finders.js`, `check_tables_hold_columns.js`.

### CODE-17 Test Data Names No Real Network

**The tests name invented Wi-Fi networks, never the owner's.**

*Proof:* none found.

### CODE-18 A Link Is Checked by Its Host

**A test that a link uses the house's external address reads the link apart and checks its scheme and host, never just whether the address appears somewhere in the text.**

*Proof:* [`test_device_labels.py`](../tests/test_device_labels.py).

### CODE-19 A Cut Is Recorded as Fully as a Build

**When a detection is cut back or an idea is dropped, the record keeps each attempt, why it failed, and the design that would work, so the ground is not walked again blind.**

*Proof:* procedure, not code.

### CODE-20 Each Read From Outside Is Checked

**Anything Device Sentinel reads from another integration or from Home Assistant's registries is checked before it is used: its shape, its type and whether it is there at all. A device's identifiers are read only through `identifier_values`, which takes any number of parts, and not taken apart as pairs. A read that fails costs only what it was for: one device's line, one card or one device's section of the diagnostics, not a whole page, the diagnostics download, a report or setup.**

- **Shapes seen in real houses:** an identifier with three parts (the hOn integration, issues #16 and #56); a reading that is text, a number, "unknown" or missing.
- **Connections:** Home Assistant takes each connection apart as a pair when a device is registered, so it can only store pairs. Connections may be read as pairs.
- **Home Assistant's own interfaces:** what Home Assistant offers integrations is used, never an internal slot in its data. An internal slot can change in any release: the Supervisor connection Device Sentinel once read there was left empty after each restart from Home Assistant 2026.12 ([UP-12](Rulebook__07_UP_Upstream_Outages.md#up-12-seeing-a-wi-fi-outage)).
- **Since 0.30.22:** the three ZHA readings that took identifiers apart as pairs read them through `identifier_values`; the Recommendations tab builds each card on its own, and the diagnostics download builds each device's section on its own.
- **Names held to the real libraries (since 0.33.12):** a field that is not there reads as nothing, so a wrong name fails in silence, and a made-up object in a test can have the same wrong name. Each field read from ZHA's, Z-Wave JS's and Matter's objects is checked against the library's own class where it is installed, and ZHA's tables are read from the library's own objects.

*Proof:* [`test_odd_identifiers.py`](../tests/test_odd_identifiers.py), [`test_one_bad_device.py`](../tests/test_one_bad_device.py), [`test_library_fields.py`](../tests/test_library_fields.py), [`test_supervisor_client.py`](../tests/test_supervisor_client.py).
