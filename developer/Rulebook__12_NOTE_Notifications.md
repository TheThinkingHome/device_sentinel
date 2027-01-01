# Device Sentinel Rulebook: Notifications (NOTE)

*Version: rulebook, 31 December 2026, on Device Sentinel 0.33.14. Index and how the IDs work: [Main__Rulebook.md](Main__Rulebook.md).*

This section covers how Device Sentinel tells people and automations about the Problem List: phone pushes, the two priority tiers, quiet hours, the persistent card, the bus events, and the words they share with the Daily Brief. What reaches the Problem List, and when a change counts as new or as a recovery, is under [LIST](Rulebook__11_LIST_Problem_List.md). The Daily Brief itself, its targets and its email are under [BRIEF](Rulebook__13_BRIEF_Daily_Brief.md). The push for an upstream outage is under [UP](Rulebook__07_UP_Upstream_Outages.md). Repairs cards are under [REP](Rulebook__16_REP_Repairs.md).

### NOTE-01 One Record, Many Readers

**The incident record is the one source.** Each channel (push, card, Daily Brief, email) is a reader over it, and none works out its own truth.
- **One word per problem:** each problem has one word, the Daily Brief's. Each surface uses it in its own sentence shape, so an event is never described two ways. The Problem List and the brief's Now table lead with the reason instead, one short phrase for the worst of a device's problems ([LIST-15](Rulebook__11_LIST_Problem_List.md#list-15-the-reason-comes-first)).
- **Time:** an event sentence carries its time. A line about a device carries its state and no time.
- **The same time as the brief (since 0.31.5; James, 11 December 2026):** a fault's push says the moment its incident is dated from, which the Problem List and the Daily Brief say too: a device unavailable at 10:15 is pushed "At 10:15 AM" though the push goes minutes later, after the three-minute check and its own wait. When the device went matters more than when it reached the list. A problem that began on an earlier day says its day, "At Dec 9, 3:12 PM". An outage's return push says its time with no day when it was today, as the other pushes do; the brief keeps the day. Before, the push said when the problem reached the list (Hall Motion: "At 10:25 AM", the brief 10:15).

*Proof:* [`test_notifications.py`](../tests/test_notifications.py), [`test_problem_words.py`](../tests/test_problem_words.py), [`test_push_dated_as_the_brief.py`](../tests/test_push_dated_as_the_brief.py).

### NOTE-02 Two Priority Tiers

**High-priority targets receive each live push as problems appear and clear, at any hour, Quiet Hours included. Normal-priority targets receive each live push except during Quiet Hours.**
- **The difference:** the tiers differ in Quiet Hours, not in urgency or content.
- **The Daily Brief:** goes to neither tier. It goes only to Send the Full Brief To (see [BRIEF](Rulebook__13_BRIEF_Daily_Brief.md)).
- **Not the persistent notification (since 0.28.11):** it is not offered in High-Priority Targets or Normal-Priority Targets, where it reached nobody: a push goes to notify actions, and the card has its own switch ([NOTE-11](#note-11-the-persistent-card)). Home Assistant's `notify.persistent_notification`, which posts to the same place, and any `persistent_notification` action are refused the same way. One saved before still gets its pushes, with each name escaped, since that place shows Markdown. Typed in, it is refused on Submit with "Alerts are not sent to the persistent notification; turn on Create a Persistent Notification below instead.", and nothing is saved. One already saved still shows, so it can be taken out.
- **A typed email address (since 0.28.10):** a value holding "@" in either list is refused on Submit, with "High-Priority Targets and Normal-Priority Targets need a notify action, such as your phone's Companion app, not an email address." above the section, and nothing is saved. A notify action's name cannot hold "@", so nothing that works is refused. Each alert to an address would be lost, as the brief was ([BRIEF-11](Rulebook__13_BRIEF_Daily_Brief.md)).
- **Actions that refuse extra data (since 0.28.12):** a push carries data for the Companion app and the brief carries its page for mail. Signal Messenger, Slack and others refuse a message with data they do not know, so the person got nothing. Such a message is sent again once without it.
- **Each kind of action gets what it can use (since 0.28.12):** the Companion app gets its data, without the brief's HTML page. A group of phones only is sent as a phone is, so its pushes keep their tag and stay silent on a recovery, and a group of Telegram chats only as Telegram is. Any other notify group gets the message with no data, because a group hides a member's refusal and the person would get nothing. Telegram gets the message as plain text, so a device name holding "_" or "*" does not break it, and cut to fit Telegram's length limit. The storage-restore notice is fitted the same way.
- **Notify entities (since 0.29.7):** Home Assistant moves notify targets to entities, and a Telegram chat under the Telegram bot integration is now only an entity. Each notify entity whose integration has no old-style action for it is offered in both lists and in Send the Full Brief To, labelled by integration and name, such as "Telegram: ottpossum (notify.ottpossum)", and saved as `entity:notify.ottpossum`. Not offered: an SMTP recipient, which has its own entry ([BRIEF-11](Rulebook__13_BRIEF_Daily_Brief.md)); the Companion app's entity, since the phone keeps its own action; an entity whose old-style action of the same name exists; and a disabled one. A Telegram chat is sent through telegram_bot.send_message, as plain text, cut to Telegram's length and silent on a recovery, as a Telegram action is. Any other notify entity is sent through notify.send_message, which takes a title and message only. A chat typed into a list as `notify.ottpossum`, which names no action, is taken as its entity and sent to the same way. One saved whose entity has gone keeps its place on the screen, and the card A Device Sentinel Notification Target No Longer Exists names it ([REP-02](Rulebook__16_REP_Repairs.md#rep-02-the-cards)), as it names a removed action.
- **One saved before (since 0.28.12):** a persistent notification saved in either list before 0.28.11 does not stop the rest of the screen being saved; only a new one is refused.
- **A target saved as one piece of text (since 0.30.15):** as a hand-edited file can hold, it is put right at the start, as every setting is ([STOR-25](Rulebook__18_STOR_Storage.md#stor-25-settings-put-right-at-each-start)), so it is one target, never one per letter, in both tiers and on the Notifications screen. Read letter by letter, every push went to "n", "o", "t" and none arrived.

*Proof:* [`test_priority_targets.py`](../tests/test_priority_targets.py), [`test_settings_screen_text.py`](../tests/test_settings_screen_text.py), [`test_notifications.py`](../tests/test_notifications.py), [`test_settings.py`](../tests/test_settings.py), [`test_notify_platform_data.py`](../tests/test_notify_platform_data.py), [`test_notify_fitted.py`](../tests/test_notify_fitted.py), [`test_notify_group_of_phones.py`](../tests/test_notify_group_of_phones.py), [`test_restore_notice_telegram.py`](../tests/test_restore_notice_telegram.py), [`test_notify_entities.py`](../tests/test_notify_entities.py).

### NOTE-03 One Push Per Family

**A live push belongs to one of three families, titled Device, Battery and Signal. Each family's push replaces its own last message on the phone rather than stacking.**
- **What a push says:** the line that just happened, then "Summary:" and the family's current, unacknowledged state, so the newest push always says what is true.
- **Recoveries:** a recovery sends its family's push again, so a summary never claims a problem that has cleared.
- **Several changes at once:** several changes in one family at once make one push. Where each is a device that did the same thing, the push says it of them all (since 0.32.10; James, 24 December 2026): "At 1:12 PM, 12 devices recovered: A, B, C and 9 more." Before, it named the last of them. Otherwise its line is the last change. A fault is told before a recovery that comes with it, since a recovery is silent ([NOTE-04](#note-04-a-fault-sounds-a-recovery-is-silent)).
- **One end is not pushed:** several devices with short drop-outs, whose row leaves with no alert ([SIG-29](Rulebook__10_SIG_Signal.md#sig-29-several-devices-with-short-drop-outs-at-once)).
- **Startup grace:** nothing is pushed inside the startup grace.

*Proof:* [`test_notifications.py`](../tests/test_notifications.py), [`test_todo.py`](../tests/test_todo.py).

### NOTE-04 A Fault Sounds, a Recovery Is Silent

**A fault plays the phone's own notification sound, never a forced one. A recovery, and a later message about an outage already announced, is sent silently, on Android and Apple alike.**
- **Telegram (since 0.28.12):** a recovery sent to Telegram is sent with Telegram's own silent setting, so it plays no sound there either.

*Proof:* [`test_notifications.py`](../tests/test_notifications.py), [`test_upstream_reporting.py`](../tests/test_upstream_reporting.py), [`test_notify_fitted.py`](../tests/test_notify_fitted.py).

### NOTE-05 A Push Names Three Devices

**A push's summary names the three worst devices, worst first and then most recent, and counts the rest ("and 4 more devices").**
- **Outages:** an outage's count of devices gone quiet is never cut.
- **The persistent card:** names three devices on each line in the same way, and ends with its link to the Problem List.
- **Everywhere else:** the Problem List, the Daily Brief and the dashboard name each device, and In Short is never cut (see [BRIEF](Rulebook__13_BRIEF_Daily_Brief.md)).

*Proof:* [`test_escalation_and_limits.py`](../tests/test_escalation_and_limits.py), [`test_upstream_reporting.py`](../tests/test_upstream_reporting.py).

### NOTE-06 A Fault Waits Its Device's Share

**A fault waits a share of its device's own learned reporting gap, 30 percent, before it is pushed.** So a device that reports within seconds waits briefly, and one that reports a few times a day waits far longer.
- **Healing inside the wait:** a problem that heals inside the wait is never pushed, and its recovery sends nothing either. Its stored alert goes with it (since 0.32.10), so a restart cannot bring it back with the old time.
- **No minimum:** there is no minimum under the share.
- **Nothing learned yet:** a device with nothing learned yet pushes at once.
- **Only the push waits:** the Problem List, the card and the brief show the problem straight away.

*Proof:* [`test_notifications.py`](../tests/test_notifications.py), [`test_settings.py`](../tests/test_settings.py).

### NOTE-07 Quiet Hours

**Quiet Hours are off until a person turns them on, and run from 22:00 to 08:00 by default.**
- **The screen reads:** "During these hours, Normal-Priority Targets are sent nothing and High-Priority Targets are still sent all alerts. The Daily Brief reports what happened."
- **Storage notice:** the one-time notice that a storage file could not be read and was replaced from the last-good copy follows the same rules as a push (see [STOR](Rulebook__18_STOR_Storage.md)).
- **Dropped, not saved:** a push to a normal-priority target that falls inside Quiet Hours is dropped, never kept for later.
- **Only those pushes:** Quiet Hours stop pushes to normal-priority targets and nothing else. The persistent card, the Daily Brief and the bus events go on as usual.
- **When they end:** nothing runs. The Problem List, the card and the Daily Brief carry the night.
- **The first and last second:** the start second is quiet and the end second is not, for hours inside one day and for hours that run past midnight. A start and end that are the same are never quiet.

*Proof:* [`test_notifications.py`](../tests/test_notifications.py), [`test_priority_targets.py`](../tests/test_priority_targets.py), [`test_quiet_hours.py`](../tests/test_quiet_hours.py).

### NOTE-08 Acknowledgment Silences People

**An acknowledged device is left out of each push summary, the persistent card and the Daily Brief, standing state and history alike, with no mark.**
- **Repeat Offenders:** the brief's Repeat Offenders keeps it, since that is a seven-day pattern (see [BRIEF](Rulebook__13_BRIEF_Daily_Brief.md)).
- **On the phone:** a ticked item is silent until the device's last problem clears. A kind joining it, a kind leaving it, or its getting worse sends no push.
- **When it clears:** its last problem clearing is news. The item is deleted and the recovery is pushed, and a later fault is a new one.
- **Automations:** the bus still hears each change (see [NOTE-12](#note-12-the-bus-events)), so automations keep working.
- **Where it still shows:** Device Telemetry, the classification file, the episode record and the diagnostics download. These are for checking rather than telling.

*Proof:* [`test_notifications.py`](../tests/test_notifications.py), [`test_falling_surfaces.py`](../tests/test_falling_surfaces.py), [`test_todo.py`](../tests/test_todo.py).

### NOTE-09 Acknowledge From the Phone

**Retired.** A push carries no Acknowledge action: one push covers a whole family of problems, so there is no single device for it to act on. An item is acknowledged by ticking it on the Problem List ([LIST-03](Rulebook__11_LIST_Problem_List.md#list-03-acknowledgment)).

### NOTE-10 The Same Words Everywhere

**A device reads the same on the card, the push, the Daily Brief and the Problem List, in the Daily Brief's word for each problem.**
- **The words:** a frozen device "stopped reporting", an unavailable one "became unavailable" (a hub "went down"), a device that never spoke "never reported", a railed signal "signal railed", never "low". The internal kind word is never used.
- **Low battery:** reads as the brief words it, "battery dropped to its <T>% threshold on <date>. It reads <N>% now." (see [BAT-03](Rulebook__09_BAT_Battery.md#bat-03-low-battery)).
- **A device that goes silent with its battery low (since 0.33.0; James, 27 December 2026):** the alert adds the level and what to check, "At 5:29 PM, Remote stopped reporting. Its battery was at 7%: check and replace 2× AAA." ([LIST-15](Rulebook__11_LIST_Problem_List.md#list-15-the-reason-comes-first)). Several devices told in one line leave it out.
- **Fault lines:** a fault line is written as a sentence, "At 5:29 pm, Door 2nd Bedroom battery is running down, empty in about 2 weeks".
- **Recoveries:** a recovery names what lifted, "battery replaced or recharged" (since 0.30.16; "battery is no longer low" before, when a cell back above the line ended it) or "battery is no longer running down".
- **New kinds:** a new kind is not sent until each table that words a push, and each line of the card, knows it.
- **Battery devices:** no push and no Problem List item adds a line that the device is a battery device.

*Proof:* [`test_notifications.py`](../tests/test_notifications.py), [`test_problem_words.py`](../tests/test_problem_words.py), [`test_recovery_wording.py`](../tests/test_recovery_wording.py), [`test_falling_surfaces.py`](../tests/test_falling_surfaces.py).

### NOTE-11 The Persistent Card

**The persistent card shows the house's current trouble, one line each for Device, Battery and Signal, and reads "All devices reporting." when nothing is wrong.**
- **Only acknowledged problems left (since 0.30.11; James, 27 November 2026):** acknowledged items are not named on the card, and when they are all that is left it reads "No new problems. N acknowledged on the Problem List." with the link below, never "All devices reporting." while the Problem List holds anything.
- **The link:** a card that lists anything ends with a link, Open the Daily Brief (since 0.30.7; Open the Problem List before), to the dashboard's own address, where the Problem List heads the Daily Brief tab ([DASH-02](Rulebook__14_DASH_Dashboard.md)); the dashboard scrolls to the Problem List once. Since 0.28.10 the link asks for today once (`?open=today`), so it opens today's list even when the tab is showing an earlier day; the dashboard takes the marker off the address. "All devices reporting." and the pushes carry none.
- **Updates:** the card is rewritten only when its words change, and is never held back by Quiet Hours.
- **On or off:** a new install starts with it off. An install from before 0.22.5 that never saved the setting keeps it on, and a saved setting is never touched. Turning it off removes the card.

*Proof:* [`test_notifications.py`](../tests/test_notifications.py), [`test_notification_card_acknowledged.py`](../tests/test_notification_card_acknowledged.py), [`test_persistent_default.py`](../tests/test_persistent_default.py), `check_problem_list.js`.

### NOTE-12 The Bus Events

**Device Sentinel puts eight events on the Home Assistant bus, six at the edge of the Problem List, one when a Daily Brief is sent, and one for each measured command:**
- **`device_sentinel_fault`** when a device's line is added, gains a family it did not have, or carries a battery running down that crosses into low. It fires once per device, with its kinds worst first, "renewed" when an unticked item comes back, and the battery level and battery type or the signal value when a kind needs them.
- **`device_sentinel_recovered`** when the worst kind on a line clears, with how long it lasted and what ended it. The next kind fires in turn when it clears. A device that has stopped reporting recovers only when it reports again: frozen giving way to unavailable, or unavailable to frozen, while it stays silent fires no recovery. The event means the worst thing is no longer wrong, not that the device is well.
- **`device_sentinel_acknowledged`** when a person ticks the item. Unticking has no event of its own; the fault fires again, renewed.
- **`device_sentinel_withdrawn`** when a line leaves without a recovery, with its kinds and the reason: set_aside, muted, removed, or gap_grew, a frozen device whose wait grew past its silence (since 0.30.12; [FRZ-26](Rulebook__05_FRZ_Freeze.md#frz-26-a-wait-that-grows-past-a-silence)).
- **`device_sentinel_upstream_down` and `device_sentinel_upstream_restored`** for an outage (see [UP](Rulebook__07_UP_Upstream_Outages.md)), since 0.33.1 the internet's too, which names no devices. Since 0.31.11 both carry `device_ids`, the watched devices the outage covers by registry id, the ones `devices` counts, sorted (James, 15 December 2026, for Latency Sentinel): a device behind an outage gets no event of its own ([UP-05](Rulebook__07_UP_Upstream_Outages.md)). The restored names the devices its down named; one owed after a restart names the devices the outage covers as that run sees them.
- **`device_sentinel_brief_sent`** (since 0.30.2) when a Daily Brief is sent, on its schedule or from the dashboard's menu ([BRIEF-18](Rulebook__13_BRIEF_Daily_Brief.md#brief-18-send-brief-from-the-dashboard)), with `on_demand`, `from` and `to` (the hours it covers), `targets` and `sent`. Never the brief's text.
- **`device_sentinel_response`** (since 0.31.6) when a measured command to an entity ends, with its times and outcome ([SIG-26](Rulebook__10_SIG_Signal.md#sig-26-the-response-event)). It is a measurement, so it is sent inside the startup grace too.

**Quiet Hours never hold an event.** Nothing fires inside the startup grace, except a withdrawal, a restore owed to an outage announced before the restart, a brief sent, and a response. A device that really reports inside the grace leaves the Problem List at once, and its recovery event is held and fired when the grace closes (see [WATCH-10](Rulebook__02_WATCH_What_Is_Watched.md#watch-10-the-startup-grace)).

*Proof:* [`test_todo.py`](../tests/test_todo.py), [`test_set_aside_silent.py`](../tests/test_set_aside_silent.py), [`test_upstream_reporting.py`](../tests/test_upstream_reporting.py), [`test_events_hostile.py`](../tests/test_events_hostile.py), [`test_upstream_device_ids.py`](../tests/test_upstream_device_ids.py).

### NOTE-13 A Message Says Where the Device Is

**Since 0.29.4, every phone and persistent notification names a device with its area in brackets: "TIMMERFLOTTE temp/hmd sensor (Kitchen) 15%".**
- **Why:** Home Assistant 2026.11 asks people to name each device for what it is and lets the area tell devices of one name apart, so three sensors of one name in three rooms read apart only with their rooms.
- **Not added:** for a device with no area, and where the name already says where it is: it ends in a bracket, "Soil Moisture (Monstera)", or holds the area's name as whole words, "Kitchen light" in the Kitchen, as names were written before Home Assistant had areas. "Garden plug" in the Den still gets "(Den)". Since 0.29.5 an area with no letter in it, such as "1", is always added, since a number in a name says nothing of where: "Socket 1" in area "1" reads "Socket 1 (1)".
- **Where:** the push's line and the persistent card's summary, for every family. The Daily Brief keeps its own square brackets ([BRIEF-13](Rulebook__13_BRIEF_Daily_Brief.md#brief-13-links-in-the-brief)).

*Proof:* [`test_notification_area.py`](../tests/test_notification_area.py).

### NOTE-14 House Name

**Since 0.31.9, House Name, first on the Notifications and Daily Brief screen, names a house's alerts and its Daily Brief, so a person who runs more than one Home Assistant can tell them apart (James, 14 December 2026).** Left alone it reads "Device Sentinel", and nothing changes.
- **Where:** a push's title, "<House Name>: <family>"; the upstream push's, "<House Name>: upstream"; the persistent card's title; the Daily Brief's title, heading and page title, "<House Name> Daily Brief", and the brief sent on demand, "<House Name> Daily Brief, Last 24 Hours (…)".
- **Kept tidy:** one line, spaces closed up, at most 40 characters; an empty name reads "Device Sentinel". In the brief's heading, characters its page would read as layout are escaped, as a device's name is.
- **Help:** "The name your alerts and Daily Brief use. Change it if you run more than one Home Assistant."

*Proof:* [`test_house_name.py`](../tests/test_house_name.py).

### NOTE-15 One Alert for Several Devices of One Integration

**Since 0.32.10, when three or more devices of one integration become unavailable within three minutes of each other, the phone gets one alert for them all (James, 24 December 2026).**
- **Why:** an integration can lose its cloud or its hub while Home Assistant keeps it loaded, so no outage is seen ([UP-03](Rulebook__07_UP_Upstream_Outages.md#up-03-how-a-bridge-or-integration-is-seen-to-fail)) and each device is a problem of its own. In four of six houses 3 to 20 devices went this way, each with an alert.
- **The words:** "At 9:14 PM, 7 of 11 TP-Link devices became unavailable together: A, B, C and 4 more. Look for one cause, such as a hub, a router or a cloud service.", or "all 5 TP-Link devices". The time is when the first of them went.
- **When:** as the first of their alerts comes due ([NOTE-06](#note-06-a-fault-waits-its-devices-share)), and it counts the devices on the Problem List, so each device it counts is told back when it recovers. The alerts of the others are not sent. Fewer than three are told one by one, as before. No device is told twice: where one or more were told a moment before, the alert counts the others, "4 more TP-Link devices became unavailable: A, B, C and 1 more." One left over is told by itself.
- **Most of the integration's devices (since 0.33.14):** three or more that are at least 80% of those that were up are an outage of the integration, one problem and one alert, under [UP-23](Rulebook__07_UP_Upstream_Outages.md#up-23-an-integration-that-loses-its-devices-while-loaded). This rule is for the rest: a few of many.
- **Which integration:** as the dashboard names it, so Zigbee2MQTT's devices are apart from MQTT's other devices.
- **Not counted:** a device muted for unavailable or for everything, one whose item is ticked, and one a broker, bridge, network, integration or hub outage claims, which is told as that outage.
- **Only the phone:** the Problem List, the Daily Brief and the bus events keep each device, so automations are not affected.
- **Coming back:** a recovery is told as any other, several at once in one push ([NOTE-03](#note-03-one-push-per-family)). A device's next outage is told as usual.

*Proof:* [`test_several_devices_one_alert.py`](../tests/test_several_devices_one_alert.py).
