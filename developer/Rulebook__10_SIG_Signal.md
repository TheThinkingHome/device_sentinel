# Device Sentinel Rulebook: Signal (SIG)

*Version: rulebook, 1 January 2027, on Device Sentinel 0.33.15. Index and how the IDs work: [Main__Rulebook.md](Main__Rulebook.md).*

How Device Sentinel reads a device's radio signal, what it keeps each day, how it judges a bad signal day and a stuck reading, and what the Signal Trends tab shows. Signal muting is under [MUTE](Rulebook__03_MUTE_Muting_and_Exclusion.md). How a railed signal reads on the Problem List is in [LIST](Rulebook__11_LIST_Problem_List.md); how it reaches a phone is in [NOTE](Rulebook__12_NOTE_Notifications.md). A device that keeps dropping out is under [UNAV](Rulebook__06_UNAV_Unavailable.md).

### SIG-01 Each Device Against Its Own Normal

**A device's signal is judged against that device's own recent days, never against a fixed number for the house. LQI has no common scale between makers: a device that always reads 90 is fine, while one that usually reads 200 and falls to 90 is in trouble. Signal is recorded first and judged later. Each new judgment waits for recorded data to argue for it.**

*Proof:* [`test_signal_badday.py`](../tests/test_signal_badday.py).

### SIG-02 Which Entity Is a Signal

**An entity is a signal when its device class is signal strength. Otherwise it is a signal when its id, unique id or name holds "linkquality", "lqi" or "rssi". An entity matched only by its name whose unit is a percentage is a quality figure, not a measurement, and is refused. No entity is refused for any other word in its name, except radio noise.**
- **Its unit on the page (since 0.30.13):** a device page's Signal row reads Zigbee2MQTT's "lqi" as "link quality" ("168 link quality"), the words the rest of the dashboard uses.
- **Radio noise, since 0.28.6:** Z-Wave JS gives an 800 series controller a noise reading for each channel. It measures the noise the radio hears, not a link, and is never a signal, whatever its class. It is known by Z-Wave JS's own marks: the translation key signal_noise or avg_signal_noise, "statistics_background_rssi" in its unique id, or a name beginning "Signal noise" or "Avg. signal noise". A name is read only for that beginning, so an ESPHome sensor named "Noise Floor Monitor WiFi Signal" stays a signal, and so does a signal-to-noise ratio; a sensor a person names "Signal noise ..." is taken for noise.
- **What it had learned:** a Z-Wave controller whose noise was its only signal has the signal history it learned from it dropped, so it shows no bad-signal days from a quiet house.

*Proof:* [`test_signal.py`](../tests/test_signal.py), [`test_controller_noise.py`](../tests/test_controller_noise.py).

### SIG-03 Two Scales, One Judged

**A reading's scale is decided by its sign: below zero is RSSI in dBm, zero or above is LQI.** A device keeps one series per scale, never a mixture.
- **Both scales:** where a device reports both, RSSI is the one judged, and LQI is recorded beside it and never judged. If LQI arrived first, the two trade places so nothing already learned is lost.
- **Mixed history:** a stored history that holds both signs is not one measurement and is discarded once at load.

*Proof:* [`test_signal.py`](../tests/test_signal.py), [`test_storage_shape.py`](../tests/test_storage_shape.py), [`test_dated_histories.py`](../tests/test_dated_histories.py).

### SIG-04 Readings That Are Refused

**A signal reading must be a finite number inside its scale's physical range, -130 to 255. Text, infinity, NaN, or a number outside the range is ignored, never brought into range, and the next real reading is recorded as usual. An RSSI reading at the rail value, -128 ([SIG-07](#sig-07-a-railed-signal)), is counted as a rail and never feeds the day's statistics.**

*Proof:* [`test_signal.py`](../tests/test_signal.py), [`test_missed_fold.py`](../tests/test_missed_fold.py), [`test_storage_shape.py`](../tests/test_storage_shape.py).

### SIG-05 What Each Day Keeps

**At each midnight, a device that spoke that day keeps one row, with the day's date.**
- **What the row holds:** the level its link held for all but the worst 5 percent of the day (P5), the middle level (P50), the mean and spread, the highest reading, how many readings came, and how many were rails ([SIG-07](#sig-07-a-railed-signal)).
- **Weighed by time:** the levels are weighed by minutes held, not by readings, so a busy hour does not outvote a quiet one. A reading held for no time counts for nothing.
- **Empty days:** a day with no real reading writes no row. A day of nothing but rails writes a row with the rail count, a reading count of zero and no statistics.

*Proof:* [`test_signal_stats.py`](../tests/test_signal_stats.py), [`test_time_weighting.py`](../tests/test_time_weighting.py), [`test_dated_histories.py`](../tests/test_dated_histories.py).

### SIG-06 The Floor

**A device's floor is the lowest of its daily P5 levels over the last 30 calendar days, ending yesterday, with no day discarded. A day without readings is left empty and shows a dash. The floor judges nothing. Device Telemetry shows the 30 days newest first, the lowest day in bold and each bad signal day struck through.**

*Proof:* [`test_telemetry_signal_columns.py`](../tests/test_telemetry_signal_columns.py), [`test_signal_lows_by_day.py`](../tests/test_signal_lows_by_day.py).

### SIG-07 A Railed Signal

**A rail is -128 dBm, the fill value of an RSSI field the device stopped filling. No radio hears that.**
- **Link quality has no rail (since 0.33.5; James, 29 December 2026):** 255 is the top of the scale and a full signal, and counts as any other reading. The chart's scale stops at 0 and 255 (since 0.33.7). Before, it was taken for an empty field. A device beside its coordinator can hold 255 for weeks: on James's house eight reports from 31 August to 6 December each went back to real readings, six by themselves, and no house's files hold one that did not. The value depends on the coordinator's firmware as well as the link.
- **Days kept before:** a day of nothing but 255 was kept as a rail count with no statistics. It is never judged, is left as it is in the file, and is drawn on the device's page at 255, with no ring.
- **When a signal is railed:** when, on three days in a row by the calendar, the device spoke and said nothing but the rail.
- **On the Problem List:** a railed signal is a problem on the Problem List and reads "Signal railed" there, the same words as the Devices tab, the network pages, the alerts and the brief, never "low".
- **Steady values:** a steady real value is never called stuck, since a strong steady link looks the same.
- **Watching:** a railed device stays watched until a person mutes it for signal. Device Sentinel never stops watching it on its own.
- **Age:** its age is counted from when it reached the Problem List.

*Proof:* [`test_signal.py`](../tests/test_signal.py), [`test_signal_stats.py`](../tests/test_signal_stats.py), [`test_reports.py`](../tests/test_reports.py), [`test_notifications.py`](../tests/test_notifications.py).

### SIG-08 The Bad Signal Day

**Each day's P5 is judged against its normal: the middle of the device's P5 on the days before it, as many as Days of Signal History sets (default 7, from 4 to 14).** It needs at least four of those days.
- **A bad day:** the day is bad when its fall from the normal is at least the Bad Day Drop, 25 points on LQI (10 to 60) or 6 dB on RSSI (3 to 15), and also at least Bad Day Sensitivity (default 4, from 2 to 8) times the device's own spread over those days, the spread taken as at least 1.
- **Both must hold:** so a small wobble on a steady device and a large swing on a jittery one are each passed over.
- **Not judged:** a day whose sign differs from its normal, or whose normal mixes signs.
- **The bad-day line:** the line shown beside a device is its normal less the larger of the two gates. A past day always reads with today's settings.

*Proof:* [`test_signal_badday.py`](../tests/test_signal_badday.py), [`test_signal_badday_hostile.py`](../tests/test_signal_badday_hostile.py).

### SIG-09 Signal: rails and Signal: weak

**There are two sensors, counted apart as Battery: low and Battery: falling are.**
- **Signal: rails:** counts the railed devices.
- **Signal: weak:** counts the devices whose last recorded day was a bad signal day. It counts watched devices only, and leaves out railed devices and those muted for signal or for everything, so one fault never counts twice.
- **Leaving the count:** a weak device leaves the count the next day its signal holds, with nothing to acknowledge, because a weak day is a reading, not an incident.

*Proof:* [`test_signal_stats.py`](../tests/test_signal_stats.py), [`test_entity_defaults.py`](../tests/test_entity_defaults.py), [`test_set_aside_left_out.py`](../tests/test_set_aside_left_out.py).

### SIG-10 No Signal Alert Yet

**A weak signal raises no Problem List item, no push and no Daily Brief line. A railed signal is the one signal problem that does. Any future signal alert errs toward missing a drop-out rather than reporting one falsely. It reaches the Problem List only after a replay on captured drop-outs shows it is rarely wrong.**

*Proof:* [`test_signal_stats.py`](../tests/test_signal_stats.py).

### SIG-11 Evidence Kept for a Later Alert

**When a device's silence opens an episode, the episode keeps the last reading and the day's mean and spread so far.**
- **When the episode completes:** one row of who, when, how long and how it ended joins a stress table, kept as long as the history setting keeps.
- **When a device goes unavailable:** the incident keeps its signal at that moment, and the outcome when it closes.
- **No signal:** a device with no signal records nothing, never a zero.
- **Diagnostics:** the diagnostics download carries the stress table.

*Proof:* [`test_signal_capture.py`](../tests/test_signal_capture.py), [`test_signal_stats.py`](../tests/test_signal_stats.py).

### SIG-12 Signal Trends

**Signal Trends shows each watched, unmuted device with at least 21 days of signal.**
- **For each device:** the middle of its last 7 days' P50 (THIS WEEK), the middle of the days before them (NORMAL), the CHANGE between the two numbers as shown, that change in times its usual swing (VARIANCE), its normal low and bad-day threshold from [SIG-08](#sig-08-the-bad-signal-day), its bad days over the last 14 days, and its readings a day, in that order.
- **One normal (since 0.30.13; James, 28 November 2026):** NORMAL is the typical reading of the weeks before this one, the figure the change is taken from; the bad-day baseline, the middle of each day's low end, is NORMAL LOW, here and on the device page (its chart's legend reads "normal low"). Before, the baseline was ITS NORMAL beside BEFORE THIS WEEK, so a link at 178 this week read against "its normal" of 96. The bad-day threshold is red only on a device with a bad day. The chart is titled "How Each Link Compares With Its Normal", and the summary ends "and 81 had none.".
- **VARIANCE (since 0.30.16; renamed in 0.30.18, James, 2 December 2026):** a device's usual swing is how far its signal normally moves from one day to the next (the spread of its daily middles). VARIANCE says how many usual swings this week sits from its normal, "−11.5×", "+2.0×", or "0.0×" with no sign; red is 2 or more below, green 2 or more above. A help line under the chart says so ("Its usual swing is how far its signal normally moves from one day to the next. VARIANCE is how many of those swings this week's signal sits from its normal."), a bar's hover ends "… variance −11.5×", and the chart's note reads "This week 3 are much weaker than usual and 1 much stronger." The column was SPREADS before 0.30.16 and TIMES ITS USUAL SWING in 0.30.16 and 0.30.17.
- **BAD-DAY THRESHOLD (since 0.30.18; James, 2 December 2026):** the level a day's low end must fall below to be a bad day ([SIG-08](#sig-08-the-bad-signal-day)) is the bad-day threshold here and on the device page (its table, its chart's key and caption, and the line under the chart). It was the bad-day line. The diagnostics reports keep BAD-DAY LINE.
- **Above the table:** the text reads "Each device's typical signal this week, beside its history. A large drop means its radio link has weakened this week."
- **Silent for a week (since 0.32.12):** a device with no reading in the last 7 days has no THIS WEEK (its readings' own dates say so, or, for one silent since before those dates were kept (0.24.4), when it was last heard), so it is left out of the chart, the tables and the counts, and named under the summary: "1 device has sent no signal in the last 7 days and is left out: Soil Irrigation (Monstera)." Over five, the rest are counted. Before, its last seven recorded days stood as this week's, however old. Its bad days stay in Days Several Devices Had a Bad Day.
- **The lists:** devices with a bad day are listed under Devices With Unsteady Signals, and the rest, each named, under Devices With Steady Signals. Days Several Devices Had a Bad Day lists each day on which more than one device had one, the last 30 days with older days behind "Show 7 older days" (since 0.30.13). Devices That Keep Dropping Out lists each device in a flap beside its signal.
- **Both scales:** where a house has both scales, they are filtered apart by kind chips, All, link quality and RSSI, each with its count. A house with one scale has no chips (since 0.31.8; James, 13 December 2026): "All 10" beside "RSSI 10" chose nothing.
- **In Simple:** the tab is hidden and the page opens only from a link (see [DASH](Rulebook__14_DASH_Dashboard.md)).

*Proof:* [`test_dashboard_trends.py`](../tests/test_dashboard_trends.py), [`test_signal_restart.py`](../tests/test_signal_restart.py), [`tools/panel_checks/check_signal_trends.js`](../tools/panel_checks/check_signal_trends.js).

### SIG-13 The Retired Dwell Line

**Dwell, the time a device spent below a danger line drawn from its own floor, is gone from each surface and from storage, and so is the danger line.**
- **Why:** a line drawn from the record it judges sinks to meet a failing device, so a broken link read healthy again within a week.
- **Settings removed:** the settings that shaped it are gone. Sensitivity, Line Lift, Red Threshold and the margin are removed from saved settings, and Anomaly Trim left with the trim itself.
- **Older episodes:** episodes saved before 0.23.19 keep the line they recorded.

*Proof:* [`test_options_migration.py`](../tests/test_options_migration.py), [`test_storage_shape.py`](../tests/test_storage_shape.py), [`test_telemetry_signal_columns.py`](../tests/test_telemetry_signal_columns.py).

### SIG-14 Zigbee Parent Tracking

**Retired.** Device Sentinel does not record which router or coordinator a Zigbee device connects through.

### SIG-15 A Signal Trail on a Freeze

**Retired.** A frozen device's report carries no trail of its last signal readings.

### SIG-16 Short Drops, Recorded

**Since 0.28.0, each drop a device makes is recorded: the device going unavailable as a whole and coming back on its own. A drop back within the device's limit is a short drop.**
- **The limit (since 0.28.2):** the device's freeze margin, the patience Delta Low and Delta High give on top of its rhythm ([FRZ](Rulebook__05_FRZ_Freeze.md)), never more than the Short Drop-Out Limit on the Signal Strength screen (default 30 minutes, from 10 to 60 in steps of 5). The rhythm is left out: it says how often a device reports, not how long it takes to reconnect, so a device that reports every few days had a freeze window of weeks and every drop of its counted as short. A device not yet learned has no limit, and none of its drops is short. A drop recorded before 0.28.2 carries the device's freeze window and is held to the limit in force.
- **Why 30 minutes:** on the second house every short drop-out was back within 43 minutes and every real outage lasted over 100; the margin capped at 30 keeps every short drop-out the margin keeps, and reports the multi-hour outages.
- **Each row:** when the device went, how long it was gone, its limit then, its signal at the drop, its first signal reading within 10 minutes of the return, and its usual signal (the middle of its daily typical signal over its last 30 days).
- **Not counted behind a hub (since 0.30.18; James, 2 December 2026):** a device behind a hub, such as a Tado valve, a Lightwave socket or a Lutron light, has no short drops: it reports no signal, and its drops follow its hub and the hub's cloud, not a radio link. None is recorded, drops an older release recorded for it are not counted, so it is never listed for them, and none counts on its network's page. Its outages are told as unavailable ([STACK-22](Rulebook__08_STACK_Stacks.md#stack-22-a-hubs-outage-and-the-devices-marked-down-around-it)). The hub itself keeps its own, the one thing of it that can be seen.
- **Not recorded:** a return inside the three-minute debounce, since the device never turned unavailable ([UNAV-03](Rulebook__06_UNAV_Unavailable.md), since 0.28.1); a drop an upstream claimed (broker, bridge, network or integration); one that spans Device Sentinel's own restart, whose end measures the restart; one that began within two minutes before an outage of the device's broker, bridge, network or integration, during it or in the three minutes after, on a device slow to return, since the outage has been told (since 0.32.10); one that overlaps Maintenance Mode ([FRZ-18](Rulebook__05_FRZ_Freeze.md#frz-18-maintenance-mode)), since a person is at work on the hardware (since 0.32.10); and one that began inside the startup grace (since 0.28.1), when an integration has not yet published its devices, as Zigbee2MQTT's read unavailable for about half a minute after each restart ([UP-04](Rulebook__07_UP_Upstream_Outages.md)). At the upgrade to 0.28.1 the drops 0.28.0 kept in the 5 minutes after a recorded restart are removed.
- **Kept by days (since 0.28.1):** each drop is kept as recorded for 7 days, at most 100 a device a day; past 100, a drop counts in its day's row only. At the midnight run each drop more than 7 days old is folded into one row per device per day: the drops, how many were short, the total and the longest time out, the average signal at the drop and at the return, and the usual signal. The day rows are held to the History setting. A day with no drops writes nothing.
- **The device page:** a Short drop-outs row in the Signal group, "3 in the last 12 hours, the longest 21m, the last at 7:41 PM". Its count is of the short drops that came back in the last 12 hours, as the status line counts them. Advanced shows it whenever there are such drops; Simple only while the device has short drop-outs ([SIG-17](#sig-17-short-drop-outs)).
- **Diagnostics:** the drops and the day rows are in the download.

*Proof:* [`test_short_drops.py`](../tests/test_short_drops.py), [`tools/panel_checks/check_short_drop_outs.js`](../tools/panel_checks/check_short_drop_outs.js), [`test_hub_outage_window.py`](../tests/test_hub_outage_window.py).

### SIG-17 Short Drop-Outs

**Since 0.28.1, a device with two short drops ([SIG-16](#sig-16-short-drops-recorded)) within 12 hours has short drop-outs. It has them until 12 hours pass with no short drop, each short drop starting the 12 hours again.** It replaces dropping out ([UNAV-06](Rulebook__06_UNAV_Unavailable.md)).
- **Counted:** the 12 hours to add it from when each short drop went; the 12 hours to remove it from when the last one ended.
- **Not on the Problem List (since 0.32.9; James, 24 December 2026):** one device with short drop-outs is something to look at, not something to act on now, so it is listed under Short Drop-Outs in the Daily Brief ([BRIEF-19](Rulebook__13_BRIEF_Daily_Brief.md#brief-19-short-drop-outs)) and nowhere on the to-do list. Several at once make one item ([SIG-29](#sig-29-several-devices-with-short-drop-outs-at-once)). From 0.28.1 to 0.32.8 each had an item and two pushes of its own.
- **Events, and no push (since 0.32.9; James, 24 December 2026):** the bus still fires `device_sentinel_fault` when a device starts to have them and `device_sentinel_recovered` when it stops, kind "short_drop_outs", so an automation keeps working and can send what the phone no longer gets. The record and Repeat Offenders keep the pair too. The phone gets nothing for one device. Which devices have been told is stored with the device, so a restart tells none again, and one that begins inside the startup grace is told when the grace closes.
- **A drop while it has them:** not reported while it is shorter than the device's limit ([SIG-16](#sig-16-short-drops-recorded)), since it may still prove short. One that outlasts the limit is listed, pushed and recovered as the device becoming unavailable, dated from when it went ([UNAV-07](Rulebook__06_UNAV_Unavailable.md)).
- **Mutes:** the Signal mute silences short drop-outs, and the Unavailable mute does not ([MUTE-06](Rulebook__03_MUTE_Muting_and_Exclusion.md)). Muted, the device stays off the brief's section and the group's count, and its page still shows its Short drop-outs row. A device muted while it had them fires `device_sentinel_withdrawn`, not a recovery.
- **On screen:** the device page reads "Short drop-outs, 3 in the last 12 hours", in the warning colour, unless the verdict shown is the worse news, unavailable past its wait, frozen or never reported, when it reads that verdict alone, with no count beside it. A verdict its mutes hide is not shown, so a device muted for unavailable or freeze still reads short drop-outs, as the brief lists it, in the warning colour and with no "muted": the page greys a word and says "muted" only when a mute covers that word (Mute everything any; the freeze mute frozen and never reported; the unavailable mute unavailable and unknown; the signal mute short drop-outs). A word that is no problem, such as reporting, or never reported before any verdict, is greyed by any mute. A hub's Up and Down follow the same rule, and a hub with short drop-outs reads them. "Its hub is down" on a device it controls, with no verdict of its own, is the hub's row on the list, so only Mute everything or the unavailable mute greys it. Signal Trends lists it under Devices With Short Drop-Outs, with its count of the last 12 hours and its signal, and explains it as a device that came back each time within its Short Drop-Out Limit. The brief's Repeat Offenders reads "had short drop-outs twice, and still has them" or "..., and each time they stopped", with no length, since a listing's length is time on the list, not time offline.
- **The upgrade:** a dropping-out item standing at the upgrade to 0.28.1 is removed with no recovery push, and one `device_sentinel_withdrawn` event, kind "flapping", reason "replaced", is fired when the startup grace closes. Short drops count from the next drop. Past dropping-out incidents read as short drop-outs. At the upgrade to 0.32.9 each short drop-outs item on the Problem List leaves it with no push and no event, and its device keeps what the bus was told.

*Proof:* [`test_short_drop_outs.py`](../tests/test_short_drop_outs.py), [`test_freeze_and_unavailable_mutes.py`](../tests/test_freeze_and_unavailable_mutes.py), [`test_problem_words.py`](../tests/test_problem_words.py), [`tools/panel_checks/check_short_drop_outs.js`](../tools/panel_checks/check_short_drop_outs.js).

### SIG-18 Signal Trends While Learning

**A device with a signal and fewer than 21 days of readings is listed under Still Learning with the day its trend starts (since 0.29.2).**
- **Still Learning:** DEVICE, SIGNAL TODAY ("LQI 112", "RSSI −58"), DAYS RECORDED and TREND FROM, most days first. It is under the regular page while some devices are still counting.
- **Before any device has its days:** the tab opens with a box, "Signal trends start on November 27", then "85 devices report a signal. Device Sentinel needs 21 days of readings from each device to learn its own normal, so a weakening link can be told apart from an ordinary bad day. Until then each device's signal is shown on its own page, and short drop-outs are reported from the first day.", and a bar, "Day 7 of 21" and "14 days to go". Below it: Devices With Short Drop-Outs and Still Learning.
- **Muted for signal:** a device muted for signal or for everything is not listed, as on the regular page.
- **Started again (since 0.30.13):** a device whose comparison started again ([SIG-21](#sig-21-a-signal-comparison-started-again)) counts its days from the start, and the list adds STARTED AGAIN, "re-paired Nov 25" or "channel 20 from Nov 25".

*Proof:* [`test_learning_screens.py`](../tests/test_learning_screens.py), [`tools/panel_checks/check_learning_screens.js`](../tools/panel_checks/check_learning_screens.js).

### SIG-19 Radio Channels

**Since 0.29.6, each device page names the channel its radio uses and where that was learned, from what the house already reports. Nothing is measured: no noise reading, no new sensor.**
- **Zigbee:** the network's channel. Zigbee2MQTT gives it in its bridge information; ZHA holds it in memory, read only, and a shape ZHA has changed reads as no channel, never an error. "Zigbee channel 11, from Zigbee2MQTT". The ZHA page's coordinator gains a Zigbee channel row, as Zigbee2MQTT's has.
- **Matter:** a Thread device's own channel, "Thread channel 15, from the device", and a Wi-Fi device's own channel, "Wi-Fi channel 6, 2.4 GHz, from the device", from the diagnostics attributes it reports.
- **Wi-Fi:** the access point the device reports it is joined to, found in the server's scan, "from its access point"; else the network and band its router reports (UniFi's network and radio, a TP-Link Deco's band) or the network it names itself, matched in the scan, "from its network Home"; else its router's band on the house's own networks, "from its band on your network". Two channels possible read "Wi-Fi channel 1 or 6".
- **The scan:** the Supervisor's scan of each network the server hears, with its name, frequency, signal and access point. Where a Wi-Fi network is chosen, the minute's scan is used, with no second scan. Where none is chosen and the server has a Wi-Fi adapter, one scan an hour, for the channels alone. Only the latest is kept, in memory. Home Assistant OS and Supervised only. An adapter not connected to a network (the Supervisor's "enabled" false) is scanned too (since 0.32.6), and named not set up ("adapter_off") only while its scan names no network; it is then asked again in five minutes. A Supervisor that does not answer is asked again in five minutes.
- **The house's own Wi-Fi:** the networks chosen in Settings, the one the server is joined to, and those its devices and router trackers name; then each access point on the same frequency whose address differs from one of those in one pair at most (a router's main, guest, IoT and hidden networks on one radio), each found through the next; then each of those names on each band. The rest are neighbours'.
- **Advanced only:** the row, "Radio Channel", sits after the address rows. A device that says nothing has no row.

*Proof:* [`test_radio_channels.py`](../tests/test_radio_channels.py), [`tools/panel_checks/check_radio_channels.js`](../tools/panel_checks/check_radio_channels.js).

### SIG-20 An Overlap Judged Bad

**A 2.4 GHz Wi-Fi network covers a Zigbee or Thread channel when the Zigbee channel's centre lies within 11 MHz of the Wi-Fi channel's. The overlap is judged bad when the network is the house's own, or a neighbour's heard at 50% or more (since 0.29.6).**
- **Covered:** Wi-Fi 1 covers Zigbee 11 to 14, Wi-Fi 6 covers 16 to 19, Wi-Fi 11 covers 21 to 24.
- **Shown:** a bad overlap is red on the Networks tab's chart and in the heard-networks table ([DASH-19](Rulebook__14_DASH_Dashboard.md#dash-19-the-radio-chart)), and a device's Radio Channel row adds a warning in the warning colour, but only while the card that could clear it is shown and not ticked ([REC-13](Rulebook__15_REC_Recommendations.md#rec-13-channel-cards); since 0.29.7): "Your own Wi-Fi on channel 4 covers this channel." while the house's Wi-Fi card says so, or "A neighbor's Wi-Fi on channel 1, heard at 52%, covers this channel." while the Zigbee network's card shows, which needs its devices to show weak links or short drop-outs. A Thread channel under a neighbor's Wi-Fi has no card, and no warning.
- **What the server hears:** the signal is the server's, where it stands. A coordinator in another room can hear more or less.

*Proof:* [`test_radio_channels.py`](../tests/test_radio_channels.py), [`tools/panel_checks/check_radio_channels.js`](../tools/panel_checks/check_radio_channels.js).

### SIG-21 A Signal Comparison Started Again

**Since 0.30.13 (James, 28 November 2026), a device's signal comparison starts again when it is re-paired or its Zigbee network moves channel.** A device on a new channel, or with a new parent, hears its routers differently, so the days before say nothing of its link now. Seen on the author's house: Zigbee moved from channel 11 to 20 on 25 November and every device was re-paired, and Signal Trends went on comparing each link with its channel 11 days.
- **Re-paired:** when a re-pair restarts its Log-Normal Percentile count ([FRZ-05](Rulebook__05_FRZ_Freeze.md#frz-05-the-log-normal-percentile)), its signal comparison starts from that day too.
- **A channel move:** each Zigbee network's channel is kept, read each minute. When one reads another channel, every watched device on that network starts from that day. A network seen for the first time, or read with no channel for a moment, starts nothing.
- **What starts again:** only what the device is compared with, from the start day on: its normal, normal low and bad-day line. A day on or after the start is judged against those days alone, and not judged until four of them are kept ([SIG-08](#sig-08-the-bad-signal-day)). It is under Still Learning on Signal Trends until 21 days have passed ([SIG-18](#sig-18-signal-trends-while-learning)). Its history stays, and the device page's signal chart marks the day with a dashed line and says "Signal compared from Nov 25, when it was re-paired" or "…when its Zigbee network moved to channel 20".
- **On upgrade:** a device re-paired before 0.30.13 starts from the day of its re-pair, found from its rhythm count as its page finds it.

*Proof:* [`test_signal_restart.py`](../tests/test_signal_restart.py).

### SIG-22 What Is Measured

**Since 0.31.6 (James, 12 December 2026), Device Sentinel times how long a Zigbee2MQTT device takes to carry out a command from Home Assistant.** A device that is often slow to obey is a sick device or a weak mesh, and signal alone does not show it.
- **Measured:** a command Home Assistant sends to an entity of a Zigbee2MQTT device Device Sentinel watches: a light (on, off, toggle, brightness, colour temperature and colour), a switch, a fan (on, off, speed, preset, oscillation, direction), a cover or valve (open, close, position, tilt, toggle), a lock (lock, unlock, open), a thermostat (setpoint, mode, preset, fan and swing mode, humidity, on and off), a number and a select. A command is measured however it names its targets: by entity, device, area, floor or label, or "all".
- **Only a command that changes something:** turning on a light that is on, or setting a dimmer to the brightness it has, asks the device for nothing, so it is not timed. Buttons and text are never timed: they leave no value for the device to report. A scene, a group or Home Assistant's own turn on is timed through the commands it sends to each device.
- **Not judged:** a flash, an effect, a profile or a fade over time (only whether a light that was off came on), and a colour given in a form with no fixed hue.
- **Not measured:** an entity that assumes its state, one in a state other than on or off, an entity with no device (a light group, a template switch; their member entities are measured, each on its own), a Zigbee2MQTT group, a device set aside or excluded, and a device on any other network. ZHA, Z-Wave, Matter and Wi-Fi come later.
- **A press on the device, or a command from outside Home Assistant** (Zigbee2MQTT's own page, Node-RED), is not a command Home Assistant sent, and nothing is measured.
- **The setting:** Measure Response Times, under Advanced, on by default. Off, nothing is followed and no event is sent.

*Proof:* [`test_response_times.py`](../tests/test_response_times.py).

### SIG-23 Following a Command

**A command is followed from the moment Home Assistant sends it to the device's report of the value asked for, and ends one of four ways.**
- **Sent:** the command's own event on the bus.
- **The set message:** Zigbee2MQTT's broker hands Home Assistant its own command back, on `<base>/<device>/set` or, for one gang of a multi-gang device, `<base>/<device>/<gang>/set`. It is matched to its device by the longest friendly name Zigbee2MQTT lists, and to a command on that device sent in the last 2 seconds, the gang deciding between two. This marks when the command left Home Assistant, so the network's time is known apart from Home Assistant's.
- **Confirmed:** the first state the entity writes with the value asked for. Within 5 seconds of the command it must carry the command's context, as Home Assistant writes it; after that, the first state with the value is taken. A report that still carries the old value, which Zigbee2MQTT often sends first, does not end the wait. Unavailable never does.
- **Close is enough** where Zigbee and Home Assistant count differently: brightness within 2 of its 255 steps, colour temperature within 2 mireds, a colour within 2 degrees of hue and 2 points of saturation, or any change of colour (Zigbee keeps colour in its own space, and the colour that comes back can differ), a fan's speed within half its step, a setpoint within half its step, a number within half its step.
- **A cover or valve answers at its first movement:** opening or closing, or a position that moved toward the target. A curtain can take half a minute to close, and timing to the end would measure the motor, not the network. A lock answers at locking or unlocking.
- **No response:** nothing within 60 seconds of the command, or 5 minutes for a device on batteries, since a battery lock or radiator valve checks in only every so often.
- **Which power decides (since 0.31.8; James, 13 December 2026):** Device Sentinel's own power record first, the one on the device page: a device set as Mains Powered waits a minute, one set on batteries five. Only where Device Sentinel knows nothing of its power does Zigbee2MQTT's list decide. Zigbee2MQTT lists some wall switches with no neutral as on batteries; one set Mains Powered waited five minutes before.
- **Superseded:** a newer command to the same entity arrives first, such as on and then off within a second. The older command stops waiting when the newer one is sent.
- **Failed:** reserved for a failure the device or Zigbee2MQTT reports; not yet sent.
- **Sent again (since 0.33.2; James, 28 December 2026):** a superseded command that had waited past the slow line ([SIG-24](#sig-24-the-response-normal-and-slow)) counts as missed: the device had not carried it out, and it was sent again. One replaced sooner, such as by an automation that sends twice at once, says nothing and is not counted; nor is one while the normal is being learned. The event still reads superseded. On James's house from 18 to 25 December, 10 of 12 such commands to one switch also failed in Zigbee2MQTT's log.
- **Not counted:** a command waiting across a clock step or a pause, one sent or ended while its network is down, and any other superseded command. Each still has its event.
- **At a stop,** commands still waiting are dropped without an event.

*Proof:* [`test_response_times.py`](../tests/test_response_times.py), [`test_response_cards.py`](../tests/test_response_cards.py).

### SIG-24 The Response Normal and Slow

**Each device keeps the day's figures and one row for each day with a command, for as long as How Much History to Keep; its normal and its slow line are read from the newest thirty.**
- **The day in progress:** the median of its confirmed commands, the slowest, and how many commands, confirmed, slow and with no response. At the midnight fold it becomes a row; a day with no command leaves none.
- **The normal:** the median of the daily medians of the last 14 days with at least three confirmed commands.
- **Learning:** until 20 confirmed commands across at least three days. While learning there is no normal and nothing is slow.
- **Slow:** a confirmed command more than three times the normal and at least a second over it.
- **A slow day:** three slow commands, or any command with no response.
- **Storage:** a damaged response block is set aside at the storage check and starts again ([STOR-07](Rulebook__18_STOR_Storage.md)).
- **The older days (since 0.33.5; James, 29 December 2026):** the block holds thirty rows, as before, since an older release refuses one with more. A row that leaves it is kept under a key of its own (`response_older`) in the history file, never in the main file: the day, its usual speed, and how many commands were sent, slow and missed. At midnight it is held to the History setting, and a device gone from the house takes its days with it.

*Proof:* [`test_response_storage.py`](../tests/test_response_storage.py).

### SIG-25 Where Response Shows

**What a device does with its commands shows in five places.**
- **The device page:** the Response card ([SIG-30](#sig-30-the-response-card)).
- **A network's page:** the same card for the whole network, and its Worst Offenders ([SIG-31](#sig-31-a-networks-response)).
- **Signal Trends:** a RESPONSE column: the usual, then the last seven days' count, "220 ms, 27 missed, 15 slow", in red with any missed; "learning" while learning. Before 0.33.2 it counted slow days.
- **The Daily Brief:** a Slow to Respond section, one line per device with a slow day yesterday: "Hall Light was slow to respond 6 times yesterday (up to 5.8 s; usually 400 ms)." or "…did not respond to 2 commands yesterday." A muted device, or one with its signal muted, is left out.
- **The Networks tab:** a network where at least three measured devices, and at least a quarter of them, had a slow day yesterday says so on its row and on its page.
- **Nowhere else:** no Problem List item, push or mute of its own.

*Proof:* [`test_response_views.py`](../tests/test_response_views.py).

### SIG-26 The Response Event

**Each followed command ends with one `device_sentinel_response` event per entity.** A call to five lights sends five events with one context. Latency Sentinel reads it from its 0.0.6, pairing on `context_id`, `entity_id`, `service` and `sent`.
- **Fields:** `context_id`, `device_id`, `entity_id`, `integration`, `service` (such as `light.turn_on`), `sent`, `set_message`, `reported`, `gave_up`, `outcome` (`confirmed`, `no_response`, `failed` or `superseded`), `usual_ms`, `upstream_down` and `clock_stepped`.
- **Times, not durations:** local times with microseconds, so another integration does its own arithmetic. `usual_ms` is the only figure, since it is learned.
- **Null, never 0,** where something was not measured: `set_message` without a set message, `reported` without an answer, `gave_up` unless the outcome is no response or superseded, `usual_ms` while learning.
- **Sent inside the startup grace too:** a measurement, not a fault.
- **Fields are only ever added,** never changed, as with the other events ([NOTE-12](Rulebook__12_NOTE_Notifications.md#note-12-the-bus-events)).

*Proof:* [`test_response_times.py`](../tests/test_response_times.py).


### SIG-27 Response Times on Other Networks

**Commands are followed on every network whose state Home Assistant writes from the device's own answer, and timed only on the ones a house has proven (James, 13 December 2026).**
- **The list:** Zigbee2MQTT (its MQTT entities, on a Zigbee2MQTT bridge), ZHA, Z-Wave, Matter (Thread and Wi-Fi), ESPHome, Lutron Caséta, Motion Blinds, Tasmota and, since 0.31.8, Shelly (James, 13 December 2026). Each one's state follows the device's report: ZHA writes it only after the device answers the command; Z-Wave, Matter, ESPHome, Lutron Caséta and Motion Blinds write what the device or its bridge reports; Shelly writes the device's own reply, a later generation's status message or an earlier generation's answer to the command.
- **Proven: Zigbee2MQTT, since 0.31.9 Tasmota, Motion Blinds, ZHA, Z-Wave, Matter and ESPHome, since 0.31.10 Lutron Caséta, and since 0.31.12 Shelly** (James, 14 and 16 December 2026). Each answered every command followed, with its state written from the device's own report: on James's house on 13 December, Tasmota 5 of 5 and Motion Blinds 15 of 15; on Tim Plas's house on 13 December, Tasmota 6 of 6, ESPHome 8 of 8 (two devices), ZHA 6 of 6 (three), Z-Wave 2 of 2 (one) and Matter 2 of 2 (a Thread plug); on Chris Jenkins's house on 13 and 14 December, Matter 5 of 5 (a Thread blind). Matter over Wi-Fi, not yet seen, reports through the same Matter server as Thread. Since 0.31.10, Lutron Caséta: on Walter MacVane's house on 13 and 14 December, 14 of 14 on four dimmers, each state written from the Lutron hub's report (James, 15 December 2026). Since 0.31.12, Shelly: on Chris Jenkins's house on 15 and 16 December, 20 of 20 on two switches, among them a Shelly 1PM Mini Gen3, each in 51 to 94 ms, each state written from the device's own status, which Home Assistant's Shelly code takes only from the device (James, 16 December 2026). A first-generation device and a calibrated cover are not yet seen; a cover that is not calibrated is assumed and not timed. A proven network is timed, counted and sends the event ([SIG-26](#sig-26-the-response-event)). Every other network in the list is built and followed only for the Response Times study ([STACK-24](Rulebook__08_STACK_Stacks.md#stack-24-the-response-times-study)): nothing is counted and no event is sent until a house proves how it reports. Switching one on is adding it to the proven list.
- **Limits:** a minute; ZHA two minutes, since it tries a command three times, about ninety seconds in all; a device on batteries five minutes, as Device Sentinel knows its power or, where it knows nothing, as Zigbee2MQTT lists it ([SIG-23](#sig-23-following-a-command)).
- **Z-Wave's exceptions, not timed:** a light turned on with no brightness asked, and since 0.31.10 a fan turned on with no speed asked (Home Assistant sets the previous value and writes the state at once); a barrier's signalling switch (written at once); since 0.31.12 a cover sent to open, close, a position or toggle, on the Multilevel Switch or Window Covering class (Home Assistant shows it opening or closing once its controller takes the command, before the cover answers; James, 16 December 2026, from the 0.31.10 sweep, as for lights and fans), while its tilt, which is written only when the cover reports it, and a garage door on the Barrier Operator class, which reports its own opening, are still timed; and a device that sleeps (its node status reads asleep or awake), which holds a command until it wakes, possibly hours.
- **A Matter lock answers with locked, unlocked or open,** never locking, unlocking or opening, since 0.31.10 (James, 15 December 2026): Home Assistant shows a Matter lock moving the moment it sends the command, so the moving state says nothing of the lock. Found in Walter MacVane's file of 14 December, two locks confirmed in 1.7 and 2.4 ms. A lock on any other network still answers with its moving state, which its device reports.
- **Network time on Tasmota:** each device announces where it takes its commands, and the command heard on that topic is the network's start, as Zigbee2MQTT's set message is. A relay's power command goes to that relay's entity. Elsewhere `set_message` stays null.
- **Not built:** cloud and polled integrations (a slow answer could be the cloud's or the timer's), and any network no tester runs. Adding one later is a proof on a house and a line in the list.

*Proof:* [`test_response_networks.py`](../tests/test_response_networks.py), [`test_response_zwave.py`](../tests/test_response_zwave.py), [`test_response_matter_lock.py`](../tests/test_response_matter_lock.py), [`test_response_tasmota.py`](../tests/test_response_tasmota.py), [`test_response_proven_networks.py`](../tests/test_response_proven_networks.py).

### SIG-28 Where Response Times Are Not Measured

**A watched device that takes commands, on a network not timed, says why on its page, and its integration's page says it in one line (James, 13 December 2026).**
- **Not proven yet, or not built:** why, and an invitation to become a contributor tester, linking to the Become a Contributor Tester discussion.
- **A cloud or a polled integration:** why it cannot be timed, with no invitation, since a house cannot change it. Told by the integration's own class in its manifest.
- **Takes commands:** an enabled entity of its own, not a setting, in a domain whose commands are followed ([SIG-22](#sig-22-what-is-measured)).
- **Not shown:** for a device with no such entity, a device not watched, with Measure Response Times off, or on a device whose commands are timed. Simple shows it nowhere.

*Proof:* [`test_response_not_measured.py`](../tests/test_response_not_measured.py), [`check_response_note.js`](../tools/panel_checks/check_response_note.js).

### SIG-29 Several Devices With Short Drop-Outs at Once

**When as many devices as Short Drop-Out Alert (Devices) names have short drop-outs ([SIG-17](#sig-17-short-drop-outs)) at once, one item stands for them all on the Problem List, with one alert (since 0.32.9; James, 24 December 2026).**
- **Why:** one device with short drop-outs is for the brief. Several at once usually share a cause, such as a changed Zigbee channel, and someone should hear of it that day.
- **The setting:** on the Signal Strength screen and the dashboard's Settings tab, 0 to 50, default 3. 0 never adds the item; 1 adds it for any one device. On the stored drops of five houses, three to seven days each, two devices at once came about once a week on three of them, three at once came once on each of two houses, and four never.
- **What it counts (since 0.32.10):** a device on the Problem List for being down is not counted: it did not come back, and its own row says so.
- **The item:** "Short drop-outs: 3 devices", with the devices by name, the first six and then "and 2 more", and what several at once may share. It is added as soon as the number is reached and kept up to date as devices come and go. On the dashboard and in the brief its reason is Short drop-outs, in amber, and it has no link, since it is no one device's page.
- **The alert (since 0.32.10; James, 24 December 2026):** sent five minutes after the item is added, with the devices as they stand then: "At 2:15 PM, 9 devices have short drop-outs: A, B, C, D, E, F and 3 more. Look for something they have in common.", in the Signal group of alerts. Devices come back one after another, so an alert at the first moment said the setting's number each time: with 40 devices dropping out, "3 devices". The wait is a held alert's ([NOTE-06](Rulebook__12_NOTE_Notifications.md#note-06-a-fault-waits-its-devices-share)): it survives a restart, and an item that goes or is ticked inside it sends nothing. The devices' own bus events are apart from it (SIG-17), and the item itself fires none.
- **Once a day:** an item added again within 24 hours of the last alert sends none, so a house with several weak devices is not told each time the number is crossed. Counted since the start, so a restart may tell it again.
- **It goes with no alert (since 0.32.10):** fewer devices with short drop-outs can mean that they recovered, that a person muted, excluded or removed one, or that they died, so no alert says it got better. In 0.32.9 one did: "fewer than 3 devices have short drop-outs now. Summary: All clear." while all three were down.
- **Deleted by hand:** it comes back while that many devices have them, with no alert, as any other item does.
- **In the startup grace:** none is added, and one that stands is kept.

*Proof:* [`test_short_drop_outs.py`](../tests/test_short_drop_outs.py).

### SIG-30 The Response Card

**Since 0.33.2, a device's page counts the commands it missed and the commands it was slow to carry out, since those are what a person in the house notices (James, 28 December 2026).** Before, the card drew the usual and the slowest answer each day, which said little.
- **Which devices:** one whose commands are measured ([SIG-22](#sig-22-what-is-measured)). Shown in Simple and in Advanced.
- **The figures:** missed and slow in the last seven days, today included, out of those sent; how often this device fails; how often the other devices on its network do; and its usual speed. A share reads "1 command in 10"; under 20 commands it reads "3 of 12", and with none, "none of 40".
- **The sentence:** the same in words, with the other devices' share and, where more than six in ten were for one of the device's entities, which one: "Most were for Shower Lights."
- **The day:** a line above the chart says what happened on the day pointed at, and at first on the newest day with a command: "Dec 20: 68 commands sent, 12 missed, 1 slow. Usual speed 219 ms. Your other Zigbee2MQTT devices would have had 9."
- **The chart:** a bar a day, missed in red with its number, slow above it in amber. It ends today, and shows as many days as the range chosen. A date and the number sent stand under each day where they fit. On a screen under 600 pixels it is drawn narrower, so its words can be read.
- **The range (since 0.33.5; James, 29 December 2026):** in Advanced the chips above the charts (All, 360, 180, 90, 30 and 14 Days) set this chart with the others, and each day stands under the same day on Battery, Signal and Rhythm, so a trend can be seen across them. With this chart on the page, every chart gives each day a slot of its own and has one for today. The days before Device Sentinel timed the device's commands are shaded and read "not measured yet"; they are not days without a fault. In Simple, and on a network's page, the card has the chips itself. The range is one for the whole dashboard and holds from page to page.
- **The average of the other devices:** a line on each day, at what this device would have had at the share of the other measured devices on its network, itself left out. A day on which those had fewer than 10 commands has none. It tells a bad device from a bad day on the network.
- **Lines for updates and battery changes** stand at their hour and are explained as on every chart ([DASH-24](Rulebook__14_DASH_Dashboard.md#dash-24-what-a-line-on-a-chart-is)).
- **Which One (Advanced):** each entity of a device with more than one, with its own count over the same seven days. Kept by registry id, so a renamed entity keeps its count. A device's two lights can differ widely.
- **Latest Missed or Slow (Advanced):** the newest six, each with its time, how it ended ("missed", "missed, then sent again" or "slow, 1.7 s"), the entity and the command.
- **Kept from 0.33.2 on:** commands sent again, the entity and the newest six are recorded from the update, so they start empty; the days before it have their missed and slow counts. While they do not cover the whole seven days the card says since when they are counted.
- **Storage:** beside the response block, not in it, so an older release still reads that one. A damaged detail is set aside at the storage check and starts again ([STOR-07](Rulebook__18_STOR_Storage.md)).
- **No answer, but already as asked (since 0.33.15; James, 1 January 2027):** a command that asks for what the device is already doing is not timed ([SIG-22](#sig-22-what-is-measured)), and Zigbee2MQTT can still fail to deliver it. Those are a blue bar on top of the day's others, with Network Health on, on a device's page and a network's. They are never counted as missed, in no figure and no comparison: nothing was lost. James asked why a switch with 14 failures had an empty chart: all 14 were "off" to a light that was off. A failure is tied to such a command sent in the 30 seconds before it, each once, and never while the device has a command that is being timed.

*Proof:* [`test_response_cards.py`](../tests/test_response_cards.py), [`test_response_views.py`](../tests/test_response_views.py), [`check_response_card.js`](../tools/panel_checks/check_response_card.js).

### SIG-31 A Network's Response

**Since 0.33.2, a network's page has the Response card for all its devices together, and under it the devices that failed most (James, 28 December 2026).** Commands missed across a network are the plainest sign of how it is doing.
- **Where:** the page of each network with a device whose commands are measured, under its devices, in Simple and Advanced.
- **What differs from a device's card:** the figures give the days before the last seven, where there are at least three, and how many devices are measured; the day's line gives the share that failed; on a phone the figures stand one under another (since 0.33.13); there is no average line, since there is nothing to compare the network with. Its lines are the updates of its coordinator, controller or hub, and of Zigbee2MQTT, and what else changed around it ([SIG-32](#sig-32-what-changed-around-a-network)).
- **What the chart is for (since 0.33.5; James, 29 December 2026):** the card says, in three short paragraphs, what the chart shows, why it matters and how to use it, for a Zigbee network in his words and for each other kind with what applies to it. It was open until the person closed it; since 0.33.15 it is shut until the person opens it (a tester, 31 December 2026).
- **Before and After Each Change (since 0.33.5; James, 29 December 2026):** a table of the newest eight days with a change: what changed, how often commands were missed or slow before it and after it, and a result. A side is at most 14 days, leaves out the day of the change and stops at the change beside it, so no side holds two changes. Since 0.33.6 a router or a Wi-Fi network that comes or goes does not cut short the days of an update, a new Zigbee channel or a new transmit power, which touch every device; its own days stop at any change.
- **The result** reads "Fewer failures" or "More failures" only when the share moved by half or more and by more than twice what the days differ among themselves; else "About the same". A side with under three days or under 100 commands reads "Too few days to compare". It says what came after a change, never that the change caused it.
- **The coordinator's messages (since 0.33.7; James, 29 December 2026):** on Zigbee2MQTT, while Network Health is on, a second row under a change compares how many of the coordinator's messages got no answer, by the same days and the same test. The commands come only from the devices that take them; the messages are every device's, sensors included. It shows where messages were counted on both sides of the change.
- **The network's bad hours (since 0.33.9),** as a third row, where they were counted on both sides ([STACK-30](Rulebook__08_STACK_Stacks.md#stack-30-bad-spells-and-this-week-against-the-last)): "Fewer bad hours", by the same test as the commands.
- **A few devices or all of them:** where fewer than half the measured devices had four in five of the missed and slow commands, the sentence says so: "4 of its 13 measured devices had 80 of the 92."
- **Worst Offenders:** each device with three or more missed or slow in the last seven days: DEVICE, MISSED, SLOW, SENT, FAILS, the days before, and LATEST. In order of how many, not of the share: a plug that failed one of its two commands would come first by share.
- **What it does not cover:** only devices that take commands are measured. A sensor that loses messages does not show here.

*Proof:* [`test_response_cards.py`](../tests/test_response_cards.py), [`test_network_changes.py`](../tests/test_network_changes.py), [`check_response_card.js`](../tools/panel_checks/check_response_card.js).

### SIG-32 What Changed Around a Network

**A change around a network is written down when it is seen, so that what its devices did before and after can be compared (James, 29 December 2026).** A mesh often gets better or worse on the day something around it changed, and that day is hard to find weeks later.
- **What is kept:** the moment, the network, what changed, and from what to what. Updates are not kept here: they are read from the firmware histories ([DEV-15](Rulebook__04_DEV_Device_Identity.md)).
- **Zigbee channel (since 0.33.5):** the network of Zigbee2MQTT or ZHA moved to another channel. A channel read for the first time is no change, nor is one that could not be read for a moment.
- **The coordinator's transmit power (since 0.33.6),** as Zigbee2MQTT's settings give it, in dBm, or "the default" where they give none.
- **Routers (since 0.33.6):** a Zigbee router that joined the network or left it, from the list of Zigbee2MQTT or ZHA. It counts once it has held ten minutes, since a re-pair takes a router off the list for a moment, and is dated from when it was first seen. A list that cannot be read is no change, and a new name is none. Since 0.33.7 a network read and found to have no router is known as such, so its first router is told, and the last one to leave. Until 0.33.12 no ZHA device was recognized as a router ([STACK-27](Rulebook__08_STACK_Stacks.md#stack-27-each-devices-route)), so ZHA's list was empty: the first list read after the update is taken as it is, and none of its routers is told as joining.
- **Wi-Fi channels (since 0.33.6):** the house's own and the neighbors' ([SIG-33](#sig-33-when-a-wi-fi-channel-has-changed)).
- **Zigbee2MQTT restarted (since 0.33.6):** it went offline and came back while Device Sentinel was listening. Since 0.33.8 it says when Zigbee2MQTT had lost its coordinator ([STACK-29](Rulebook__08_STACK_Stacks.md#stack-29-a-networks-hours-kept)). One within five minutes of a recorded outage is that outage.
- **Where it shows:** a dashed purple line on the Response chart of the network's page and on every chart of its devices' pages, and a row in Before and After Each Change ([SIG-31](#sig-31-a-networks-response)).
- **Listed, not drawn (since 0.33.6):** "What else happened around this network", under the chart and shut at first, lists a Wi-Fi change that does not reach the Zigbee channel, a restart, and each router that was frozen or unavailable for three hours or more, from the Problem List's own record. A person's own Wi-Fi can pick a new channel every day or two: on James's house it moved at least four times from 21 to 28 December, never near the Zigbee channel. Drawn, those lines would hide the ones that matter, and no change would have three days on each side.
- **A network with no command timed** has no chart. Its page has the whole list instead, its updates included, under What Changed Around This Network.
- **Outages (since 0.33.6):** the network's own outages are blue lines on its page's chart, as wide as they lasted, and since 0.33.7 one too short to be a band is a plain line, without those a restart of Home Assistant caused. They end no side in Before and After Each Change.
- **How long:** as long as How Much History to Keep, and at most 500 rows for the house.
- **A kind this release does not know,** written by a newer one, is kept and not shown.

*Proof:* [`test_network_changes.py`](../tests/test_network_changes.py), [`test_mesh_changes.py`](../tests/test_mesh_changes.py), [`check_response_card.js`](../tools/panel_checks/check_response_card.js).

### SIG-33 When a Wi-Fi Channel Has Changed

**A Wi-Fi change counts once it has held for hours, and is dated from when it was first seen (since 0.33.6; James, 29 December 2026).** A network heard faintly comes and goes with each scan, and a phone's hotspot is there for an evening.
- **What is watched:** the 2.4 GHz channels of the house's own Wi-Fi, taken together, and of each neighbor by its network's name, from the scan of [SIG-19](#sig-19-radio-channels), once in five minutes and judged by the hour.
- **The house's own:** a new channel is heard in half of an hour's scans for three hours in a row; a channel is left when three hours pass with none. An access point heard now and then is still there.
- **A neighbor:** begins to count at 50% signal or more, for six hours in a row, and is gone once it has been under 40% for six, so one heard at about 50% is not a change each day.
- **A move** is told once: the half of it that is ripe first waits up to three hours for the other.
- **The first nine hours** in a house say what is there. A restart in them begins them again; after them, what is known is kept across a restart.
- **When it was first heard is kept across a restart (since 0.33.13; James, 31 December 2026),** and when a channel left was last heard. A router that restarts at 3 AM is often on another channel afterwards, and a Home Assistant that restarts some minutes later lost the time: James's moved at 03:01:52 and was dated 03:42:39. A stop of more than an hour begins the date again.
- **A network with no name** on the channel of a named one is taken for that router's own second network.
- **Drawn or listed:** a change is drawn on a Zigbee network's charts when the Wi-Fi begins or ceases to cover its channel, by the test of [SIG-20](#sig-20-an-overlap-judged-bad), with the Zigbee channel the network had then. Every other one is listed ([SIG-32](#sig-32-what-changed-around-a-network)). On the Wi-Fi's own page, and its devices' pages, each change of the house's own is drawn; none has a row in Before and After Each Change, where a router that moves every day or two would leave nothing to compare.
- **What it cannot say:** the scan is what the Home Assistant server hears from where it stands, not the coordinator. It needs Home Assistant OS or Supervised and a Wi-Fi adapter.
- **In the download,** a neighbor's name is a stand-in, as each Wi-Fi name is ([STOR-21](Rulebook__18_STOR_Storage.md)).

*Proof:* [`test_mesh_changes.py`](../tests/test_mesh_changes.py).

### SIG-34 Whose Signal a Link Quality Is

**Since 0.33.8 (James, 30 December 2026), the Signal card of a Zigbee device says whose signal its link quality is.** The coordinator measures the last step into it. For a device that connects through a router, that is the router's signal and not the device's own.
- **Where the way is known** ([STACK-27](Rulebook__08_STACK_Stacks.md#stack-27-each-devices-route)), the card names the router, or says the device connects straight to the coordinator.
- **Where it is not,** it says both.
- **The judgments are unchanged:** a bad day is still a day whose readings fell, whichever link they were of.

*Proof:* [`tools/panel_checks/check_network_routes.js`](../tools/panel_checks/check_network_routes.js).
