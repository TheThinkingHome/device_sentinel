# Device Sentinel Rulebook: Daily Brief (BRIEF)

*Version: rulebook, 1 January 2027, on Device Sentinel 0.33.15. Index and how the IDs work: [Main__Rulebook.md](Main__Rulebook.md).*

The Daily Brief: what it says and in what order, how In Short tells a day, the tables, how causes are named, when and where it is sent, the links in it, and the maintainer files written beside it in `/config/device_sentinel/`. The brief's battery lines (Batteries falling faster each week, Batteries to Watch) are under [BAT](Rulebook__09_BAT_Battery.md), and its Recommendations section is under [REC](Rulebook__15_REC_Recommendations.md). Phone pushes and the Problem List are under [NOTE](Rulebook__12_NOTE_Notifications.md) and LIST. What a mute covers is under [MUTE](Rulebook__03_MUTE_Muting_and_Exclusion.md).

### BRIEF-01 What the Brief Is

**The Daily Brief is a report for a person, not a diagnostic dump: plain language, human units, and none of the machinery (basis, window, lag, learning).**
- **Order:** a line saying the hours it covers, In Short, Now (a table of what needs attention, with DEVICE, REASON, DETAILS, SINCE and FOR, [LIST-15](Rulebook__11_LIST_Problem_List.md#list-15-the-reason-comes-first)), Short Drop-Outs ([BRIEF-19](#brief-19-short-drop-outs)), Devices That Keep Rejoining ([BRIEF-20](#brief-20-devices-that-keep-rejoining)), Repeat Offenders, the battery lines (BAT), Recommendations (REC) and Last 24 Hours.
- **Acknowledged problems:** an acknowledged problem is absent from Now, In Short and Last 24 Hours (see [NOTE](Rulebook__12_NOTE_Notifications.md)). Repeat Offenders keeps the device, since it shows a seven-day pattern.
- **Mutes:** the rows a device's mutes cover are absent too ([BRIEF-08](#brief-08-what-a-mute-leaves-out)).

*Proof:* [`test_brief_wording.py`](../tests/test_brief_wording.py), [`test_brief_window.py`](../tests/test_brief_window.py).

### BRIEF-02 In Short

**In Short is written to be read, not scanned.**
- **Set aside (since 0.30.14; James, 29 November 2026):** the brief, emailed and saved, does not carry In Short until it reads well in an email; two testers called it a wall of text. The brief goes from its scope line to Now. The restore sentence it opened with still leads the brief, above Now. Its composer and the rules below are kept for its return.
- **Order:** it opens with the storage restore sentence in the one brief whose window holds the restore (see [STOR](Rulebook__18_STOR_Storage.md)). Then it tells the house's events. Then it tells the window's history as episodes in the order each began ("Since …"), with the sentences for a device dropping out and for a stitched silence ([BRIEF-06](#brief-06-a-device-that-goes-and-returns)) last. Then it tells what stands ("Right now: …"): devices oldest problem first, and each device's problems worst first inside its line.
- **Stop and recovery:** a stop and its recovery are one sentence, with the recovery's clock time left to the table. A device that has never reported does not pair.
- **Across midnight:** when a stop and its recovery fall on different days, both times carry their date: "stopped reporting at Oct 29, 1:04 AM and recovered at Oct 30, 1:48 AM".
- **Quiet windows:** with no device incidents in the window it says "No device problems started or ended in this window." With nothing standing, it says "Nothing needs attention right now."
- **Never capped:** In Short names each device, where a push names three and counts the rest (see [NOTE](Rulebook__12_NOTE_Notifications.md)).
- **Rewording:** a sentence in it that reads badly is fixed when it is seen. In Short is not searched for rewording.

*Proof:* [`test_brief_in_short.py`](../tests/test_brief_in_short.py), [`test_brief_wording.py`](../tests/test_brief_wording.py), [`test_restore_sentence_window.py`](../tests/test_restore_sentence_window.py).

### BRIEF-03 House Events in In Short

**In Short tells what is abnormal, and the tables tell everything.**
- **Restarts and outages:** a restart, a bridge outage, a broker outage or, since 0.33.1, an internet outage earns a sentence only by lasting five minutes or more. Then only the longest of each is told, with its length and its time.
- **Clean stop:** it reads "The system was shut down cleanly and was unwatched for …, ending …".
- **Unclean stop:** this is abnormal in itself, so each one is told whatever its length, outside the choice of the longest restart. It says what it cost and stops: "Home Assistant did not shut down cleanly at …: 2m went unwatched and 96 devices had their silence timers restarted."
- **Never left out:** two things, no matter how often they happen: a settings change, and a storm. A storm is grouped per integration and named as Home Assistant shows it ("The TP-Link Router integration reloaded 20 times between 12:50 PM and 1:56 PM, the largest affecting 5 devices."). A storm run inside one minute reads "The ZHA integration reloaded 3 times at 5:11 PM, the largest affecting 41 devices."
- **Synchronized pollers:** an integration recognised as a synchronized poller writes no storm event, so its storms are not told at all (see [UP](Rulebook__07_UP_Upstream_Outages.md)).

*Proof:* [`test_brief_wording.py`](../tests/test_brief_wording.py), [`test_attribution.py`](../tests/test_attribution.py).

### BRIEF-04 Paired Events and Storms Inside a Restart

**An event recorded in two halves is told in both or neither.**
- **Startup grace:** a storm whose opening fell inside the startup grace loses its closing too.
- **Before the window:** an ending whose beginning fell before the window is not told in In Short. Last 24 Hours, being the log, lists it.
- **Storm inside a restart:** it is the restart, and is left out of In Short and Last 24 Hours alike. This is decided by the same matching the incidents use, not by a threshold of its own.

*Proof:* [`test_brief_wording.py`](../tests/test_brief_wording.py), [`test_attribution.py`](../tests/test_attribution.py).

### BRIEF-05 What Explains an Incident

**An incident is matched to a recorded event whose window overlapped it and whose scope covers the device.**
- **Scope:** a restart covers each device, a broker the MQTT devices, a bridge or a pairing window its own stack's devices, an integration outage or a storm its own integration's devices, a Wi-Fi outage each device, and a person handling a ZHA device that device alone.
- **Several matches:** the one already in effect when the device went quiet wins, and the earliest of those. When it went is the moment the row keeps, not when it was listed, which for an unavailable device can be up to three minutes later. A frozen device went quiet at its last report (since 0.31.3; James, 10 December 2026): its opening row keeps that report's time, since it is listed only once its freeze window has passed, often hours later. Door Entryway went quiet at 08:14, was listed frozen at 10:17, 48 seconds before a restart, and came back inside a pairing window the next morning; matched from its listing, the restart won and the pairing was never credited. A row from before 0.31.3, with no last report kept, is matched from its listing as before. A frozen device is grouped with others by the same moment. The repeat offenders table still dates a frozen row, and times its length, from its listing. The cause saved with the recovery, which the automation event carries, and the repeat offenders table (its days and typical length) use the same moment. Its WITH column still matches devices listed in the same second, since devices one cause takes down go seconds apart and are listed on the same check. Where none was in effect, one covering the recovery is used.
- **Announced outages:** each outage kind the brief announces takes part in this matching, so its devices are never counted as mysteries.
- **One sentence per event:** devices one event took down are told as one sentence ("2 devices became unavailable at 3:35 PM, with a restart.") while the table still lists each. Only an event already under way when each device went groups them. Devices that only came back during the same event, a pairing window say, failed on their own, so each keeps its own sentence and times.
- **Recoveries:** a restart or an outage is never credited with a recovery.

*Proof:* [`test_attribution.py`](../tests/test_attribution.py), [`test_forward_outage_shape.py`](../tests/test_forward_outage_shape.py).

### BRIEF-06 A Device That Goes and Returns

**A device interrupted twice or more in the window is told in one sentence, with the count and the total.**
- **Wording:** "went silent twice and recovered each time, silent for 3h in total", or still down where the last has not returned. One sentence per kind. A rail reads "signal railed" or "railed", never silent.
- **Dropping sentences:** a sentence is dropped for this only when each device it names is already told this way.
- **A person's acts:** a row recording a person's act (an acknowledgment, a deletion, a re-addition) is never counted as a device failing and never joins a group.
- **Stitched silences:** a silence the restarts only segmented is told as one silence, with its true start and span. A device is stitched when something in the window claimed a recovery and the device still holds a standing verdict that began before the window's earliest interruption, frozen, unavailable and unknown judged together as one pile. The rows behind the stitched silence leave Last 24 Hours.
- **Never reported:** a device that has never reported keeps its own sentence.

*Proof:* [`test_brief_wording.py`](../tests/test_brief_wording.py), [`test_brief_stitching.py`](../tests/test_brief_stitching.py), [`test_short_drop_outs.py`](../tests/test_short_drop_outs.py).

### BRIEF-07 Last 24 Hours

**Last 24 Hours is the tester's log: each device incident and house event in the window, newest first, with its time to the second.** The summary above keeps minutes.
- **Going unavailable:** a device that became unavailable or unknown is timed from when it went, if that was within 15 minutes of its listing. In Short and the dashboard date it the same way.
- **Wi-Fi outages:** a recovery beginning and stalling each get a row, and the row that closes the outage says it ended.
- **A restart:** it is a row on the system's line, "The system", reading "restarted, 76s unwatched", so the word "system" is not said twice.
- **A person's acts on a device:** each act (a mute, an exclusion, a sensor turned on, a power source, a type, an area or a name set) is one row on the device's own line, saying where it was done: "from its device page", "from the Recommendations tab", "from the Problem List", "from the Devices tab", "from the Battery Trends tab", or, for an act made before 0.28.8, "from the Classification tab".
- **Acts on an integration:** an act on a whole integration says "from its integration page", "from the Integrations tab" or, for Exclude on its card, "from the Recommendations tab". A page mute's options stay out of the Settings changed row.
- **Batteries and handling:** a battery change and a device handled by hand go on the device's own line here and on the Daily Brief tab.
- **Settings:** a setting a person changed is named by the label its own screen carries, in In Short, in this table and on the Daily Brief tab alike.

*Proof:* [`test_brief_log.py`](../tests/test_brief_log.py), [`test_device_actions.py`](../tests/test_device_actions.py), [`test_device_handled.py`](../tests/test_device_handled.py), [`test_unavailable_opening_time.py`](../tests/test_unavailable_opening_time.py), [`test_action_source.py`](../tests/test_action_source.py), [`test_settings_change_words.py`](../tests/test_settings_change_words.py), [`test_integrations_tab.py`](../tests/test_integrations_tab.py).

### BRIEF-08 What a Mute Leaves Out

**Last 24 Hours, Short Drop-Outs, Repeat Offenders, In Short and the dashboard's Daily Brief tab leave out a device's rows of the kinds its mutes cover, read as the device is muted today.**
- **Which kinds:** Mute everything covers each kind. A freeze mute covers frozen and never reported. An unavailable mute covers unavailable and unknown. The battery mute covers its own, and the signal mute covers a railed signal and short drop-outs.
- **What stays:** the row saying a device was muted stays, unless it is muted for everything. House events are never left out for a device's mute.

*Proof:* [`test_brief_mutes.py`](../tests/test_brief_mutes.py).

### BRIEF-09 Repeat Offenders

**Repeat Offenders lists devices that failed in one way, with nothing to explain it, as often in the last seven days as Repeat Offender Threshold asks (two by default; see [CFG](Rulebook__17_CFG_Settings.md)).**
- **Where:** a table under its own heading below Now and Short Drop-Outs, with DEVICE, WHAT HAPPENED, TIMES, WHEN, TYPICAL and WITH.
- **On a past day (since 0.32.12):** the seven days end with the day shown. Before, a failure from the days after it was counted, so 25 December's page read "Dec 19 to Dec 26".
- **Left off:** a device whose whole pattern is today, and already told in In Short.
- **A hub's outage explains it (since 0.30.20):** a device that went down with its hub, or came back within 30 minutes of its hub's return, is not counted for that time ([STACK-22](Rulebook__08_STACK_Stacks.md#stack-22-a-hubs-outage-and-the-devices-marked-down-around-it)). Before, a tester's valves that went down with their bridge were listed as failing on their own.
- **WITH:** it names a device that failed in the same second more than once, since one shared second is not a pattern. Where the device has only one failure, a partner in that one is named. It says "every time" only when the partner matched each time.
- **Beneath it:** the paragraph states the seven days the code reads. On the dashboard it reads in the small help style, after "How to read this table.", as Battery Trends' does (since 0.30.13); the emailed brief prints it as it always has.
- **Empty:** the section is left out.

*Proof:* [`test_brief_wording.py`](../tests/test_brief_wording.py), [`test_attribution.py`](../tests/test_attribution.py), [`test_hub_outage_window.py`](../tests/test_hub_outage_window.py), [`tools/panel_checks/check_repeat_offenders.js`](../tools/panel_checks/check_repeat_offenders.js).

### BRIEF-10 The Window

**A sent brief covers the time from the last brief time to this one, and its first line counts the hours it covers, 23 or 25 across a daylight saving change.** Between sends the file carries a rolling day, the last 24 hours, marked "(in progress)" with its span stated. Now is read from the Problem List, so it is current either way.

*Proof:* [`test_brief_window.py`](../tests/test_brief_window.py).

### BRIEF-11 When and Where It Is Sent

**The brief is sent at When to Send It, and How Often decides whether it goes.** The choices are Every Day, with an All-Clear When Nothing Needs Attention; Only When Something Needs Attention; or Never. The file is written either way.
- **Quiet hours:** they do not hold the file or its sending, because the brief carries what quiet hours held back.
- **Which brief is sent:** only the brief that closes a window, once. Never one written by a start, a regenerate or a midnight rewrite.
- **Who gets it:** it is one document, the same for each target. It goes only to Send the Full Brief To, its own list for email and other services that carry the whole document, empty by default. The high-priority and normal-priority targets receive pushes, never the brief (see [NOTE](Rulebook__12_NOTE_Notifications.md)).
- **A service, never an address (since 0.28.9, issue #31):** Send the Full Brief To takes a service chosen from its list. A value holding "@" is refused on Submit: the screen stays open with what was entered, the Daily Brief section opens, an error above it says the field needs an email service, not an email address, and nothing is saved. Before 0.28.9 a typed address was saved, and the brief was handed each morning to an action named after it and never sent. The help text says so and links to the wiki page Sending the Daily Brief by Email. A typed address already saved is listed by the Repairs card for targets Home Assistant does not have, worded so it fits a value that never was a service.
- **Mail:** it goes through Home Assistant's own services, never by Device Sentinel itself. An SMTP recipient is offered as its notify entity and sent the page through smtp.send_message. An old-style notify action already chosen keeps working until Home Assistant removes it. Any other notify entity, such as a Telegram chat, is offered too and gets the brief's text ([NOTE-02](Rulebook__12_NOTE_Notifications.md#note-02-two-priority-tiers)).
- **Daylight saving:** a brief time inside the hour daylight saving repeats sends one brief, and one inside the hour it skips still sends that day's.
- **Not to a phone (since 0.28.12):** a phone chosen in Send the Full Brief To is refused on Submit, with an error above the Daily Brief section saying the brief goes to mail or a persistent notification and the phone gets the live alerts. A phone's push relay will not carry the brief, and it was counted as sent. One saved before is skipped when the brief is sent, with a warning in the log, and the rest of the screen still saves.
- **A target saved as one piece of text (since 0.30.2):** as a hand-edited file can hold, it is one target, never a target per letter.

*Proof:* [`test_brief_email.py`](../tests/test_brief_email.py), [`test_brief_targets.py`](../tests/test_brief_targets.py), [`test_smtp_brief.py`](../tests/test_smtp_brief.py), [`test_notifications.py`](../tests/test_notifications.py), [`test_brief_window.py`](../tests/test_brief_window.py), [`test_priority_targets.py`](../tests/test_priority_targets.py), [`test_brief_not_to_phone.py`](../tests/test_brief_not_to_phone.py), [`test_send_brief_now.py`](../tests/test_send_brief_now.py).

### BRIEF-12 One Page, Sent as Written

**The brief is one HTML page, `daily_brief.html`, rendered once from the composed text by one renderer.**
- **Safe names:** the renderer escapes what it renders, so a device name cannot carry markup.
- **Email body:** the emailed body is that page as written to disk. It is used only when it was rendered from the very text being sent; otherwise the text is rendered again.
- **On a phone (since 0.32.10; James, 24 December 2026):** on a screen 640 pixels wide or less, a table of more than three columns is a block for each row, the device first and each figure with its column's name ("Since: Dec 19, 2:46 AM"), so nothing is off the edge. The five columns of 0.32.9's Now table left DETAILS a word or two wide. The names are hidden in the markup itself, so a mail program that drops the page's styles shows the table alone.
- **Plain text:** the composed text is the persistent notification's body and the plain body for services without HTML.

*Proof:* [`test_brief_email.py`](../tests/test_brief_email.py), [`test_hostile_names.py`](../tests/test_hostile_names.py).

### BRIEF-13 Links in the Brief

**Links in Reports decides whether device names are links: None, Internal URL or External URL, defaulting to None.**
- **Choosing:** each choice shows the address it would publish, and one Home Assistant does not hold is refused.
- **Strict:** None prints names plain, Internal uses only the internal address, External only the external one, and a chosen address later removed prints names plain.
- **Where a link goes:** a device's link opens its page on the Device Sentinel dashboard, /device-sentinel/device/<id>. An integration outage's own row, such as "Zigbee2MQTT", belongs to the house and has no link. Two rows of the same name each link to their own device, in the order the table prints them.
- **The area:** the area beside a name is not an address, so this setting never withholds it. It is left out only where the name already ends in a bracket, as "Soil Moisture (Monstera)" does, or, since 0.29.4, already holds the area's name, as "Kitchen light" in the Kitchen does ([NOTE-13](Rulebook__12_NOTE_Notifications.md#note-13-a-message-says-where-the-device-is)).

*Proof:* [`test_www_retired.py`](../tests/test_www_retired.py), [`test_device_labels.py`](../tests/test_device_labels.py), [`test_settings.py`](../tests/test_settings.py).

### BRIEF-14 Where the Files Live

**The brief and the maintainer files are written to `/config/device_sentinel/`, which Home Assistant does not serve: `daily_brief.html`, `device_telemetry.md`, `classification.md` and `silence_episodes.md`.**
- **No www:** nothing is written under www. At each start a `www/device_sentinel/` folder left from an older release is deleted whole, after its current brief is copied out unless one is already in place.
- **No dated copies:** none are kept.
- **Whole files:** each file is written to a temporary name beside it and moved into place, so a reader never meets half a file.
- **Names:** square brackets, pipes and angle brackets in a name are escaped in the raw files, so a name reads `\[LG\] webOS TV` there. A name's own backslash is escaped first (since 0.28.11), so a device that names itself with backslashes before its brackets cannot turn them back into a link. The brief sent to Home Assistant's persistent notification, which shows it as Markdown, has every square or angle bracket not already escaped escaped too, so a name in a sentence cannot draw a link or load a picture, through Markdown or the HTML the notification lets through; the brief carries no link of its own. A line break in a name becomes a space.

*Proof:* [`test_www_retired.py`](../tests/test_www_retired.py), [`test_report_thread_race.py`](../tests/test_report_thread_race.py), [`test_hostile_names.py`](../tests/test_hostile_names.py), [`test_reports.py`](../tests/test_reports.py).

### BRIEF-15 The Device Telemetry File

**`device_telemetry.md` opens with Devices With A Fault.**
- **Devices With A Fault:** each device with a fault, grouped Freeze, Short Drop-Outs, Battery, Signal, alphabetical within each. The header counts distinct devices.
- **Each line:** the fault, its age from that family's own start, and the Problem List state: [○ open], [✓ acknowledged] or [✗ removed from list]. A device with short drop-outs has no state there, since it is not a Problem List item (since 0.32.9). An acknowledged fault is shown, since the tick silences notifications, never diagnostics.
- **STATUS:** the column reads plain grammar, Reported or Muted with its reasons.
- **GAPS:** shows the last 14 days' longest gaps. The 14-Day Trimmed Maximum is bold inside that series, and the day it sets aside is struck.
- **Rhythms:** beside it, TRIMMED and LOG-NORMAL give the two rhythms, and RULE IN USE names the shorter one.
- **SIGNAL:** the lowest of the 30 days is bold at its first appearance, and each bad signal day is struck, the lowest day included (see [SIG](Rulebook__10_SIG_Signal.md)).

*Proof:* [`test_reports.py`](../tests/test_reports.py), [`test_short_drop_outs.py`](../tests/test_short_drop_outs.py).

### BRIEF-16 The Silence Episodes File

**`silence_episodes.md` records each silence that has spent half the device's own patience.** That is the rhythm in use (the shorter of its two rhythms, see [FRZ](Rulebook__05_FRZ_Freeze.md)) plus half the way to its freeze line, so an episode always opens before the device is called frozen.
- **No house threshold:** no house-wide threshold opens one.
- **Closing:** an episode closes as resumed or as ended by an intervention, with the lag from that intervention to the device's next real report.
- **What it does:** it explains freeze verdicts and decides nothing.
- **No episode:** a device muted for everything or for freeze, or judged by its hub, opens no episode.
- **Keeping:** rows are kept fourteen days, and the header names when the newest row opened, so an empty stretch reads differently from a stopped recorder.

*Proof:* [`test_reports.py`](../tests/test_reports.py), [`test_journal.py`](../tests/test_journal.py), [`test_silence_episode_rhythm.py`](../tests/test_silence_episode_rhythm.py).

### BRIEF-17 A Breaking Change Told Once

**Since 0.30.0, a change an upgrade made to a person's settings is told once, in the next Daily Brief, as a breaking change.**
- **When:** at the first start after the upgrade, as a house event, so the next brief's events carry it. A new install is not told.
- **The battery thresholds:** "Breaking change: alkaline batteries, and lithium and rechargeable batteries, now have their own low thresholds, 10% and 20% respectively. Changes can be made in Settings, Low Battery." ([BAT-03](Rulebook__09_BAT_Battery.md#bat-03-low-battery)).

*Proof:* [`test_battery_thresholds_by_type.py`](../tests/test_battery_thresholds_by_type.py).

### BRIEF-18 Send Brief From the Dashboard

**Since 0.30.2, Send Brief in the dashboard's ⋮ menu sends the brief as its file holds it, the last 24 hours, at once ([DASH-20](Rulebook__14_DASH_Dashboard.md#dash-20-the-menu)).**
- **What it sends:** every device judged and the reports written first, then the brief's rolling day ([BRIEF-10](#brief-10-the-window)), its first line marked "(in progress)" as the file always is between sends.
- **Its title:** "Device Sentinel Daily Brief, Last 24 Hours (22 Nov 2026, 14:20)", the date and time it was sent. The time follows the clock in the Home Assistant profile of the person who pressed it, as Home Assistant reads it: 24-hour, or 12-hour with AM or PM ("22 Nov 2026, 2:20 PM"), or what their language uses. The month is named, so the date reads the same in any order of day and month (James, 22 November 2026).
- **To whom:** the Daily Brief targets, never a phone ([BRIEF-11](#brief-11-when-and-where-it-is-sent)).
- **When:** at once, in Quiet Hours too and whatever How Often says, because a person asked for it.
- **The day stays open:** the scheduled brief still goes at its time, covering its whole window.
- **The event:** every brief sent, scheduled or from the menu, fires `device_sentinel_brief_sent` ([NOTE-12](Rulebook__12_NOTE_Notifications.md#note-12-the-bus-events)).
- **No action for automations:** only a person sends it, from the dashboard.

*Proof:* [`test_send_brief_now.py`](../tests/test_send_brief_now.py).

### BRIEF-19 Short Drop-Outs

**The devices that have short drop-outs ([SIG-17](Rulebook__10_SIG_Signal.md#sig-17-short-drop-outs)) have a section of their own, below the Problem List (Now in the file and the email) and above Repeat Offenders (since 0.32.9; James, 24 December 2026).**
- **Its columns:** DEVICE, NETWORK, LAST 24 HOURS (how many), LONGEST, LAST ONE and WITH, the most drops first.
- **WITH:** the devices that went within a minute of this one at least half the times it did, three named and the rest counted, or "alone". Devices that drop together usually share the cause.
- **Its help, over the table, in James's words:** what a short drop-out is, what to check for one device and for several, that a device leaves after 12 hours without one, and the setting that decides what is short.
- **A day gone by:** read again from the stored drops, by the same rule, for the seven days each drop is kept ([SIG-16](Rulebook__10_SIG_Signal.md#sig-16-short-drops-recorded)). On an earlier day the section is left out.
- **Empty:** the section is left out.

*Proof:* [`test_short_drop_outs.py`](../tests/test_short_drop_outs.py), [`tools/panel_checks/check_short_drop_outs.js`](../tools/panel_checks/check_short_drop_outs.js).

### BRIEF-20 Devices That Keep Rejoining

**A device that rejoined its Zigbee network 10 times or more in a day has a row in a section of its own, below Short Drop-Outs (since 0.33.14; James, 31 December 2026).** It leaves and joins again within seconds, so it is never unavailable, and no other part of the brief has it.
- **Its columns:** DEVICE, NETWORK, YESTERDAY and TODAY, the most first. A device is listed when either day reached 10, so the morning's brief has the whole day before. On a day gone by the columns are that day and the one before.
- **Its help, over the table:** what it is, that a wired switch or plug may be losing power, with its breaker to be turned off before its wiring is checked, and that a battery device may have a weak battery or signal.
- **Where it comes from:** Zigbee2MQTT says each time a device joins again, and ZHA, since 0.33.15, when it comes back under another address ([STACK-33](Rulebook__08_STACK_Stacks.md#stack-33-what-happens-on-a-zha-network)). Z-Wave JS does not, so its devices are never listed. It needs Network Health on ([STACK-26](Rulebook__08_STACK_Stacks.md#stack-26-the-network-health-study)), and goes back 14 days.
- **Why 10:** on the first house, over six days, it gives one to three devices a day. A wall switch there rejoined 151 times in one day and 94 the next, and nothing but its network's page said so.
- **Left out:** a device muted, or muted for signal. It pushes nothing and is not on the Problem List.
- **Empty:** the section is left out.

*Proof:* [`test_way_home_and_rejoins.py`](../tests/test_way_home_and_rejoins.py), [`tools/panel_checks/check_way_home_picture.js`](../tools/panel_checks/check_way_home_picture.js).
