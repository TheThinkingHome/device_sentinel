# Device Sentinel Rulebook: Problem List (LIST)

*Version: rulebook, 27 December 2026, on Device Sentinel 0.33.0. Index and how the IDs work: [Main__Rulebook.md](Main__Rulebook.md).*

The Problem List is Home Assistant's to-do list of what is wrong with the house's devices. This section covers what an item is, the kinds of problem and their words, acknowledgment, the order, when a problem is announced, what counts as a recovery and how an item leaves. What a push, the persistent card and the bus events do with an item is under [NOTE](Rulebook__12_NOTE_Notifications.md). How each problem is judged is under [FRZ](Rulebook__05_FRZ_Freeze.md), UNAV, BAT and SIG. An upstream outage is under [UP](Rulebook__07_UP_Upstream_Outages.md), muting is under [MUTE](Rulebook__03_MUTE_Muting_and_Exclusion.md), and the Problem List at the head of the dashboard's Daily Brief tab ([DASH-02](Rulebook__14_DASH_Dashboard.md)) is under [DASH](Rulebook__14_DASH_Dashboard.md).

### LIST-01 One Item Per Device

**The Problem List holds one item per device.** The item is keyed by its Home Assistant device and named by the person's name for it.
- **Several problems:** a device with several problems carries them as kinds on that one item, never as two items. The item names the worst of them ([LIST-15](#list-15-the-reason-comes-first)).
- **Not on it (since 0.32.9; James, 24 December 2026):** one device with short drop-outs, which the Daily Brief lists instead ([BRIEF-19](Rulebook__13_BRIEF_Daily_Brief.md#brief-19-short-drop-outs)). Several at once make one item ([SIG-29](Rulebook__10_SIG_Signal.md#sig-29-several-devices-with-short-drop-outs-at-once)).
- **Device Sentinel owns the list:** there is no add box, and an item typed by hand is removed at setup. Each item's text is rewritten from the detections at each change, so an edit does not stick.

*Proof:* [`test_todo.py`](../tests/test_todo.py).

### LIST-02 The Kinds and Their Words

**There are eight kinds: flapping, unavailable, frozen, unknown, never reported, low battery, falling battery and railed signal.** Worst first, the order is the one above. Since 0.32.9 flapping is recorded and fired on the bus but is no Problem List item ([SIG-17](Rulebook__10_SIG_Signal.md#sig-17-short-drop-outs)).
- **The words people see:** each surface that puts a kind into words, the push and the notification card among them, uses the Daily Brief's word for it in its own sentence shape, so a raw key never reaches a person. The Problem List's items lead with a reason ([LIST-15](#list-15-the-reason-comes-first)).
- **A full date takes "on" (since 0.30.5):** an item's sentence puts "on" before a date written out with its year, "Stopped reporting on November 23, 2026 at 2:23 AM.", never "at" twice. "Since" and "discovered" stay.
- **Each kind's words:** flapping "dropped out N times", unavailable "became unavailable" (a hub "went down"), frozen "stopped reporting", unknown "went unknown", "never reported", a low battery "battery dropped to its 15% threshold on Oct 24. It reads 14% now" (see [BAT](Rulebook__09_BAT_Battery.md)), a falling battery "battery running down" and "signal railed".
- **Stored names:** these are fixed, because automations trigger on them: flapping, unavailable, frozen, unknown, never_reported, low_battery, falling_battery, railed_signal.
- **Three families:** the first five are a device not reporting, the two battery kinds are battery, and railed signal is signal.
- **Upstream outages:** an upstream outage stands in for its devices with a row of its own, which is not a kind (see [UP](Rulebook__07_UP_Upstream_Outages.md)).

*Proof:* [`test_falling_surfaces.py`](../tests/test_falling_surfaces.py), [`test_notifications.py`](../tests/test_notifications.py), [`test_brief_wording.py`](../tests/test_brief_wording.py), [`test_problem_words.py`](../tests/test_problem_words.py).

### LIST-03 Acknowledgment

**Ticking an item acknowledges it.** The item stays on the list, keeps its check time and keeps updating as kinds join or leave.
- **On the phone:** a ticked item is silent until the device's last problem clears, and then its recovery is pushed. The bus still hears each change, so automations keep working.
- **What it covers:** the acknowledgment covers the device, not one kind, so a new problem joining the item does not undo it.
- **How long it lasts:** until the device's last problem clears and the item is deleted, so the next failure is a new problem.
- **Unticking:** reopens the item, and its fault fires on the bus again, marked as a renewal.
- **Deleting:** deleting an item whose problem still stands is the firmer undo. The item comes back and its fault fires on the bus again.
- **No phone push for either:** neither is announced on the phone, since the person just acted on the item.
- **Only an admin (since 0.28.12):** a tick, an untick or a delete from a user who is not an admin is refused, as the dashboard's own acknowledgment is. An automation that runs on its own carries no user and still may. A script a person starts, such as from a button on a wall tablet, acts as that person, so a non-admin's is refused too. Assist, a conversation agent or an AI tool acts with no user to check, so a tick or a delete from them is refused outright: a list a person shows to Assist ([LIST-14](#list-14-hidden-from-assist-until-a-person-shows-it)) can be read there, never ticked or deleted. Home Assistant lets any user operate any entity, so without this a household member's account, or a wall tablet signed in as one, could silence a problem.

*Proof:* [`test_todo.py`](../tests/test_todo.py), [`test_falling_surfaces.py`](../tests/test_falling_surfaces.py), [`test_non_admin.py`](../tests/test_non_admin.py), [`test_problem_list_admin_only.py`](../tests/test_problem_list_admin_only.py).

### LIST-04 The Order

**Open items come first, by device name. Acknowledged items follow, oldest acknowledgment first, so the checked block reads as a steady history. A person's own reordering does not stick.**
- **The sentence over it (since 0.30.13; James, 28 November 2026):** the dashboard's Problem List says "13 problems, by device name. 1 acknowledged.", the order it is in. It said "worst first", which held for the problems on one row and not for the rows.

*Proof:* [`test_todo.py`](../tests/test_todo.py).

### LIST-05 The Additions Journal

**Each new item, and each kind joining an item, adds the device, its name, the kind and the time to a journal of the newest 100 entries.** The pushes are worked out by the same pass that updates the list, not from the raw detections. The diagnostics download carries the journal (see [STOR](Rulebook__18_STOR_Storage.md)).

*Proof:* [`test_todo.py`](../tests/test_todo.py).

### LIST-06 A Problem Is Announced Once

**A problem is announced once. These guards hold on the phone and the bus alike.**
- **Same family:** a kind arriving on an item that already carries a kind of the same family is the same problem said differently, and is not announced again. So a worsening inside the family, such as frozen becoming unavailable, sends no push and no new fault.
- **Another family:** a kind of another family is announced.
- **The battery exception:** a battery running down that crosses into low is announced, on the phone and the bus alike.
- **Back within 60 seconds:** a kind that ends and returns within 60 seconds carries on the problem that just closed. The item stays, the record keeps one opening, and nothing is announced.
- **When an item clears:** so an item whose last problem clears stays on the list for 60 seconds before it is deleted, and its recovery is announced then, dated when it cleared.
- **In the startup window:** the item goes at once, and its recovery waits for the window to shut (see [WATCH-10](Rulebook__02_WATCH_What_Is_Watched.md#watch-10-the-startup-grace)).
- **Entities not yet loaded:** a device whose entities are in the registry but have not yet loaded keeps the verdict it had.
- **Unknown since the start:** an entity that reads unknown because nothing has arrived from it since the start counts for nothing. It starts no unknown problem, and it ends none. It counts once it has given a value in this run.
- **Moves inside the family:** the kind a move inside the family leaves is no recovery (see [LIST-08](#list-08-a-recovery-goes-one-way)).

*Proof:* [`test_incident_settling.py`](../tests/test_incident_settling.py), [`test_escalation_read.py`](../tests/test_escalation_read.py), [`test_todo.py`](../tests/test_todo.py), [`test_parked_item_holds.py`](../tests/test_parked_item_holds.py), [`test_phone_push_rules.py`](../tests/test_phone_push_rules.py).

### LIST-07 A Worse Problem Replacing a Lesser One

**A kind that ends because a worse one took its place in the same pass is a change, not a recovery.**
- **In the record:** its record is marked, it names no cause, and it is not counted as a problem that ended.
- **How it reads:** as one change, "was marked unavailable from frozen", or "battery was marked low from running down" for a forecast coming true.
- **Older records:** a record from before 0.22.26 carries no mark and reads as it did.
- **On the bus:** the bus treats it the same way (see [LIST-08](#list-08-a-recovery-goes-one-way)).

*Proof:* [`test_escalation_read.py`](../tests/test_escalation_read.py), [`test_todo.py`](../tests/test_todo.py).

### LIST-08 A Recovery Goes One Way

**A recovery is announced only when a device that was not reporting, for any reason, starts reporting again. Frozen to unavailable is the device getting worse, never a recovery. Unavailable to frozen happens only in a restart of Home Assistant or a coordinator, is false, and is not reported. This holds on the bus, in the record, in the Daily Brief and on the phone.**

*Proof:* [`test_recovery_one_way.py`](../tests/test_recovery_one_way.py), [`test_freeze_unavailable_split.py`](../tests/test_freeze_unavailable_split.py).

### LIST-09 An Item That Leaves Without Recovering

**An item whose device stopped being watched, or was muted, leaves silently.**
- **Stopped being watched:** set aside, excluded or removed from Home Assistant. The record says the device was set aside, or "removed from Home Assistant" for a removal, not that the problem ended. The bus hears a withdrawal (see [NOTE](Rulebook__12_NOTE_Notifications.md)).
- **Muted:** an item that leaves because a person muted the device leaves silently too (see [MUTE](Rulebook__03_MUTE_Muting_and_Exclusion.md)).
- **The verdict:** a device that stops being watched loses its verdict at once.
- **What is kept:** a device set aside keeps its record, its counts and its history. An excluded device's record is discarded at the next local midnight (see [MUTE](Rulebook__03_MUTE_Muting_and_Exclusion.md)), and a removed device's is held 30 days (see [WATCH](Rulebook__02_WATCH_What_Is_Watched.md)).
- **How long it was down:** for a recovered device, this is measured from when its trouble began, not from the item's own older stamp.
- **Where that starts, for a device not reporting:** trouble that began as a freeze counts from the device's last report. Trouble that began as unavailable or unknown counts from when it went. A device taken back from being set aside counts from when it was watched again.
- **Everything else:** other kinds, and any case without those times, count from the opening of the problem the recovery closes.
- **Where it shows:** that figure is the length on the bus and in the record.

*Proof:* [`test_set_aside_silent.py`](../tests/test_set_aside_silent.py), [`test_exclusions.py`](../tests/test_exclusions.py), [`test_journal.py`](../tests/test_journal.py), [`test_removed_hold.py`](../tests/test_removed_hold.py).

### LIST-10 Never Reported Is Dated Discovered

**A never-reported device's time reads "discovered", since it is when watching began, not when anything failed. A device that has ever spoken leaves the kind for good. One with learned history is never never reported, whatever its clock says.**

*Proof:* [`test_brief_wording.py`](../tests/test_brief_wording.py), [`test_clock_loss.py`](../tests/test_clock_loss.py), [`test_problem_words.py`](../tests/test_problem_words.py), [`tools/panel_checks/check_problem_list.js`](../tools/panel_checks/check_problem_list.js).

### LIST-11 An Opening Is Kept While Its Item Stands

**The record of when a problem opened is kept for as long as the problem is on the list, whatever its age.**
- **After it leaves:** once the problem leaves the list, by recovering, by deletion, by a mute, or by the device being set aside, it ages out on the usual 14 days. Unmuting opens a fresh problem.
- **Excluded devices:** an excluded device's record goes at the next local midnight instead (see [LIST-09](#list-09-an-item-that-leaves-without-recovering)).
- **Acknowledged items:** an acknowledgment does not release it, since the item stays on the list.
- **Each problem's own start (since 0.28.10):** an item keeps each problem's start for as long as it holds that problem. A row is dated from the problem it names first: "unavailable, battery 0%" from when the device went, not from the older battery fault. An earlier day of the Daily Brief tab dates a problem the list still holds from the list's start, and lists it though its opening has left the incident log, which reopens an unavailable problem at a restart or a bridge outage.

*Proof:* [`test_journal.py`](../tests/test_journal.py), [`test_problem_start_dates.py`](../tests/test_problem_start_dates.py).

### LIST-12 A Lost Clocks File

**When the file holding each device's last report time is missing or damaged at a start, the affected devices have their clocks restarted at that load.**
- **Which devices:** each device with learned history, or first seen more than 48 hours before and not stored as never reported. The time before counts as unwatched.
- **Frozen devices:** a device frozen when the clocks were lost stays frozen until it reports.
- **What the person sees:** a system event and a Daily Brief sentence name the moment. No Repairs card is raised.

*Proof:* [`test_clock_loss.py`](../tests/test_clock_loss.py), [`test_storage_tables.py`](../tests/test_storage_tables.py).

### LIST-13 An Outage Row Carries Its Time

**The row standing in for an upstream outage is dated from the moment the upstream went down.**
- **Each kind of upstream:** this holds for a broker, a bridge, a Wi-Fi network or a whole integration. An integration is dated from the first of its entries to fall.
- **The push:** the push that goes with it carries no time. The moment the upstream went down decides when the push may go, once the outage has settled (see [UP](Rulebook__07_UP_Upstream_Outages.md)).

*Proof:* [`test_entry_outages.py`](../tests/test_entry_outages.py), [`test_upstream_reporting.py`](../tests/test_upstream_reporting.py).

### LIST-14 Hidden From Assist Until a Person Shows It

**The Problem List is hidden from Assist, every conversation agent including an AI one, and the voice assistants, the first time it is set up on 0.28.11 or later. A person who wants Assist to see it turns that on under Settings, Voice assistants, Expose, and the choice is kept.**
- **Why:** Home Assistant shows a to-do list to Assist by default. An agent could then read the house's problems and mark an item done, which takes it off the card and out of the alerts ([NOTE-08](Rulebook__12_NOTE_Notifications.md#note-08-acknowledgment-silences-people)), on a spoken word or on text a device carries in its name.
- **Once:** the list's own registry options record that it was hidden, so it is never hidden again after a person shows it. A house that had shown it before 0.28.11 has it hidden once at the upgrade.
- **When Home Assistant's exposure settings are not loaded:** nothing is marked, and it is tried at the next start.

*Proof:* [`test_problem_list_assist.py`](../tests/test_problem_list_assist.py).

### LIST-15 The Reason Comes First

**Each Problem List item leads with one short reason for why the device is on it, and what else is known follows as details in whole sentences (since 0.32.9; James, 24 December 2026).** James: "For a person who scans when looking at the screen, I have to stop and read each problem."
- **The reasons, worst first:** Hub down, Network down, Broker down, Integration down, Stopped updating, Dead battery, Possible dead battery, Stopped reporting, Unavailable, Never reported, Recovering, Low battery, Battery falling, Short drop-outs, Signal railed. A device with several problems shows the worst; its details tell each.
- **Dead battery:** a device that was low on battery and has been unavailable or frozen for two days or more, the same test that ends a forecast ([BAT-15](Rulebook__09_BAT_Battery.md#bat-15-forecasts-are-kept-and-scored)). Under two days it is a possible dead battery.
- **Possible dead battery (since 0.33.0; James, 26 December 2026):** a device whose battery was low and that then stopped reporting or became unavailable, in its first two days. "I bet you can say 100% of the time that a device that has a low battery that goes to unavailable or frozen has a dead battery." The details give the level it had, which is the last one the device reported, and the battery to check: "Its battery was at 7% when it stopped reporting. Check and replace 3× AA." Any level can stand there. One above the threshold is told with it: "Its battery dropped to its 10% threshold on Dec 26, and was at 20% when it stopped reporting." A battery whose type is not known, or that is recharged, reads "Check its battery, and replace or recharge it." Before, it read Stopped reporting or Unavailable, with the low battery in its details.
- **When it is not said:** while the device's hub is down, or is back and its devices are reconnecting; and when the last level reads like a new battery ([BAT-03](Rulebook__09_BAT_Battery.md#bat-03-low-battery)).
- **Nothing said twice (since 0.32.10; James, 24 December 2026):** the details say what the reason does not. A device that is unavailable or never reported, with nothing more known, has none: its row said "Unavailable" and then "Home Assistant shows it as unavailable." Home Assistant's to-do list, which has no SINCE, says when.
- **Unknown** reads Unavailable, since the device cannot be used either way; its details say Home Assistant has no reading for it.
- **Colour:** red for a device that is not working, amber for one that is and needs attention: Recovering, Low battery, Battery falling, Short drop-outs and Signal railed.
- **On the dashboard:** the columns are DEVICE, REASON, DETAILS, INTEGRATION, SINCE and FOR. The mute that fits the reason sits under the details. REASON sorts worst first. On a screen 640 pixels wide or less each problem is a block, the name and the reason first, so nothing is off the edge.
- **In the brief:** Now has DEVICE, REASON, DETAILS, SINCE and FOR, in the file and the email alike, with the reason coloured in the email. On a phone each problem is a block there too ([BRIEF-12](Rulebook__13_BRIEF_Daily_Brief.md#brief-12-one-page-sent-as-written)).
- **In Home Assistant's to-do list:** the item is the name and the reason, "Door 2nd Bedroom: Dead battery", and its description gives the details with when each problem began, since that card has no SINCE. Before 0.32.9 the item was the whole sentence. An outage's item keeps its words ([UP-11](Rulebook__07_UP_Upstream_Outages.md), [STACK-10](Rulebook__08_STACK_Stacks.md#stack-10-what-a-hubs-rows-and-pages-say)).
- **What to do about a battery:** "Replace or recharge 2× AAA.", with the type where it is known and "its battery" where it is not or the device is set to Rechargeable.
- **A phone alert keeps the brief's own sentence** ([NOTE-01](Rulebook__12_NOTE_Notifications.md#note-01-one-record-many-readers)), and adds the battery to check where the device went silent with a low one ([NOTE-10](Rulebook__12_NOTE_Notifications.md#note-10-the-same-words-everywhere)).

*Proof:* [`test_problem_words.py`](../tests/test_problem_words.py), [`test_todo.py`](../tests/test_todo.py), [`test_dashboard_problem_list.py`](../tests/test_dashboard_problem_list.py), [`test_dashboard_brief.py`](../tests/test_dashboard_brief.py), [`tools/panel_checks/check_problem_list.js`](../tools/panel_checks/check_problem_list.js).
