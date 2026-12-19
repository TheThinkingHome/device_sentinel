# Device Sentinel Rulebook: Battery (BAT)

*Version: rulebook, 19 December 2026, on Device Sentinel 0.32.3*

This section covers how Device Sentinel reads a battery, says when it is low, judges where it is heading, and keeps what a better forecast will need. What powers a device (the Power row and its answers) is under [DEV](Rulebook__04_DEV_Device_Identity.md). Battery mutes are in [BAT-04](#bat-04-battery-mutes), and muting in general is under [MUTE](Rulebook__03_MUTE_Muting_and_Exclusion.md).

### BAT-01 Which Entity Is Read

**A device's battery is read from one entity of its own with device class battery.**
- **Percentage first:** a percentage is chosen over a binary low sensor. The binary is used only where there is no percentage, and reads "on" as low.
- **Several to choose from:** one from the device's own integration is chosen over one another integration added, and the lowest entity id breaks a tie.
- **Added entities:** an entity another integration added, such as Battery Notes', never counts as the device reporting.
- **A store of energy (since 0.30.12; James, 27 November 2026):** an EcoFlow power station's battery sensors (ecoflow_cloud, ecoflow_api) give its charge, which is used and refilled, not a cell wearing out. They are not read, so it is never called low or falling.

*Proof:* [`test_battery.py`](../tests/test_battery.py), [`test_foreign_entities.py`](../tests/test_foreign_entities.py), [`test_energy_store_battery.py`](../tests/test_energy_store_battery.py).

### BAT-02 What Counts as a Reading

**A battery reading is a finite number from 0 to 100.** Anything else is ignored and the last verdict holds: text, infinity, NaN, or a number out of range.
- **Raw scale:** a device whose battery reads over 110 on two different days is on Zigbee's raw scale of 0 to 200. Its readings are halved, and its stored history is halved once. Since 0.30.13 its page's Battery level row shows the percentage alone, "85%", where it read "170 raw (85%)".
- **How long the mark lasts:** until the next battery change or firmware update, when the device is measured again.
- **Before it is proved raw:** a reading over 100 is ignored.
- **Proved again after a clear (since 0.28.12):** after a battery change or a firmware update clears the raw mark, everything stored is in percent, since a reading over 100 is ignored until the scale is proved again. Proving it then halves nothing, where it once halved the history a second time and took the halved days for another new battery, every few days.

*Proof:* [`test_battery.py`](../tests/test_battery.py), [`test_storage_shape.py`](../tests/test_storage_shape.py).

### BAT-03 Low Battery

**A battery is low when its reading is at or below the threshold for its battery type (since 0.30.0): Alkaline Batteries 10%, Lithium and Other Batteries 20%, Rechargeable Batteries 20%, each a setting on the Low Battery screen.**
- **Which type:** from the owner's answer or Battery Notes' library ([DEV-08](Rulebook__04_DEV_Device_Identity.md)). Alkaline: AA, AAA, AAAA, C, D and their LR names. Rechargeable: anything named rechargeable, an LIR cell, an 18650, LiFePO4 or NiMH. Lithium and other: coin and CR cells, lithium AA and AAA, everything else, and a battery whose type is not known.
- **Why these:** an alkaline cell at 10% still has weeks of use. A lithium cell holds near full and then falls fast, and a rechargeable is charged, not replaced.
- **Low is the percentage only (since 0.30.12; James, 28 November 2026):** a battery is low by its percentage, never by its voltage. A coin cell's voltage is a state of its own, voltage falling, below.
- **Voltage falling (since 0.30.12; James, 28 November 2026):** a device with one coin or CR cell that reports its voltage has its voltage falling at a resting voltage of 2.899 V or under, wherever its percentage reads, and it clears above 2.949 V. It is said as 2.9 V everywhere, to a tenth. Its resting voltage is the higher of today's highest and the last day's, so a reading in a transmit's sag decides nothing. Not a setting. It is listed on the Problem List as "battery voltage is falling, 2.6 V (new 3.0, spent 2.0)", counted on the Battery: falling sensor with the event kind `falling_battery`, and named on Battery Trends under Batteries With Problems. It sends no push, at its start or at its end. Its history in the Daily Brief says "battery voltage is falling: 2.8 V since 8:17 AM. The cell is near its end; replace it regardless of its percentage.", and the brief's battery lines add "Battery voltage falling: <name> (2.6 V)." It has no time left until there is data to forecast from: each day's highest and lowest voltage is already kept with the battery's day ranges for that. A cell first marked inside the startup grace is marked when the grace closes. A new battery clears it.
- **Low wins (since 0.30.12; James, 28 November 2026):** a cell low by its percentage is low, never voltage falling as well, and a coin cell under the line says both in one place, "battery 9%, 2.4 V".
- **Reported in tenths (since 0.30.12; James, 27 November 2026):** most Zigbee devices report their voltage in tenths of a volt, so 2.9 stands for anything from 2.90 to 2.99 V. A device whose voltages, today and on its last three kept days, have all been whole tenths is coarse, and its voltage is falling at 2.8 V or under and clears above 2.85 V. A millivolt reading in that window makes it fine, judged just under 2.9 V, until it ages out. Days before the device's last firmware update are not read, since an update can change how it reports. Its device page says so.
- **A cold battery's voltage (since 0.30.8; James, 26 November 2026):** a cell's voltage falls in the cold and comes back when it warms. So where the device's own temperature at the moment of a resting voltage is below 10 °C, the voltage is corrected to what it would read at 20 °C: 5.5 mV a degree for one coin cell, measured on a tester's outdoor CR2032, and 3 mV a degree for each AA or AAA cell, alkaline or lithium, from the makers' charts, times the number of cells. Correction is per chemistry, never learned per device. A coin cell's voltage falling line judges the corrected voltage; nothing judges an AA or AAA by its voltage, so for them it is only shown. The device page shows the reading and then the corrected value, "Resting voltage 2.844 V (2.965 V corrected for −2 °C).", with the temperature in Home Assistant's unit; a coin cell shows its resting voltage always, an AA or AAA pack only when it is corrected. Without a temperature, at 10 °C or warmer, or AA and AAA cells with no count, the voltage is read as it is. Charts and forecasts do not read voltage yet.
- **The upgrade (since 0.30.0):** every house moved to these defaults, whatever single threshold it had, a breaking change told once in the Daily Brief ([BRIEF-17](Rulebook__13_BRIEF_Daily_Brief.md#brief-17-a-breaking-change-told-once)).
- **A battery added later (since 0.31.5):** a battery reading an integration adds to a device already watched, as a re-pair or a firmware update can, is judged from what it reads when it is chosen, and its first value is its level. Before, it waited for its level to change, which can take days, so a cell at 5% when added stayed unflagged until then; a restart read it.
- **Kept until replaced (since 0.30.16; James, 1 December 2026):** a low battery stays low until the battery is replaced or recharged. A tired cell at rest climbs back a few points and falls again: Door 2nd Bedroom's AAA pair went low at 10%, fell to 7.5% and climbed back to 13.5%, and under the old margin of 3 it cleared and the low started again days later. So a percentage clears only above its threshold plus 25 (45 percent at 20, 35 at 10), the rise a new cell gives ([BAT-06](#bat-06-a-new-battery-is-detected)), or when a replacement is detected at the day's end, or confirmed or dated on the device page on or after the day it went low. A binary low sensor clears when it reads "off", as before.
- **A device's own line (since 0.31.3; James, 9 December 2026):** the Low at row on a device's page, under Battery level, shows the line its battery is judged by, "10%, the line for alkaline". In Advanced its pencil sets a line for that device alone, a whole percentage from 1 to 99, which then reads "15%, this device's own (alkaline is 10%)", and "Use the alkaline line, 10%" clears it. It wins over the type's line wherever a threshold is read: the low judgement, the clear margin, the charts, the forecasts and the reports. Why: Walter's entrance lock stops at about 70%, since its motor pulls the cell down. Only a device that reports its battery as a percentage takes one. Simple shows the row only when the line is the device's own. It is an answer, kept in the answers file ([STOR-20](Rulebook__18_STOR_Storage.md)); a malformed or out-of-range entry there is dropped and counted; it goes when its device leaves Home Assistant; and the download gives each device's line, a number, never a name. Setting it judges the battery again at once: a line raised over the level makes it low now, and a lower one is a person's lower line, below.
- **A lower line:** a person who lowers the line, in settings, on the device page's Low at row, or by giving the device a type with a lower line, has said a level above it is not low, so a low cell is judged by the new line alone, at once. A cell low at 15% as a type not known (20%) clears when it is set to AAA (10%). A line that moves without a person, as when the battery a device reports is read after a restart, never clears it.
- **When a reading is judged:** as soon as it arrives. A value the device sends again unchanged after an outage is recorded and judged at its next change.
- **Level only:** low is about the level only. A battery that stops reporting is judged by the freeze and unavailable rules, never as a battery problem.
- **Startup grace:** a battery that first reads low inside the startup grace is held until the grace closes, then judged. A low that stood before the restart stays.
- **The Problem List (since 0.30.16; James, 1 December 2026):** the item says the level, when it crossed and what to do, never that it is below the threshold: "Door 2nd Bedroom: battery 13.5%, crossed the threshold on Nov 24, replace or recharge" (since 0.30.20, James, 4 December 2026; before, "replace or recharge it"), and under it "Battery crossed the threshold on Nov 24, 2026 at 3:00 PM. Its current level is 13.5%. Replace or recharge it." Its end is told as "battery replaced or recharged".
- **The words:** while the level reads at or below the threshold plus 25, the brief, and the phone push that uses its words, say "battery crossed the threshold on <date>. Its current level is <N>%." Above that, they say "battery read low, since replaced or recharged", with no number. They never say "since recovered", since a tired cell does not recover.

*Proof:* [`test_battery.py`](../tests/test_battery.py), [`test_battery_added_later.py`](../tests/test_battery_added_later.py), [`test_battery_thresholds_by_type.py`](../tests/test_battery_thresholds_by_type.py), [`test_battery_low_at.py`](../tests/test_battery_low_at.py), [`check_battery_low_at.js`](../tools/panel_checks/check_battery_low_at.js), [`test_low_battery_clear.py`](../tests/test_low_battery_clear.py), [`test_coin_cell_cold_voltage.py`](../tests/test_coin_cell_cold_voltage.py), [`test_coin_cell_coarse_volts.py`](../tests/test_coin_cell_coarse_volts.py), [`test_coin_cell_voltage_falling.py`](../tests/test_coin_cell_voltage_falling.py), [`test_battery_level_text.py`](../tests/test_battery_level_text.py), [`test_battery_wording.py`](../tests/test_battery_wording.py).

### BAT-04 Battery Mutes

**A battery mute is set by integration, label or device, never by entity, since a device can change which battery entity it reports through.**
- **While muted:** the battery is still judged and its verdict kept, but it is never shown. It stays off all lists.
- **On unmute:** a low battery appears at once, with the time it first read low.
- **Leaving the Problem List:** an item that leaves because of a battery mute leaves silently.

*Proof:* [`test_exclusions.py`](../tests/test_exclusions.py), [`test_brief_mutes.py`](../tests/test_brief_mutes.py).

### BAT-05 One Reading a Day

**At each midnight, a battery device heard that day keeps one level for the day, with the day's date. A day the device was not heard writes nothing, so a gap never reads as a flat stretch.**
- **Which level (since 0.30.7; James, 26 November 2026):** the day's highest, not the level held at midnight, so a battery that sags under load or in the night cold is judged by what it recovers to. Of the levels heard ([BAT-06](#bat-06-a-new-battery-is-detected)), one held at two moments or more decides; a day with none held takes the highest heard. The level carried in at midnight counts only until the battery reports something new (below), and only once the device is heard that day, or a device not heard would carry yesterday's level as today's. Where the level held at midnight rounds to the day's high, the level held is kept, so a half step is not lost.
- **The carried level steps aside (since 0.32.3; James, 19 December 2026):** the level held at midnight stands in for the new day until the battery reports a new level or a new voltage. Its first such report sets the carried level aside, and the day's high and low start from that report. The same level repeated in the device's other messages (a check-in, its link quality, a door opening, the values sent again after a restart) is not a report: Zigbee2MQTT repeats the last battery level in every message, so Device Sentinel cannot tell it from a fresh one. A battery that reports nothing new all day keeps the carried level as the day's high and low. A new voltage with the same percentage is a report and starts the day at that percentage. A first level ever heard, or a first voltage after the upgrade, sets nothing aside. Before 0.32.3 the carried level stayed among the day's levels whenever the device spoke, so a battery that sagged one evening carried that low into the next day, and a falling battery's high ran a day behind. Days already kept are left as they were. Third Reality sensors report their battery about every 12 hours on a timer of their own, so most of their days hold one or two reports. Proof: [`tests/test_battery_carried_level.py`](../tests/test_battery_carried_level.py).
- **The trends and forecasts** read this series, so they judge by the day's highest from 0.30.7 on. The low warning still reads the level the device holds now.
- **The upgrade:** once, at the first start on 0.30.7, each kept day with a day range takes that day's highest in place of its midnight level, except a high equal to the day before's level, which is the level carried in. The mark that it is done is kept with the history ([STOR-19](Rulebook__18_STOR_Storage.md#stor-19-upgrades-and-older-releases)).

*Proof:* [`test_battery_trend.py`](../tests/test_battery_trend.py), [`test_battery_last_replaced.py`](../tests/test_battery_last_replaced.py).

### BAT-06 A New Battery Is Detected

**A rise is a possible new battery when the level gains 25 points or more from one midnight to the next, or lands at 95 or more having gained 10 or more. It is a new battery when the whole next day stays above the old battery's highest level.**
- **How the level is sampled (since 0.28.12):** each moment the device is heard is a sample of the battery level it holds: its own battery report, and each time it speaks, such as a motion or a door report, since the level it holds is still its own. Each day keeps each whole-number level heard, at most 101 and none dropped, and how many moments each was heard at. The device speaking counts as a moment at most once a minute, read once the message's other entities are written, so a battery report and a link-quality change in one message are one moment, and the report is read at its new level. The day's low and high count only levels heard at two moments or more, so a value held for seconds, as a reconnect can give, decides nothing. A day with no level heard twice counts all its levels.
- **The test (since 0.28.12):** the new battery's first whole day must have its low above the old battery's high plus 2. The old battery's high is read from the days before the day of the change, which holds both:
  - **A rise that lands at full,** 95 or more: the whole day before. A battery that collapses and is changed after a day at its low is found.
  - **A rise that lands below full,** which a new battery never does: the two days before. A lock's low warning held a whole day, or a dip held over one night, comes back to where the old battery already read, and is refused.
- **What this refuses:** a lock's low warning held over a night or a day, a coin cell that sags one cold night, a battery that swings with the day's warmth, and a slow drift on a warm day. A swing reads at its old high the day before the rise, so its next day never clears it.
- **What is left to a person:** a battery that collapses from near full and is changed the very next day reads exactly as a sag does, and is refused. The person can give the day ([BAT-07](#bat-07-battery-last-replaced)). A sag at full held a whole day is taken for a change, and Cancel puts everything back.
- **Just after the upgrade:** with no day kept before a rise, the rise is judged on the midnight levels alone, as before. Three days fill from empty.
- **Each day's low and high are kept (since 0.29.3):** at midnight, a device heard that day keeps the day's lowest and highest level as one dated row, beside its lowest and highest voltage ([BAT-16](#bat-16-kept-for-a-better-forecast-later)). As many rows are kept as How Much History to Keep has days, as the daily levels are, and the rule reads its days before from the newest of them. A day the device was not heard writes no row, as it writes no daily level ([BAT-05](#bat-05-one-reading-a-day)). A day folded twice, as a restart across midnight can give, is one row holding both parts. The three days an older release kept become dated rows at the upgrade, the newest on the day before the file was last saved.
- **The day's samples survive a power cut (since 0.29.3):** the levels heard today, their counts and the day's voltages are written with the clocks, every few minutes, rather than with the main file ([STOR-15](Rulebook__18_STOR_Storage.md#stor-15-what-is-recorded)).
- **Back to an older release:** 0.29.2 and earlier read neither the rows nor the day's samples from the clocks, so for its first days back the rule judges a rise on the midnight levels alone, as just after an upgrade. The newest 30 rows are kept, unread, and in use again on the return. Older rows are lost at the older release's first write of the history file; the rest of that file is kept.
- **The history:** starts again from the day the rise appeared, so each trend and forecast describes the battery in the device today. The old history is kept, unread.
- **Raw scale:** a new battery is measured again for the raw scale ([BAT-02](#bat-02-what-counts-as-a-reading)).
- **The words:** each surface says "replaced or recharged", because the level cannot tell the two apart. The exception is the device page's Battery last replaced row and its card, which [BAT-07](#bat-07-battery-last-replaced) governs.

*Proof:* [`test_battery.py`](../tests/test_battery.py), [`test_battery_last_replaced.py`](../tests/test_battery_last_replaced.py), [`test_battery_wording.py`](../tests/test_battery_wording.py), [`test_battery_replacement_rule.py`](../tests/test_battery_replacement_rule.py), [`test_battery_day_fields_hostile.py`](../tests/test_battery_day_fields_hostile.py), [`test_battery_day_level_cap.py`](../tests/test_battery_day_level_cap.py), [`test_battery_stray_counted_twice.py`](../tests/test_battery_stray_counted_twice.py), [`test_battery_day_ranges.py`](../tests/test_battery_day_ranges.py).

### BAT-07 Battery Last Replaced

**The device page shows the day the battery was last replaced, in Simple and Advanced, in a row named "Battery last replaced".**
- **A detected replacement:** is used until the person answers, and the Confirm Battery Replacement card asks. Confirm keeps it, Change date splits the history at the day the person gives, and Cancel joins the history back.
- **Dates the person gives:** a future date is refused. A date older than the oldest kept day gives the whole kept history to the new battery.
- **Cancel:** leaves the 42-Day Log-Normal Percentile's day count as it stands.
- **Older detections:** a replacement detected before 0.26.7 counts as confirmed.
- **Rechargeable:** a device whose power answer is Rechargeable, or whose battery type is in the rechargeable group ([BAT-03](#bat-03-low-battery)), from the person or the Battery Notes library, reads Battery last charged.
- **A charge is not a question (since 0.31.8; James, 13 December 2026; issue [#59](https://github.com/TheThinkingHome/device_sentinel/issues/59)):** a detected charge of a rechargeable battery is recorded with its day, its life row kept ([BAT-08](#bat-08-each-batterys-life-is-kept)), and waits for nobody: no Confirm Battery Charge card and no Daily Brief line. A charge detected before, still waiting, stops waiting. The pencil still sets or changes the day. With nothing waiting there is no Cancel, so a rise taken for a charge in error is put right by giving the day.
- **No replacement yet:** the row reads, for example, "Device first detected August 12, 2026. No battery replacement yet."
- **Two detections waiting (since 0.28.12):** a second detected replacement while the first still waits for a person adds to the saved history rather than replacing it, so no day is lost and Cancel can join each back.

*Proof:* [`test_battery_last_replaced.py`](../tests/test_battery_last_replaced.py), [`test_battery_stacked_detections.py`](../tests/test_battery_stacked_detections.py).

### BAT-08 Each Battery's Life Is Kept

**When a battery is replaced, one row is kept for the battery that ended.** Nothing reads these rows yet.
- **What a row holds:** the device, its maker and model, battery type and count, the days it went in and came out, whether its start was seen, its first kept day and level, its last level, and the last day the device was heard.
- **Where the start comes from:** the replacement on record, detected, confirmed or given by the person. With none, it comes from the day Device Sentinel first saw the device, marked as a start not seen.
- **The first kept day as the start:** only where the first kept day is older than the start on record, or there is neither a start nor a first-seen day, is the first kept day taken as the start, marked not seen. Otherwise the start is never read from the kept history, which retention trims.
- **How many:** the house keeps up to 5,000 rows for good, and the diagnostics download carries them.
- **Corrections:** Cancel takes a row back. A day the person gives over a waiting detection corrects its row, and any other day adds one. A rise the person already dated keeps one row.

*Proof:* [`test_battery_lives.py`](../tests/test_battery_lives.py).

### BAT-09 Coarse Batteries

**A fall of 5 points or more from one day to the next is a coarse step.**
- **When a battery is coarse:** after two coarse steps, while its kept history of at least 30 days holds no smaller change. Any smaller change makes it smooth again. A battery that never changed is not coarse.
- **Never changed (since 0.30.13; James, 28 November 2026):** a battery whose level has not moved once in 14 days of history or more, such as a 3 V lithium cell held at 100%, reads Never changed, "never changed" on its page, rather than Not enough data.
- **What it changes:** its forecast is withheld from the first coarse step, and a coarse battery is judged by the low threshold alone.
- **On screen:** Battery Trends reads Smooth, Not enough data, Never changed or Coarse. The device page's Battery reports in row, in Advanced, reads the same in plain words: "small steps", "not known yet" or "steps of 5% or more".

*Proof:* [`test_battery_steps.py`](../tests/test_battery_steps.py).

### BAT-10 When a Battery Is Judged

**A battery is judged for falling and given a time left only when all three hold:**
- **Level:** it reads at or under three times its battery type's low threshold (30 percent for alkaline at the default 10, 60 percent for lithium, other and rechargeable at the default 20).
- **History:** it was heard on at least 28 of the last 42 days.
- **Steps:** it is smooth ([BAT-09](#bat-09-coarse-batteries)).
- **Otherwise:** its page and Battery Trends row show the level and the weekly averages, and say nothing more.
- **Coarse batteries:** are judged by the low threshold alone, and the page reads "Coarse", never steady or falling.
- **Low:** low ([BAT-03](#bat-03-low-battery)) is judged whatever the history.
- **A reading of 0 (since 0.32.1; James, 18 December 2026):** is judged as every other reading is. A battery near its end sags to 0 under load and climbs back; it is empty only when its device stops reporting ([BAT-15](#bat-15-forecasts-are-kept-and-scored)). The range keeps starting at the end of the smoothed line, never under 0.

*Proof:* [`test_battery_ceiling.py`](../tests/test_battery_ceiling.py), [`test_battery_trend.py`](../tests/test_battery_trend.py).

### BAT-11 Falling

**A judged battery is falling when its orange line falls at least half a point a week at the faster of its two paces (since 0.32.0; James, 18 December 2026).**
- **The orange line:** the smoothed line the device page draws through the daily readings ([BAT-17](#bat-17-the-battery-on-the-device-page)): at each day, a straight line through the readings 15 days either side, the nearer weighing more, broken where more than four days went unheard. The newest unbroken stretch is read.
- **The two paces:** how far the line fell over its last 14 days and over its last 28 days, in points a week. The faster is used for every reading and every time left, so they err early.
- **No data is left out:** the line already smooths the rough days.
- **Before 0.32.0:** falling needed a week's average a point below the week before and a six-week straight line falling half a point a week.

*Proof:* [`test_battery_trend.py`](../tests/test_battery_trend.py).

### BAT-12 The Reading

**A judged battery's reading says every part that was found, together (since 0.32.0; James, 18 December 2026):**
- **Speeding up:** falling, and the 14-day pace is at least 1.5 times the 28-day pace. Stored as "accelerating".
- **Level:** judged, and not falling.
- **The threshold:** a battery at or under its threshold leads with "Below the threshold"; a low battery that has climbed back over it leads with "Crossed the threshold" ([BAT-03](#bat-03-low-battery)).
- **The words:** "Falling", "Falling, speeding up", "Level", "Below the threshold and falling", "Below the threshold, falling and speeding up", "Below the threshold but level". Battery Trends and the Daily Brief use them.
- **A wide, widening swing:** the bounce, the spread of the readings around the orange line over the last 14 days, is at least a fifth of the line's level and wider than the bounce eight weeks before. A battery near its end does this: it holds its charge at rest but sags each time the device is active.
- **The sentence on the device page:** the reading with its pace, the swing when it is wide and widening, and the time left. James's wording: "Battery charge is below the 10% threshold and falling, about 2.1 points a week and speeding up. Its readings swing about 3 points from average, up from about 1 point eight weeks ago. A battery near its end does this: it holds its charge at rest but sags each time the device is active. Expected empty in about 1 to 3 weeks." A steady battery reads "Battery charge is falling, about 1.2 points a week."
- **Before 0.32.0:** accelerating was a six-week curve that fitted clearly better than a straight line.

*Proof:* [`test_battery_trend.py`](../tests/test_battery_trend.py), [`test_battery_projection.py`](../tests/test_battery_projection.py).

### BAT-13 How Long a Battery Has Left

**A judged, falling battery is given a time left as a range, read from its orange line (since 0.32.0; James, 18 December 2026).**
- **Where it starts:** the end of the orange line, on the newest day heard, not today's reading. Today's reading can sit far above the line, or at 0% on a busy day. Today's reading still decides the target: a battery reading under the threshold runs to empty.
- **The far end:** the day the orange line reaches the target at the faster pace ([BAT-11](#bat-11-falling)).
- **The near end:** the day the line's low side reaches the target. The low side is the level only one reading in ten falls under, the line less 1.28 times the bounce ([BAT-12](#bat-12-the-reading)), and it widens as fast as the bounce has grown over the last four weeks. A battery that swings wildly gets an early near end.
- **Said from today:** both ends are counted from today, never under nothing, and held to three years.
- **Why:** the six-week straight line it replaced lagged a fall that had sped up, and its reshuffled range was wider than the time left itself: Door 2nd Bedroom read "about 3 to 14 weeks" at 6.5% with its readings at 0% on 9 of 11 days. The new range reads "about 1 to 3 weeks".
- **To the threshold:** the time left runs to the low threshold and reads "reaches 10% in about 3 to 5 weeks".
- **To empty:** a battery already under the threshold, or one that has been low and not yet replaced, runs to empty and reads "empty in about …". Empty is when the device stops reporting ([BAT-15](#bat-15-forecasts-are-kept-and-scored)).
- **Units:** each end is said in its own unit. A near end under 13 weeks is said in weeks, and so is a far end beside it that rounds to under four months.
- **The caution:** where a time left shows, Device Sentinel says many devices stop working before 0 percent.
- **A battery below its threshold (since 0.30.13; James, 28 November 2026; changed in 0.32.1):** Batteries With Problems' TIME LEFT reads "empty" once its device has been unavailable or frozen for two days or more, nothing while it has been unavailable for less, its "empty in" once it is measurably falling, a reading of 0 included, "learning" with under four weeks heard, and "not falling" otherwise. Before 0.32.1 it read "empty" at any reading of 0.

*Proof:* [`test_battery_projection.py`](../tests/test_battery_projection.py).

### BAT-14 Warnings

**There are two warning levels. Both are decided by the near end of the time left against Days Till Low Warning (7 to 30 days, default 30).**
- **Full warning:** a battery falling and speeding up whose near end is inside Days Till Low Warning, and which is not already low, gets an item on the Problem List, a phone push, the Daily Brief and the Battery: falling sensor. It reads "battery falling and speeding up, reaches 15% in about 2 weeks" (since 0.32.0). Its push says "<name> battery is falling and speeding up, …" when it starts and "<name> battery is no longer speeding up" when it ends.
- **Batteries to Watch:** a battery falling, not speeding up, inside Days Till Low Warning, and not already low, is listed under Batteries to Watch in the Daily Brief, and under Other Devices on Battery Trends with its time left. It gets no push and no Problem List item.
- **A low battery's item (since 0.32.0):** its description says the reading words after its level, and "Its readings swing widely." when the swing is wide and widening ([BAT-12](#bat-12-the-reading)).
- **Already low:** a battery already low is left out of both, since it has its own line.
- **One line:** a device both low and speeding up reads as one line, the level, when it crossed, the direction and then what to do: "battery 16%, crossed the threshold on Nov 24, falling and speeding up, empty in about 2 weeks, replace or recharge".
- **No time left:** where no time left can be given, the clause reads "battery falling and speeding up".
- **Voltage falling:** a coin cell whose voltage is falling is counted on the Battery: falling sensor too, with no push ([BAT-03](#bat-03-low-battery)). A battery speeding up is counted once, as speeding up.

*Proof:* [`test_battery_watch.py`](../tests/test_battery_watch.py), [`test_battery_report.py`](../tests/test_battery_report.py), [`test_battery_ceiling.py`](../tests/test_battery_ceiling.py), [`test_falling_surfaces.py`](../tests/test_falling_surfaces.py).

### BAT-15 Forecasts Are Kept and Scored

**At each midnight, each judged, falling battery with a time left ([BAT-13](#bat-13-how-long-a-battery-has-left)) gains one forecast row.** Nothing here changes a judgment.
- **What a row holds:** the day, its level, whether it was speeding up, the target and the range.
- **Not while the device is down (since 0.32.1):** no row is written for a device that is unavailable or frozen: it gave no reading, and may be the battery's end.
- **Taken as empty (since 0.32.1):** a device unavailable or frozen for two days or more has its battery taken as empty everywhere it is shown. Its device page says "Stopped reporting for two days or more, so the battery is taken as empty and no time left is offered.", with no range, no Future chart and no reading beyond "Below the threshold"; Batteries With Problems says "empty".
- **Scoring to the threshold:** when the battery reaches the threshold, its open rows are scored inside, earlier or later. A row whose far end passes first is later at once. A battery replaced first scores its rows replaced.
- **Scoring to empty (since 0.32.0; James, 18 December 2026):** a battery is empty only when its device stops reporting. A forecast to empty closes when the device has been unavailable or frozen for two days or more, or went silent that long before its battery was replaced, on the day it was last heard: earlier, inside or later. It also closes when the battery is replaced while the device still reports, on that day: every replacement ends that battery, at any level. A replacement before the near end counts as changed early; inside or after the range it is counted apart from a device that stopped. A reading of 0% closes nothing: it is a sag under load. A forecast to empty stays open past its far end until one of those comes, and Earlier Forecasts reads "Still working past the range."
- **The tally to empty:**

| How the battery ended | Before the near end | Inside the range | After the far end |
|---|---|---|---|
| Device stopped reporting | earlier | inside | later |
| Battery replaced | changed early (`replaced`) | `replaced_inside` | `replaced_later` |

- **Reopened once (0.32.0):** forecasts to empty that a 0% reading closed, on a battery still in use, go back to open at the first start, and out of the house's tally. On James's house, 25 rows closed on 12 December went back.
- **How many are kept:** each device keeps its newest 400 rows. The house tallies, one for the threshold and one for empty, never expire.
- **On screen:** Advanced shows the rows as Earlier Forecasts.

*Proof:* [`test_battery_forecasts.py`](../tests/test_battery_forecasts.py), [`test_battery_empty_forecasts.py`](../tests/test_battery_empty_forecasts.py).

### BAT-16 Kept for a Better Forecast Later

**These are shown or kept for a better forecast later, and nothing is judged on them:**
- **Lithium.** A battery whose type starts with CR is a 3 V lithium cell, the one name the dashboard, the settings and the wiki use since 0.30.13 (James, 28 November 2026), where they said "coin cell" and "lithium cell": CR123A and CR2 are cylinders, and a lithium AA or AAA is a 1.5 V lithium cell this does not cover. Its page says "This 3 V lithium cell holds its level near full..." while it is not falling, and Battery Trends says it once under Other Devices. The CELL column reads its type alone, "CR2032", where it read "CR2032, lithium".
- **Its model's pace.** A battery's page and Battery Trends row show the slowest and fastest weekly fall of the other devices of the same maker and model that have a weekly fall, as "Others of this model lose 0.8 to 1.6 points a week", when at least two qualify. A device with no weekly fall yet is left out, and so is one with no maker or model, or one that stands for none ([DEV-06](Rulebook__04_DEV_Device_Identity.md#dev-06-what-powers-a-device)), since 0.28.11.
- **Voltage, temperature and messages.** At each midnight, each battery device heard that day keeps its battery voltage, its own temperature and its message count, from its own entities only. Since 0.29.3 the day's lowest and highest voltage, read each moment the device is heard once its message is written, are kept too, in the day's row of [BAT-06](#bat-06-a-new-battery-is-detected), for How Much History to Keep. A voltage outside 0.5 to 15 volts is left out.
- **Temperature beside the voltage (since 0.30.7; James, 26 November 2026):** each day also keeps the device's own lowest and highest temperature, and its temperature at the moment of the day's lowest and highest voltage, None where it has none; a reading outside -100 to 150 °C is left out. Since 0.30.8 a coin cell's voltage is judged with it, and an AA or AAA pack's shown with it ([BAT-03](#bat-03-low-battery)); no trend reads voltage yet. A day begun before a temperature was read takes the temperature of the next moment heard at the same voltage. A day's row written before 0.30.7, without them, is still read. The rows are kept for the How Much History to Keep setting's days, and Advanced shows the newest day. A battery device whose voltage sensor is switched off is listed on the Battery Voltage Switched Off card (REC).

*Proof:* [`test_battery_lithium.py`](../tests/test_battery_lithium.py), [`test_battery_model_pace.py`](../tests/test_battery_model_pace.py), [`test_battery_evidence.py`](../tests/test_battery_evidence.py), [`test_battery_voltage_card.py`](../tests/test_battery_voltage_card.py), [`test_battery_day_ranges.py`](../tests/test_battery_day_ranges.py).

### BAT-17 The Battery on the Device Page

**The device page shows the five weekly averages with each week's loss, the reading, the time left and one sentence.**
- **The chart:** draws the daily line in blue and the last five weekly averages in orange. The weekly bars show at 30 and 14 days only. The six-week fitted line it drew on a falling battery is gone (since 0.32.0): the reading comes from the smoothed line.
- **At 90 days and longer (since 0.29.4):** the smoothed line Simple draws, thinner and in the text colour, over the daily line, with the usual bounce shaded around it: at each day, the 10th to the 90th percentile of the readings' distance from the smoothed line, fifteen days either side, weighted by distance as the line is. The legend names them "Smoothed" and "Usual bounce". A reading outside the band is a real dip or jump. The line and the band break across more than three days with no reading, so they never bridge days with no data. Each battery's history starts again when it goes in, found or entered on the device page, so they never run across a change. Since 0.29.5 a rise that was not counted as a new battery, a reading that came back after a dip, stays one line; before, any rise of 15 points from one day to the next broke it. The Future view and Simple's chart break their smoothed line the same way, and join it to where the fall starts only when the newest stretch reaches today: not across more than three days with no reading, nor up to a battery put in today. Today's slot is inside the chart whether or not a fall is drawn.
- **Line widths (since 0.29.4):** the daily line is 1.5 wide, the weekly bars 3 wide with square ends, the fitted line 1.3 wide. An outage on the device's path is shaded at least 1.5 wide and lighter, on the battery, signal and rhythm charts alike, so a month of restarts does not bar the chart.
- **Today (since 0.32.2; James, 18 December 2026):** every point of a battery chart is a day's highest reading, so today's point is today's highest so far, never the reading now. The history chart gains a slot at its right edge for today, dated today, with the daily line running on to today's high; the other charts on the page keep their days in the same places. Both charts say the day at the top right of the history chart, or beside today's line on the Future chart, as "today: high 6.5%, low 0%, now 0%", and say under the chart "Each point is the day's highest reading. Today's point is its highest so far." (the first sentence alone before the device is heard today). Today's high is the level the daily series will keep for the day ([BAT-05](#bat-05-one-reading-a-day)); its low is the day's range ([BAT-06](#bat-06-a-new-battery-is-detected)), never above the high. Both leave out the level carried in at midnight once the battery has reported something new (since 0.32.3, [BAT-05](#bat-05-one-reading-a-day)). Before 0.32.2 the Future chart drew the reading now as a solid dot ringed in white, "today 10%", and the history chart ended at yesterday.
- **Today beside every level (since 0.32.2):** wherever a battery's level shows on the dashboard (the device page's Battery card and its LEVEL column, Batteries With Problems, Other Devices, and By Model's LOWEST LEVEL), today's lowest and highest level so far are said under it, "today 0 to 6.5%", when they differ. The card's header reads "0% now, today 0 to 6.5%". Columns still sort by the reading now. The Problem List, phone alerts and the Daily Brief keep one figure.
- **Simple, and Advanced's Future range:** draw each kept day as light dots under a smoothed line, today's high as one more such dot, and today's three values in words beside today's line. Since 0.29.4 the scale runs from empty to the highest kept day, today's reading, the start of the fall or the low line, rounded up to the next 20%, rather than to 100% always. Where a range shows, the expected fall starts where the smoothed line ends, on the newest day heard (since 0.32.0; James, 18 December 2026), so the range never carries the day-to-day swing; otherwise the line runs to today's reading. The expected fall is two red lines that end where they reach the target, with the range shaded between and the day each reaches it under the axis. The low line shows only where the history or the range reaches it.
- **In Simple:** the expected fall is drawn only when the near end is inside Days Till Low Warning.
- **Future's limit:** the longer of half the days held and Days Till Low Warning.
- **Past the limit:** when the near end is past that limit, nothing is drawn and it reads "Reaches 10% after N days." or "Empty after N days.", with N the limit.
- **Otherwise:** the lines reach the far end's day, cut at twice the limit, and the words read "Expected to reach 10% in …".

*Proof:* [`tools/panel_checks/check_battery_weeks.js`](../tools/panel_checks/check_battery_weeks.js), `check_battery_chart.js`, `check_battery_future.js`, `check_battery_steps.js`, `check_battery_today.js`; [`tests/test_battery_today.py`](../tests/test_battery_today.py).

### BAT-18 Battery Trends

**Battery Trends reads the same weeks as the device page.**
- **The order (since 0.30.12; James, 28 November 2026):** the summary, the type picker, Devices by State of Charge, Batteries With Problems, how to read that table, By Model, then Other Devices.
- **Devices, not cells (since 0.32.0; James, 17 December 2026):** a count of devices says devices. The chart is "Devices by State of Charge" (it was "The Bank"), with "devices by state of charge" under it; By Model's columns are DEVICES and LOWEST LEVEL (they were CELLS and LOWEST CELL); the box is Other Devices. "Cell" stays where one cell is meant, such as a 3 V lithium cell.
- **Batteries With Problems:** every battery that crossed its threshold and is not yet replaced or recharged, falling and speeding up, or with its voltage falling ([BAT-03](#bat-03-low-battery)), each once, worst first in that order. Chips show all or one state, with their counts. Its columns are DEVICE, TYPE, STATE, LEVEL, VOLTAGE (with "new 3.0, spent 2.0" under a 3 V lithium cell's), CELL, 4 WEEKS, SINCE and TIME LEFT. STATE carries the reading words ([BAT-12](#bat-12-the-reading)), with "Its readings swing widely" under them when it applies (since 0.32.0); the chips are All, Crossed the Threshold, Speeding Up and Voltage Falling. A falling voltage reads "not yet predicted"; a battery below its threshold reads as [BAT-13](#bat-13-how-long-a-battery-has-left) says.
- **Crossed the threshold (since 0.30.16; James, 1 December 2026):** the state, its chip and the summary say "crossed the threshold", never "below the threshold", since a low battery stays low until it is replaced or recharged and a tired cell can read above the line ([BAT-03](#bat-03-low-battery)).
- **How to read this table:** James's paragraph under it says what crossed the threshold, voltage falling, falling and speeding up, falling, and a wide swing mean.
- **Other Devices:** every other battery, in a box across the page that opens shut, with a Show button: a battery falling, with its time left; one level; and one above three times its threshold, which reads "above 30%", its own type's figure ("not judged" before 0.30.13). TIME LEFT shows only when a row has one (since 0.30.13; James, 28 November 2026): a battery above its threshold and not falling needs none. The page no longer has its own Batteries to Watch or Falling sections.
- **By Model:** shows the points a week for each model. A device with no maker or model, or one that stands for none ([DEV-06](Rulebook__04_DEV_Device_Identity.md#dev-06-what-powers-a-device)), is a row of its own, not pooled with unrelated hardware (since 0.28.11), with a type chosen too. Its maker and model are followed by the device's name, so two such rows can be told apart in Simple, which leaves out WHICH ONE (since 0.29.3).
- **The summary:** splits the devices that report a battery level into parts that add up, each counted once in its worst state: crossed the threshold, voltage falling, falling and speeding up, falling, and level or not judged ("not yet judged" while learning). The clause on readings that are not a percentage is said only when there is one (since 0.30.13).
- **One count (since 0.30.13; James, 28 November 2026):** Devices by State of Charge, the type picker and By Model count every battery that reports a level, from its first day, so they agree with the summary and the two tables. Before, they left out a battery with under seven days of history: on a new install the summary said "32 cells report a level" over an empty Bank, "All types 0" and "0 models, 0 cells". With no model to show, By Model reads "No models yet".

*Proof:* [`test_dashboard_trends.py`](../tests/test_dashboard_trends.py), [`test_coin_cell_voltage_falling.py`](../tests/test_coin_cell_voltage_falling.py), [`tools/panel_checks/check_battery_weeks.js`](../tools/panel_checks/check_battery_weeks.js), `check_type_filters.js`.

### BAT-19 Battery Trends While Learning

**While no battery has four weeks heard, Battery Trends opens with a box saying when forecasts start (since 0.29.2).**
- **The box:** "Battery forecasts start on December 4", then "Device Sentinel needs four weeks of readings to tell a battery that is falling from one that only wobbles, and to forecast its time left. Until then each level is shown as it is read, and a battery at or under its type's threshold (10% for alkaline, 20% for lithium and other, 20% for rechargeable) is reported from the first day: 2 are now." ("1 is now", "none are now"), and a bar, "Day 7 of 28" and "21 days to go". The count is of batteries marked low, as the Problem List and the headline count them. The day counted is the most days any battery has been heard; the start is today plus the days still to go. A battery heard only every other day gets there too, more slowly.
- **The headline:** "54 batteries report a level: 2 at or under its type's threshold (10% for alkaline, 20% for lithium and other, 20% for rechargeable), 52 above it. 51 watched devices report no battery at all."
- **By Model:** a model whose batteries all have under four weeks heard reads "learning" for its rate.
- **It ends:** the box and the headline go once one battery has its four weeks, and with no battery reporting a level there is no box.

*Proof:* [`test_learning_screens.py`](../tests/test_learning_screens.py), [`tools/panel_checks/check_learning_screens.js`](../tools/panel_checks/check_learning_screens.js).

### BAT-20 Keep the Curve

**Since 0.30.1, each battery's weeks are kept for good, and a battery that ends leaves its curve.** Nothing reads them yet; they are the data a later forecast is built from.
- **A week's row:** the week's Monday, the day the battery went in, the middle level of its days, its lowest and highest (from the day ranges where kept), its lowest and highest voltage where the device reports one, the messages the device sent that week where its running count never fell, and its mean temperature where it reports one.
- **Kept for good:** in the history file, under a key of its own, never trimmed by How Much History to Keep; up to 520 weeks a device. The weeks still held day by day are worked out again at each midnight; an older week stays as written. A house that upgrades gets the weeks of the days it holds at its first start. A replacement taken back, or moved to another day, takes its weeks with it, and each week is kept once. A device gone from the house takes its weeks with it.
- **The curve:** when a battery's life row is written ([BAT-08](#bat-08-each-batterys-life-is-kept)), its weeks, the daily level, range and voltage of its last 42 days, its threshold then, the first day it read at or under it and at 0, the voltage on that day and on the last day heard, and how it ended: ran out (the device silent two days or more before the replacement) or replaced (still reporting, so stopped early).
- **Kept when good:** its kept readings reach back to three times its threshold, where a time left begins ([BAT-10](#bat-10-when-a-battery-is-judged)), and from the last week at or over that line to the last day the device was heard it has readings in at least four weeks out of five. Silent weeks between a battery running out and its replacement are its ending, not gaps (since 0.30.2). It is **full** when Device Sentinel also saw the battery go in (a replacement on record) and its whole life is covered the same way. A device keeps its newest kept curve, except that a full curve is not given up for one that is not full; a curve made again for the same replacement always replaces it. The house keeps up to 2,000. Cancel takes the curve its replacement made back.
- **In the download:** each battery's weeks and each kept curve, by device id, maker and model, never a name, and for each make and model: the number of curves and of full ones, the middle weeks lasted (full curves only), the middle weeks from three times the threshold to the threshold and to the end, and the middle level of each week counted back from the end, with how many curves reach it. The end is the last day the device was heard, since 0.30.3, so two batteries that died the same day line up however long each sat dead before its replacement.
- **An older release** reads the history file without them and drops them at its next save.

*Proof:* [`test_battery_curves.py`](../tests/test_battery_curves.py).
