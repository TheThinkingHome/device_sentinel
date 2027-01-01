# Device Sentinel Rulebook: Storage (STOR)

*Version: rulebook, 1 January 2027, on Device Sentinel 0.33.15*

What Device Sentinel keeps on disk, how each file is written, checked, backed up and repaired, how long things are kept, what the diagnostics download carries, and what removing the integration deletes. The Storage Write Interval and How Much History to Keep are set on the Advanced screen (CFG); the Data Trim tool is [CFG-10](Rulebook__17_CFG_Settings.md#cfg-10-data-trim). The repair cards themselves are under [REP](Rulebook__16_REP_Repairs.md); the brief's sentences about storage are under [BRIEF](Rulebook__13_BRIEF_Daily_Brief.md).

### STOR-01 The Files

**Device Sentinel keeps four files in Home Assistant's `.storage` folder.** The main file never carries the clocks.
- **Main file (`device_sentinel.storage`):** the last 30 days of each daily history, the tables and the to-do list.
- **History file (`device_sentinel.history`):** each daily history older than its newest 30 entries, up to the retention, and the house's events and signal stress rows older than the line set at each fold.
- **Clocks file (`device_sentinel.clocks`):** the fast-changing activity clocks and the day's running figures.
- **Answers file (`device_sentinel.answers`):** what owners tell Device Sentinel: the pencil answers, the ticked rows and the battery replacement dates ([STOR-20](#stor-20-the-answers-file)).
- **Copies:** copies taken before a repair or a trim go to `config/device_sentinel/trim_backups`.

*Proof:* [`test_storage_split.py`](../tests/test_storage_split.py), [`test_clock_strip.py`](../tests/test_clock_strip.py), [`test_history_file.py`](../tests/test_history_file.py), [`test_answers_store.py`](../tests/test_answers_store.py).

### STOR-02 When the Files Are Written

**Routine activity is held in memory and written once per Storage Write Interval (1 to 60 minutes, default 15). Anything that carries a judgment is written at once, to both files.**
- **Routine writes:** the clocks file is written each time, and the main file only when a log row is waiting.
- **Judgments:** a freeze verdict, a battery change of state, a Problem List item that opens, closes or changes its problem, an acknowledgment, a settings change, midnight and a stop are written at once to both files, main file first.
- **Words alone (since 0.33.4):** an item whose problems and their start times are the same but whose words changed, such as a battery's level or when ZHA last heard the device, waits for the routine write and takes the main file with it. The words are worked out again within a minute of a restart, so nothing is lost. No item says an age that changes with the clock.
- **Order:** one scheduler writes both files, so the clocks file is always the newer of the pair. A clean stop always writes both itself, main file first.
- **History file:** it is not written through the day. It is written only when its part changes ([STOR-03](#stor-03-the-history-file)).

*Proof:* [`test_storage_timing.py`](../tests/test_storage_timing.py), [`test_problem_list_saves.py`](../tests/test_problem_list_saves.py), [`test_storage_split.py`](../tests/test_storage_split.py), [`test_shutdown_flush.py`](../tests/test_shutdown_flush.py), [`test_settings.py`](../tests/test_settings.py).

### STOR-03 The History File

**The history file is written only when its part of storage has changed.**
- **When it is written:** at each save, the part of storage older than each history's newest 30 entries (and the house's events and signal stress rows older than a line set at each fold) is compared with what was last written. The history file is written only if it differs: at the fold, and after a trim, an exclusion delete or a lowered retention.
- **The four steps:** the history file is kept as its last-good copy, the live file left in place ([STOR-04](#stor-04-last-good-copies)). The new one is written and read back. The main file is written, recording the history file's generation number. The new history file is copied over its last-good copy.
- **After a clean save:** the new main file is copied over its own last-good, so all four files hold one generation.
- **At each start:** the load joins the history copy whose generation matches the main file, and a good copy is written over the other where they differ.
- **A bad file:** a bad live file, or a pair whose generations do not match, restores the last-good set: the main file's last-good joined with the history copy of the same generation.
- **No matching copy:** Device Sentinel starts with the main file's 30 days, never doubling a day, and says so as [STOR-12](#stor-12-no-silent-repair) sets out.
- **A history a newer release added (since 0.29.3):** a device history this release does not know is left out of the join, not taken as damage, so a return from a newer release keeps every history this one knows. The battery day ranges ([BAT-06](Rulebook__09_BAT_Battery.md#bat-06-a-new-battery-is-detected)) sit under a key of their own in the history file for the same reason: 0.29.2 and earlier refuse a whole history file holding a device history they do not know. They read the file and skip the key, and their first write of the history file leaves it out, so a return to 0.29.2 loses the day ranges older than the newest 30.
- **Older releases:** there is no rollback below 0.26.2. An older release reads only the main file and runs on 30 days. Going back to a 0.27 release and forward again loses the short drop-out rows and Wi-Fi address rows older than 30 days, which 0.28 keeps in the history file and 0.27 does not know: a device's address comes back at its next sample, with a new "since".

*Proof:* [`test_history_file.py`](../tests/test_history_file.py), [`test_history_file_disk.py`](../tests/test_history_file_disk.py), [`test_history_file_campaign.py`](../tests/test_history_file_campaign.py), [`test_history_file_hostile.py`](../tests/test_history_file_hostile.py), [`test_battery_day_ranges.py`](../tests/test_battery_day_ranges.py).

### STOR-04 Last-Good Copies

**Last-good is always the latest main file that was clean when written.**
- **How it is made (since 0.28.11):** before each clean save of the main file, last-good is made to hold the live file as it is, by a hard link, or a copy where the file system refuses links, put in place under a temporary name; the live file never leaves its place. The new file is then put in place by Home Assistant's own write, a temporary file swapped in, which leaves the link holding the old contents. Before, the live file was renamed to last-good, and while Home Assistant is stopping its Store holds every save back until its final-write stage, so there was no main file from the stop to the final write; a process killed in that time, by Docker's 10 seconds or a stage that timed out, started next with none (a house on Docker, issue #33). The history file's and the answers file's last-good copies are kept the same way.
- **A file written in place:** a hard link shares its contents with the live file until Home Assistant's next write, so an editor that writes the live file in place changes last-good with it. Device Sentinel itself never writes a stored file in place: its restore copies to a temporary name and swaps it in, a copy goes into a new file only and keeps its source's times, and a keep of a file that is already last-good does nothing, so no temporary name is left behind to be written through.
- **A clean save:** one whose outgoing file holds no faults. A save that repaired anything, and the first save after a load that needed a restore or repair, leaves last-good alone. So last-good freezes at the latest clean file while the files are not clean.
- **Empty files:** an empty file is never a clean save over a last-good that holds devices.
- **The other files:** the clocks file has no last-good copy. The history file's is kept as [STOR-03](#stor-03-the-history-file) says, and the answers file's as [STOR-20](#stor-20-the-answers-file) says.

*Proof:* [`test_storage_never_missing.py`](../tests/test_storage_never_missing.py), [`test_backup_integrity.py`](../tests/test_backup_integrity.py), [`test_restore.py`](../tests/test_restore.py), [`test_history_file_disk.py`](../tests/test_history_file_disk.py), [`test_routine_save_checked.py`](../tests/test_routine_save_checked.py).

### STOR-05 The Shape Check at Load

**Each start checks the file in two steps.**
- **First step:** before any upgrade step reads the file, it checks the containers: that the devices are a table, each record is a record, the list fields and tables are lists, and the top-level values have their kinds.
- **Second step:** after the upgrade steps and the clocks merge, and before anything else reads the file, it checks each record field and each table row. A field is checked against each value Device Sentinel can write into it. A time that says when a row happened may not be empty.
- **Not damage:** an open silence episode, still waiting for its end, is not damage. An unknown field inside a row is passed over.
- **Top-level keys:** each has a shape. A key without one is a fault in the check, caught by a test.

*Proof:* [`test_storage_shape.py`](../tests/test_storage_shape.py), [`test_storage_tables.py`](../tests/test_storage_tables.py), [`test_verify_restore.py`](../tests/test_verify_restore.py).

### STOR-06 Checked as Written and at Save

**A table row is checked the moment it is written, and the whole main file again at each save.** No reader carries a guard of its own.
- **When written:** a row with the wrong shape is refused there, while the writer carries on.
- **At save:** each save of the main file checks the whole outgoing file. That catches a row changed in place after it was written; such a row is seen only at the next save.
- **What passes:** a value of the right shape that is possible ([STOR-07](#stor-07-values-held-to-what-is-possible)) but wrong for the house passes each check. That is left to the test campaigns.

*Proof:* [`test_storage_shape.py`](../tests/test_storage_shape.py), [`test_storage_tables.py`](../tests/test_storage_tables.py), [`test_routine_save_checked.py`](../tests/test_routine_save_checked.py).

### STOR-07 Values Held to What Is Possible

**Each stored value is held to what is possible, at load and at save.**
- **The limits:** a moment from 2020 to 2100, a span up to 360 days, a battery level 0 to 100, a signal reading -130 to 255, a spread of signal readings 0 to 400, a count from zero to a trillion, any other number within a trillion either way.
- **Impossible values:** an impossible value is repaired as a wrong kind is ([STOR-09](#stor-09-damage-is-repaired-where-it-is-found)).
- **Reports:** a report that fails is logged and skipped, and the rest of the brief goes on.
- **Three found by damage (since 0.31.5):** a signal percentile state is held to one the estimator could write, eleven numbers with its positions rising from 1 to its count and its heights in order, and one that is not is set aside at load; the estimator also starts over from one it could not have written. A history's skipped days that are not a list, and a Wi-Fi tracker's wired or wireless count that is not a number, are read as nothing. Before, the first two raised in the fold of a missed midnight and Device Sentinel did not start, and the third stopped the diagnostics download. Found by starting the reference house 600 times from files damaged at random.
- **The wired and wireless counts and the router integrations met (since 0.33.15):** three lists were kept as they were read. Of 15 kinds of damage, 11 stopped the download or the Integrations tab. A list of the wrong kind is now restored or emptied as any other, and a damaged row goes alone, so what the other trackers have shown over months stays.

*Proof:* [`test_storage_shape.py`](../tests/test_storage_shape.py), [`test_reports.py`](../tests/test_reports.py), [`test_damaged_values_at_start.py`](../tests/test_damaged_values_at_start.py).

### STOR-08 A Main File That Cannot Be Read

**A main file that is missing, or that Home Assistant could not parse and set aside as `.corrupt`, is replaced from last-good and the start goes on. Nobody is asked.**
- **Judged on what is found:** not on an error. An empty load with a last-good that holds devices is a lost file, never a first install, and the `.corrupt` file is copied into trim_backups as evidence.
- **A document that is not a storage document (since 0.28.11):** one that parses but is not a mapping, or is nested deeper than Python can walk, is answered as an unreadable file: the evidence copied, then the last-good copy, or a first install where the copy cannot be used.
- **What a missing file means now (since 0.28.11):** the save never moves the main file away ([STOR-04](#stor-04-last-good-copies)), so a missing main file beside a last-good means it was deleted or moved from outside, not that a save was stopped.
- **A document that is not a storage document (since 0.28.12):** a main, clocks or history file that parses but has no storage envelope, holding `null`, a list or the data part alone, or whose version asks for a migration Device Sentinel does not have, is answered as an unreadable file at every read, never a stop: Home Assistant's Store raises a different error for it than the test harness does.
- **The restored file is read from the disk (since 0.28.12):** never back through Home Assistant's Store. At start Home Assistant lists the files in `.storage` once, and a Store whose file was not on that list reads as missing until something saves through it, so a main file put back from last-good read as missing still, and the start went on empty: its saves wrote over last-good and removed the history files. The test harness never makes that list, so every test passed; a real Home Assistant showed it. The restart tests on the real disk now start storage as Home Assistant does. Every copy Device Sentinel reads itself is read as Home Assistant reads a storage file: only a regular file, never a pipe that would hold the start open, and with Home Assistant's own parser, so a number too big to write back, a NaN or a document nested past its limit is refused as the Store would refuse it.
- **An empty start never takes the place of what was kept (since 0.28.12):** a start that has to begin empty, beside a last-good copy holding devices or a history file it could not use, saves its own main file but never rotates over the copy, copies over it, or removes the history files in that session, and says so in the log. Nor does it write a history file of its own, however long it runs. They are copied into trim_backups first, so they are kept past that session: a later start reads the new main file as clean and may rotate over them. A last-good that cannot be read counts as kept; only one that reads whole and holds no devices does not.
- **A whole number too large to save (since 0.31.10):** Home Assistant's Store reads a whole number beyond 64 bits without complaint, then refuses to write it, so every later save of that file failed. Each file Device Sentinel reads through the Store (main, clocks, history, answers, stand-ins, kept settings) has such a number kept as a decimal of the same size as it is read, one too large even for that emptied, and a warning in the log says how many (James, 15 December 2026). Found in the 0.31.9 damaged-file starts: 7 of 210.
- **Bad copies:** a copy that does not parse, or holds no devices, is never written over the live file. One attempt, no retry.
- **No usable copy:** an empty load with no usable copy starts as a first install. A file that cannot be read at all, through a disk or permission fault, with no copy that helps, stops setup with a sentence naming the file, saying nothing was changed, and giving the two ways forward.
- **Repair card:** a restore raises the Restored Its Storage repair card, a warning, and clears Home Assistant's own issue about the unreadable file. A restore that fails leaves that issue standing.
- **Notice:** when the startup grace closes, a notice of the restore goes to the Daily Brief targets and the high-priority targets, at any hour, Quiet Hours or not.
- **Wording:** the restore is reported as "the last-good backup", with the time lost counted in local midnights crossed, never as a count of events or readings.

*Proof:* [`test_restore.py`](../tests/test_restore.py), [`test_storage_failures.py`](../tests/test_storage_failures.py), [`test_verify_restore.py`](../tests/test_verify_restore.py), [`test_storage_restore_real_start.py`](../tests/test_storage_restore_real_start.py), [`test_restore_hostile_layout.py`](../tests/test_restore_hostile_layout.py), [`test_storage_big_numbers.py`](../tests/test_storage_big_numbers.py); `device_sentinel_testdata/real_ha/real_ha_check.sh` on a real Home Assistant.

### STOR-09 Damage Is Repaired Where It Is Found

**Damage is repaired at the moment it is found, with no decision asked of anyone.** Nothing is rebuilt field by field from the backup.
- **At load, with a usable last-good:** the whole file is restored from it. The first step of [STOR-05](#stor-05-the-shape-check-at-load) checks the copy with its own check before trusting it, and one boot restores at most once.
- **At load with no usable copy, or at save:** the damage is repaired in place. A damaged row or record is dropped, and a damaged field is reset to its default with the rest of the record kept. A damaged activity clock restarts at the moment of repair.
- **The card:** each repair raises one card naming what was repaired and where the originals are. It asks no decision. Its Submit button is the person's way to put it down, and a card the person submitted stays gone until a new repair.

*Proof:* [`test_verify_restore.py`](../tests/test_verify_restore.py), [`test_storage_shape.py`](../tests/test_storage_shape.py), [`test_backup_integrity.py`](../tests/test_backup_integrity.py), [`test_storage_failures.py`](../tests/test_storage_failures.py).

### STOR-10 A Damaged or Missing Clocks File

**A clocks file that cannot be read, or holds a damaged value or a record that is not a record, is set aside whole before the merge, as if it were missing.** It rebuilds within a day.
- **Two cases keep the file:** a damaged saved outage start is cleared on its own, and that device's next outage starts afresh. And a clocks file only missing a field still merges, since that is how an upgrade adding a clock looks on its first start.
- **When the clocks are lost:** each device with learned history, or first seen more than 48 hours ago and not stored as never reported, restarts its clock, and the time before counts as unwatched (LIST has what follows). A system event and a Daily Brief sentence say so.
- **A file Home Assistant set aside (since 0.28.12):** a clocks file that will not parse, or parses but is not a clocks document, is read as missing, and Home Assistant's own card telling a person to restore the whole system is removed, since the clocks rebuild within a day.

*Proof:* [`test_clock_loss.py`](../tests/test_clock_loss.py), [`test_clock_strip.py`](../tests/test_clock_strip.py), [`test_storage_failures.py`](../tests/test_storage_failures.py), [`test_saved_outage_start.py`](../tests/test_saved_outage_start.py), [`test_corruption_cards_other_files.py`](../tests/test_corruption_cards_other_files.py), [`test_storage_envelopes.py`](../tests/test_storage_envelopes.py).

### STOR-11 Evidence Copies

**Before any repair or restore writes, the main file, the clocks file, the history file and their last-good copies are copied byte for byte into trim_backups, under one stamp.**
- **Never read back:** nothing ever reads these copies back. They are the person's way back.
- **Failures:** a copy that cannot be taken is a log line, never a stop.
- **The notice:** it names the files that were copied, not the files that were expected.

*Proof:* [`test_backup_integrity.py`](../tests/test_backup_integrity.py), [`test_restore.py`](../tests/test_restore.py), [`test_history_file_disk.py`](../tests/test_history_file_disk.py).

### STOR-12 No Silent Repair

**Whatever Device Sentinel does to its own storage writes a system event naming what was done and what it was done from, and the Daily Brief gives it a sentence.**
- **The one exception:** the container repair of [STOR-05](#stor-05-the-shape-check-at-load)'s first step raises its own notice card and writes no event, since the event table may be what it is emptying. The log carries the detail.
- **Status:** a start that restored or repaired anything sets Status to Problem for the whole session. No repair, later check or button clears it, only a restart that loads clean. Status carries when last-good was taken, how old it is, and how many repairs the load made.

*Proof:* [`test_restore.py`](../tests/test_restore.py), [`test_verify_restore.py`](../tests/test_verify_restore.py), [`test_storage_shape.py`](../tests/test_storage_shape.py), [`test_backup_integrity.py`](../tests/test_backup_integrity.py), [`test_load_repairs_counted.py`](../tests/test_load_repairs_counted.py).

### STOR-13 How Long the Trim Backups Are Kept

**At each fold, each copy in trim_backups is deleted 30 days after it was taken, except the newest copy, which is kept for the full History retention.**
- **What goes:** all of a copy's files alike, the copy of a corrupt file saved under the same stamp included.
- **What stays:** any other file in the folder that Device Sentinel did not name is never touched. The last-good copies live in `.storage` and are never pruned by this.

*Proof:* [`test_backup_integrity.py`](../tests/test_backup_integrity.py), [`test_history_file_disk.py`](../tests/test_history_file_disk.py), [`test_corrupt_copy_pruned.py`](../tests/test_corrupt_copy_pruned.py).

### STOR-14 How Much History Is Kept

**How Much History to Keep sets how many days of battery, signal and gap history are kept, from 30 to 360 days in steps of 30, default 180 since 0.30.0.**
- **The upgrade to 0.30.0:** a house that kept less than 180 days is raised to 180, and one that kept more keeps its own, so every house has room for a battery's daily curve.
- **What it judges:** one thing only. A device's longest silence is learned at most as long as the retention (FRZ). Each other verdict reads its own fixed window, so on everything else two houses with different settings detect alike.
- **Lowering it:** a lower setting trims at the next midnight rather than on save, so a mistake can be undone.
- **House events and signal stress rows:** kept for the same retention.
- **Drops and address changes:** each drop is kept 7 days, then folded into one row per device per day held to the same retention ([SIG-16](Rulebook__10_SIG_Signal.md), since 0.28.1). Each change of a Wi-Fi device's address or access point ([UP-19](Rulebook__07_UP_Upstream_Outages.md)) is a row in a table of its own, kept for the same retention and moved to the history file after 30 days, as signal stress rows are. Each device keeps its latest address row however old, so its page still shows the address it has now.
- **Incidents and silence episodes:** kept for 14 days, except that an opening is kept while its problem stands on the Problem List, and an acknowledgment does not release it (LIST). A silence episode is kept past 14 days while it has no ending, or while it ended other than by the device resuming and is still waiting for its lag.

*Proof:* [`test_retention.py`](../tests/test_retention.py), [`test_history_file_campaign.py`](../tests/test_history_file_campaign.py), [`test_house_tables_trim.py`](../tests/test_house_tables_trim.py), [`test_short_drops.py`](../tests/test_short_drops.py), [`test_wifi_addresses.py`](../tests/test_wifi_addresses.py).

### STOR-15 What Is Recorded

**A reading is recorded as it was reported and judged when it is read, within [STOR-07](#stor-07-values-held-to-what-is-possible)'s bounds and the reading rules of BAT and SIG.**
- **House events:** a thing that happened to the house, such as a restart, an outage or a settings change, is its own row in the house's events, stamped when it happened and never on a device. It explains the device rows beneath it and never replaces them.
- **Running figures:** the day's running figures, its reading count among them, live with the clocks and are folded into the daily histories at midnight. Since 0.29.3 the battery levels heard today with their counts, and the day's lowest and highest battery voltage, are among them ([BAT-06](Rulebook__09_BAT_Battery.md#bat-06-a-new-battery-is-detected)); since 0.32.4 so are the lowest level heard since the day's high and whether the device has just come back from an outage. A clocks file from an older release, without them, merges, and the main file's are kept.
- **Second signal scale:** a device's second signal scale is one nested key on its record.
- **The internet (since 0.33.1):** one record in the main file: each source's changes, 30 days and 400 at most, and the last 20 outages with the integrations that went during each ([UP-22](Rulebook__07_UP_Upstream_Outages.md#up-22-whether-the-internet-is-up)). A release before 0.33.1 never reads it and leaves it as it is.
- **Network health (since 0.33.2):** one record in the main file while Network Health is on: 14 days of counts for each Zigbee and Z-Wave network, held under numbers instead of names to keep it small, and saved at most once an hour and at each stop ([STACK-26](Rulebook__08_STACK_Stacks.md#stack-26-the-network-health-study)). Since 0.33.3 a second record holds each device's route and its router's last 20 changes ([STACK-27](Rulebook__08_STACK_Stacks.md#stack-27-each-devices-route)); a release before it leaves the record as it is. Since 0.33.7 a third holds each network's counts by the day, for the same retention as the history ([STACK-28](Rulebook__08_STACK_Stacks.md#stack-28-network-health-on-the-page)). Since 0.33.8 a fourth holds a few of them by the hour, with the devices that rejoined and the routers that went offline, for the same retention ([STACK-29](Rulebook__08_STACK_Stacks.md#stack-29-a-networks-hours-kept)).

*Proof:* [`test_storage_split.py`](../tests/test_storage_split.py), [`test_signal_stats.py`](../tests/test_signal_stats.py), [`test_clock_strip.py`](../tests/test_clock_strip.py), [`test_storage_shape.py`](../tests/test_storage_shape.py), [`test_battery_day_ranges.py`](../tests/test_battery_day_ranges.py).

### STOR-16 Each History Carries Its Dates

**Each daily history records the date of its newest entry, how many entries the dates cover, and the days skipped, as ranges.** A day the device was not heard writes nothing to its battery history.
- **Older histories:** histories saved before 0.24.4 read as consecutive days ending at their last fold, and dates already saved wrong are left as they are.
- **Silent since before dates were kept (since 0.33.2):** nothing was ever added to such a device's histories, so nothing dated them, and they read as ending yesterday: a device that died in September drew September's readings as December's. At a start, a history with no dates whose device was last heard before yesterday is dated once, ending on the day it was last heard. Its battery level, which a release of that time wrote again for some days after, is dated from the day its gaps begin.
- **Never later than dates began (since 0.33.3):** a device muted for everything, or set aside, can be heard long after its histories stopped, and 0.33.2 dated those by when it was last heard. Such a history ends no later than 4 October 2026, when dates began, and no later than the day the device was set aside. An update from 0.33.2 dates again, once, what 0.33.2 dated wrong.
- **Rollback:** a rollback to 0.23.20 with a full history, followed by a return, misdates a history by the nights spent on the older release.

*Proof:* [`test_dated_histories.py`](../tests/test_dated_histories.py), [`test_daily_dates.py`](../tests/test_daily_dates.py).

### STOR-17 A Midnight Missed While Down

**A midnight that passed while Device Sentinel was not running is folded once at the next start, whether one midnight was missed or several. It is judged on the date the file carried when it was loaded. It is not folded when the statistics epoch wiped at that same start ([STOR-19](#stor-19-upgrades-and-older-releases)).**

*Proof:* [`test_missed_fold.py`](../tests/test_missed_fold.py).

### STOR-18 Starts and Stops

**A stop Device Sentinel was not told about is recorded as an unclean shutdown, and the restart after it as an unclean restart.**
- **Naming:** the shutdown is named for the stop, rather than any guess at its cause.
- **Open silence episodes:** at each start, the silence episodes with no ending are counted and reported in the log and the diagnostics. None is closed.
- **Unclosed house events:** a house event whose closing was never recorded ends at the first restart after it opened, or at the next opening of the same kind and scope, whichever comes first. The brief then says only that it went down, not that it came back.
- **After a reload (since 0.28.12):** a reload leaves each silence open, because the silence goes on, so episodes still open beside a clean stop are a reload's and are neither warned about nor counted.

*Proof:* [`test_unclean_restart.py`](../tests/test_unclean_restart.py), [`test_journal.py`](../tests/test_journal.py), [`test_attribution.py`](../tests/test_attribution.py), [`test_orphan_episodes_reload.py`](../tests/test_orphan_episodes_reload.py).

### STOR-19 Upgrades and Older Releases

**At each load the stored records are matched to the current record.**
- **Fields:** a field missing is filled with its default, a field this code retired is removed, and any other unknown field is kept untouched, since it belongs to a newer release.
- **Unused settings:** a setting no code reads is cleared at setup with a log line naming it.
- **One-time conversions:** a conversion runs at load before the matching, marked with the release that ran it, so it runs once. A conversion that removes the field it reads needs no mark: the three-day battery lows and highs become dated day ranges and are removed (since 0.29.3).
- **Statistics epoch:** a change to it wipes only the learned rhythm and the verdict drawn from it. It takes a copy of the files first, and does not run if the copy fails.
- **Clean-up:** a clean-up mechanism stays. A named entry it carries for one old fault is removed once a fresh download shows the fault gone.

*Proof:* [`test_hardening.py`](../tests/test_hardening.py), [`test_round_trip.py`](../tests/test_round_trip.py), [`test_storage_split.py`](../tests/test_storage_split.py), [`test_backup.py`](../tests/test_backup.py), [`test_options_migration.py`](../tests/test_options_migration.py).

### STOR-20 The Answers File

**The answers file holds what the owner has told Device Sentinel: the power and type answers, by model and for devices with no maker or model, the ticked rows and recommendations, the confirmed or entered battery replacement dates, and each device's note.**
- **When it is written:** when one of these is given or changed, besides the repair and the move below.
- **Last-good:** the previous file is kept as its last-good copy before each write, except after a start that restored it, repaired it or read it damaged, so last-good stays the latest clean file. It is restored from at start when the file cannot be read.
- **Repairs:** before any repair of it, a copy goes to trim_backups dated the day it is made. An answer left out, a table that cannot be read, a restore and an empty start each record a storage event the brief shows, and the repair is written back once.
- **After a restart (since 0.29.1):** the models a person set to report live or to report cached values after a restart ([WATCH-12](Rulebook__02_WATCH_What_Is_Watched.md#watch-12-a-value-handed-back-at-a-start)) are kept here, by model, written only once one is set. A release before 0.29.1 that saves the file leaves them out. The cases counted for those settings (still listed with values back, back then frozen unchanged, each It's Back) are kept in the main file under their own key, trimmed by How Much History to Keep, and ignored by an earlier release.
- **Notes (since 0.29.5):** each device's note ([DEV-19](Rulebook__04_DEV_Device_Identity.md#dev-19-notes)) is kept here, written when it is saved or cleared. Excluding the device keeps it; it goes once the device has left Home Assistant and its held record is gone. A release before 0.29.5 that saves the file leaves the notes out.
- **A device's own low battery line (since 0.31.3):** set on its page's Low at row ([BAT-03](Rulebook__09_BAT_Battery.md#bat-03-low-battery)), kept here as a whole percentage from 1 to 99 with the time it was set, and written only once a house has one. One outside that range, or not whole, is left out and counted. It goes once the device has left Home Assistant and its held record is gone. A release before 0.31.3 that saves the file leaves the lines out.
- **Excluded or set aside:** excluding or setting a device aside keeps its power and type answers.
- **Removed from Home Assistant:** the device keeps its power and type answers with its held record for 30 days, and they return if the device does. The fold after 30 days deletes them (see [WATCH](Rulebook__02_WATCH_What_Is_Watched.md)). An excluded device removed from Home Assistant loses them at once.
- **Ticks:** a tick is forgotten at the first midnight after its device leaves its card or its line is gone, so excluding, setting aside or removing a device drops its ticks.
- **Battery replacement dates:** a date goes with the device's record. It stays while the record is kept and goes when the record does.
- **The old power file:** it is moved in and deleted at the first start of 0.25.1, and the move is removed at 1.0.0.

*Proof:* [`test_answers_store.py`](../tests/test_answers_store.py), [`test_device_notes.py`](../tests/test_device_notes.py), [`test_removed_hold.py`](../tests/test_removed_hold.py), [`test_recommendation_acknowledgement.py`](../tests/test_recommendation_acknowledgement.py), [`test_battery_last_replaced.py`](../tests/test_battery_last_replaced.py).

### STOR-21 The Diagnostics Download

**The diagnostics download carries each device's stored record and the tables. It carries no address, no Wi-Fi network name and no router tracker, and, with Share Names in Diagnostics off, no device, area, label or entity name.** A download is often attached to a public issue, and the person who made it can still read it.
- **The tables:** the to-do list and its additions journal, the house's events, silence episodes, incidents and signal stress rows, the drops and address changes and any address two devices share (since 0.28.0), each integration's daily storm summary and how each router-tracked device was classed wired or wireless (since 0.29.5), the history file's state, the answers (the recommendation ticks and the battery replacement dates included), and the count of open episodes.
- **The internet (since 0.33.1):** each source and its changes, each outage kept, the integrations that went during it, with how each is reached (its iot_class), and the watched devices that dropped out or were listed from 15 minutes before it to its end, 200 at most.
- **Off Home Assistant's event loop (since 0.30.20; James, 4 December 2026, from Latency Sentinel's timing of a 0.72 s stall on the reference house):** the download is gathered on the loop and copied whole; the addresses and names are taken out of that copy in a worker thread, reading the registries through a copy taken on the loop. A name of any length is hidden.
- **Share Names in Diagnostics (since 0.29.8; James, 19 November 2026):** the first switch on the Extended Diagnostics page, on by default. On, the download names each device, entity, area and label as Home Assistant names them, as it did before 0.29.5, since a report without them is hard to follow. Off, they are stand-ins, as below. Wi-Fi networks and router trackers are stand-ins either way. The download carries no key in either case.
- **Names, with sharing off (since 0.29.5):** each device is `Device 37`, each area `Area 3`, each label `Label 2`, wherever the name stands: a field, a row that recorded an older name, a Problem List sentence, a house event that says a device was renamed, moved or labelled, even to an area or label since deleted. An entity id keeps what it reads and loses whose it is: `binary_sensor.terrace_door_contact` reads `binary_sensor.device_37_contact`, and one whose id holds another name is `sensor.entity_12`. A name shorter than three characters, or with no letter, is hidden where it stands alone, never looked for inside a sentence, so a device named "100" leaves "battery 100%" as it is.
- **Kept on purpose:** what a device is, its maker, model, model id, hardware and firmware versions, its integration, its type and power answers, and every number and date. A device named after its model still shows the model. Each device row carries its area as a stand-in, so devices sharing an area show it, and the devices whose name it shares (`shares_name_with`).
- **The numbers stay:** each device, area, label, Wi-Fi network and router tracker is given its number the first time a download needs one and keeps it in every later download, so two downloads can be compared. A new one takes the next number; a removed one's number is never given again. They are kept in their own file, `device_sentinel.stand_ins`, a table that only grows, which a release before 0.29.5 never reads. An entity id is worked out from its device's number at each download.
- **The key:** each download writes `diagnostics_key.md` to Device Sentinel's folder in `config`, owner only, with every number and the name it stands for now, whatever the setting, so a person can look up "your Device 57" or "SSID-01". The names are worked out at every download, so a number never changes when the setting does. The key is never in the download. People who work with James by email send that folder privately, which lets him read the names.
- **Notes:** a device's note is never in the download; it says only that one exists ([DEV-19](Rulebook__04_DEV_Device_Identity.md#dev-19-notes)).
- **Addresses:** each MAC address keeps its maker's half, and each home-network address becomes a stand-in, the same throughout the file, a Wi-Fi device's address and access point included, and made fresh at each download. Since 0.28.11 an IPv6 address, which carries the house's own prefix, with any IPv4 tail it carries, and an address in 100.64.0.0/10, as a mesh VPN hands out, are hidden too. A version number that falls in that range reads as an address, as one in 10.x already did. Also since 0.28.11: the user and password in a web address (`http://user:pass@host`) and every email address are replaced. Since 0.29.8 a MAC address is hidden whatever text touches it: Home Assistant's `mac:` and `bluetooth:` connections, as Extended Diagnostics lists them for each watched device, and ids such as `AA:BB:CC:DD:EE:FF_rssi`. Before, the "ac" of "mac" read as a seventh pair, so the address was kept whole as a Zigbee address is (James, 19 November 2026).
- **Wi-Fi networks and trackers:** the networks a house watches and every network its host hears are named by stand-ins, `SSID-01` and on, since public maps of networks can place a house by them: wherever a network's name is a whole value, a router's `essid` or `ssid` in Extended Diagnostics, or quoted in a sentence, as the Problem List words a Wi-Fi outage (since 0.28.12). UniFi's Wi-Fi network devices, named after their networks, and a network named only in an old sentence are hidden too; a network name holding an apostrophe is hidden whole. A router's client devices, named by their hostnames, often a person's, go out by their router and a number, and every tracker's entity id, built from the same hostname, by a stand-in, `device_tracker.tracker_01` and on. Since 0.29.5 a network and a tracker keep their numbers from one download to the next.
- **Entries:** each integration entry Device Sentinel lists is named by its domain and a number, not its title, which is often its host: a broker's or a router's, sometimes a public name. Tado's entry goes by its id, since Tado names it after the home.
- **Not hidden:** version-like numbers and Zigbee IEEE addresses stay. The reports and the brief in Device Sentinel's folder keep the real names: that folder stays on the person's system and is sent only by private email.
- **Reading it:** a download is read beside the live entities, whose version says which build is running.

*Proof:* [`test_diagnostics_event_loop.py`](../tests/test_diagnostics_event_loop.py), [`test_diagnostics_share_names.py`](../tests/test_diagnostics_share_names.py), [`test_diagnostics_names.py`](../tests/test_diagnostics_names.py) (each test house, its every name planted, and pointed at the private archive, the real houses), [`test_diagnostics_privacy.py`](../tests/test_diagnostics_privacy.py), [`test_diagnostics_mac_addresses.py`](../tests/test_diagnostics_mac_addresses.py) (each Hardware to Study choice on), [`test_diagnostics_tables.py`](../tests/test_diagnostics_tables.py), [`test_storage_tables.py`](../tests/test_storage_tables.py), [`test_device_page.py`](../tests/test_device_page.py), [`test_diagnostics_answers.py`](../tests/test_diagnostics_answers.py).

### STOR-22 The Log

**Retired.** What Device Sentinel writes to the log is set by [GEN-10](Rulebook__01_GEN_General.md#gen-10-the-log), which logs only an error or something that cannot be seen elsewhere.

### STOR-23 The Trim and the History File

**A trim from Settings, Advanced erases the device's older history as well as its 30 days, and writes the history file at once. Its copy in trim_backups holds the whole record, older history included, so putting that one copy back restores everything. A device trimmed and found again starts from nothing. No restart brings its old history back.**
- **A whole storage document (since 0.28.12):** each copy is written as Home Assistant writes a storage file, so put back over the live file as it is, it loads. Before, it held only the data part and was read as damaged.

*Proof:* [`test_trim.py`](../tests/test_trim.py), [`test_history_file.py`](../tests/test_history_file.py).

### STOR-24 Removing the Integration

**Deleting Device Sentinel from Home Assistant deletes only what it wrote.** A restart or a reload deletes nothing.
- **Keep Settings After Removal (opt-in, since 0.30.12; contributed by Reifircax):** a switch at the end of the Advanced screen keeps the config entry's options, the answers file ([STOR-20](#stor-20-the-answers-file)), and its last-good copy on removal. Re-adding the integration on the same Home Assistant installation loads them normally, applying the options migrations. One-off data trim selections are never kept. Learned data, history and reports are deleted. Home Assistant owns the areas, names and labels of the watched devices; the keep option does not copy or overwrite them. Removing with the option off deletes both the saved options and the answers file and its copies.
- **What goes:** its four storage files with each copy beside them, the stand-ins file for the diagnostics download ([STOR-21](#stor-21-the-diagnostics-download)), the old power file if one is left, its own reports and the diagnostics key, the stack probe file and its numbered copies, the diagnostic folder, trim_backups and the www folder.
- **Its folder in `config`:** it goes only if it is then empty, and the log says what was left.
- **Failures:** each target is removed on its own, and a failure is logged, never raised.

*Proof:* [`test_entity_defaults.py`](../tests/test_entity_defaults.py), [`test_history_file_disk.py`](../tests/test_history_file_disk.py), [`test_kept_config.py`](../tests/test_kept_config.py).

### STOR-25 Settings Put Right at Each Start

**Since 0.30.15, every setting is checked at each start against the form Device Sentinel writes it in, and one saved in a form it never writes is put right (James, 30 November 2026).** The settings live in Home Assistant's own file of integrations, which a person can edit by hand. Before, each reader guessed at a list saved as text: push targets were read one letter at a time, excluded devices and integrations and the label mutes as nothing, the global mutes as a mute the dashboard did not show, and Wi-Fi networks letter by letter.
- **Put right:** a list saved as text becomes a list of that one entry, and entries in a list that are not names, or are empty, are dropped. A number or a switch saved as text is read as one where it can be ("30", "true", "off"), and otherwise removed so its default applies. Text saved as anything else is removed so its default applies.
- **A number out of range (since 0.31.10):** a number outside the range its settings screen allows is brought to the nearest end of that range, and told like any other change ("history_days was outside 30 to 360 and is now 360"). No reader checks the range: How Much History to Keep typed by hand as 1e308 stopped the start (James, 15 December 2026). A test holds each range to its screen's own limits.
- **Left as it is:** a value in the right form and within range; and a setting this release does not know.
- **A copy first:** the settings as found are written to trim_backups as `device_sentinel_<date>_<time>.settings.json` before anything changes. If the copy cannot be written, nothing is changed and the start goes on.
- **Told:** one warning in Home Assistant's log naming each setting, and one line in the events log, "Storage repaired itself at …: 1 setting saved in a form Device Sentinel never writes was put right (high_priority_targets was saved as text and is now a list); a copy of the settings as found was kept in trim_backups." Status is not changed, since the form was not Device Sentinel's own.
- **Once:** nothing is written when nothing is wrong, so a second start writes nothing.
- **Every setting:** a test holds the list of settings and their forms to every setting this release has.

*Proof:* [`test_settings_heal.py`](../tests/test_settings_heal.py), [`test_priority_targets.py`](../tests/test_priority_targets.py).

### STOR-26 The What's New Record

**Since 0.30.19, storage keeps, per house, the version the What's New page shows from, the last version whose page was opened, the hide tick and whether this is a new install. At each start on a new version the page opens again from the last version opened, the tick is cleared, and a house with no earlier version and no devices is a new install. A restart on the same version keeps the record.**

*Proof:* [`test_whats_new.py`](../tests/test_whats_new.py).
