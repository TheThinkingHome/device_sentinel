# Device Sentinel Rulebook: Stacks (STACK)

*Version: rulebook, 30 December 2026, on Device Sentinel 0.33.12. Index and how the IDs work: [Main__Rulebook.md](Main__Rulebook.md).*

What Device Sentinel knows about each radio stack and hub a house runs, and what it reads from each: Zigbee2MQTT, ZHA, Z-Wave, Matter and Thread, Lutron Caséta hubs, ESPHome, Lightwave and Tado. This section also covers when an integration's private state may be read, Extended Diagnostics and its probe file, and what Device Sentinel never sends to a stack. A stack going down and coming back is under [UP](Rulebook__07_UP_Upstream_Outages.md). Frozen and unavailable in general are under [FRZ](Rulebook__05_FRZ_Freeze.md) and UNAV. Mutes, including a hub's, are under [MUTE](Rulebook__03_MUTE_Muting_and_Exclusion.md).

### STACK-01 Which Stacks a House Runs

**Device Sentinel finds which stacks a house runs from its own device registry, never by asking.**
- **How each is found:** ZHA, Z-Wave and Matter by their integration's domain. Zigbee2MQTT by its bridge device, never by the mqtt domain it shares.
- **When:** it is worked out again at each registry rebuild and never saved, so adding or removing a stack needs nothing.
- **One file per stack:** each stack's knowledge lives in a file of its own, so adding a stack touches that file and one line.

*Proof:* [`test_stacks.py`](../tests/test_stacks.py).

### STACK-02 Hardware the Author Does Not Own

**A stack is supported only once it can be tested.** That means on the author's own hardware, or marked experimental when it is built from a tester's recorded data and simulated in the test container, with its Home Assistant integration installed and its hardware faked.
- **Order:** stacks are added one per release, in the order of how complete the data in hand is.
- **Wiki page:** each stack still being built for has a wiki page saying what is known, what is not, the exact commands to run (each run on the reference house first), and the questions whose answers decide the design.
- **Asking for data:** captures that name no device are asked for in a public issue. A full diagnostics download is asked for privately, with the page saying what is inside.
- **One-question tools:** a tool built to answer one question from inside Home Assistant is its own throwaway integration, never shipped inside a feature, and it changes nothing. It summarises bursts, names only the device it means, watches the config entry and never writes from the event loop.

*Proof:* none; this rule is a procedure, checked when a stack is added.

### STACK-03 Zigbee2MQTT

**Device Sentinel reads each Zigbee2MQTT bridge from its own retained topics, under the base topic that bridge publishes on, never its display name (since 0.30.9; contributed by Reifircax).**
- **One bridge on the default topic:** the bridge on `zigbee2mqtt` keeps the scope, Bridge sensor and saved outages older releases gave it, so a house with one bridge there sees no change. Until a bridge's topic is known, Device Sentinel reads the default topic, as before. When every bridge is found on a topic of its own and nothing has ever been heard on `zigbee2mqtt`, Device Sentinel stops reading the default topic and shows no card for it (since 0.30.10; contributed by Reifircax).
- **Several bridges:** any other bridge is named by its own registry device, so adding, removing or renaming a bridge changes no other bridge's sensor. Each has its own state, pairing window and outage. A house with one bridge reads it for every Zigbee2MQTT device, as before; with several, a device belongs to the bridge it sits under in the registry, or the one whose device list holds its address, and a device two bridges claim gets no opinion.
- **Pairing deadline (since 0.30.10; contributed by Reifircax):** a retained open flag with an expired deadline does not open a window. A window already heard closes at its deadline even if the closing message is missed.
- **Finding the topic (James, 27 November 2026):** every bridge publishes a retained bridge/info message under its base topic that names its coordinator's address, and Zigbee2MQTT names its bridge device "zigbee2mqtt_bridge_" and that address, which a rename does not change. Device Sentinel listens for bridge/info one to four levels deep, through MQTT's own subscribe, and matches the two. A message that names no coordinator is ignored, and an address two topics claim gives no topic. A bridge whose topic is not found, deeper than four levels for one, gets no reader of its own rather than a guessed one; a bridge already read keeps its reader while its topic is briefly not known.
- **MQTT is optional:** MQTT is a soft dependency, so a house without it still loads. The reader asks whether MQTT is loaded before it waits for it.
- **Bridge sensor:** each Zigbee2MQTT bridge and ZHA gets a Bridge sensor that reads running, binding, down or unknown. A bridge found after startup gets its sensor then. It is switched on at install, since it exists only where its stack was found (see [CFG](Rulebook__17_CFG_Settings.md)). Z-Wave and Matter are detected but have no reader and no Bridge sensor. Detection works whether or not the sensor is on.
- **Availability setting:** the sensor shows whether Zigbee2MQTT's availability setting is on, and Device Sentinel never changes it. Where it is off, a line on the Recommendations tab says what turning it on gives.
- **Zigbee2MQTT's own view:** it confirms or doubts a freeze verdict and never decides one. It is matched through the bridge's device list, never by name. A topic with no device in that list answers nothing. An online reading never lifts a verdict.
- **Timeout shown with it:** the timeout for the device's power class, read from the bridge, goes with the reading wherever it is shown, on the Problem List item and in the Daily Brief, never on the phone.

*Proof:* [`test_multiple_z2m_bridges.py`](../tests/test_multiple_z2m_bridges.py), [`test_z2m_topic_search.py`](../tests/test_z2m_topic_search.py), [`test_bridge_pairing.py`](../tests/test_bridge_pairing.py), [`test_maintenance.py`](../tests/test_maintenance.py), [`test_reachability.py`](../tests/test_reachability.py), [`test_recommendations.py`](../tests/test_recommendations.py), [`test_manifest_dependencies.py`](../tests/test_manifest_dependencies.py).

### STACK-04 ZHA

**For a ZHA device, Device Sentinel reads the time ZHA last heard it, which ZHA sets from each radio message (under [STACK-08](#stack-08-reading-an-integrations-private-state)).**
- **What it decides:** one thing. A value handed back after a ZHA restart or reload is the device speaking only if ZHA has heard the device since its last report. It does not date contact or start a new device's clock.
- **On the device page:** in Advanced, the Last seen sensor row names it: "ZHA's own", "when ZHA last heard it, used to tell it's alive". Simple shows that row only when the sensor is switched off.
- **Other stacks:** Zigbee2MQTT and Z-Wave JS devices have their own Last Seen entities. Once switched on, those also date contact and start a new device's clock.
- **Coordinator:** ZHA's coordinator is watched as an upstream through its config entry (see [UP](Rulebook__07_UP_Upstream_Outages.md)).
- **ZHA's own view, since 0.28.5:** beside a verdict, as Zigbee2MQTT's is (under [STACK-03](#stack-03-zigbee2mqtt)), Device Sentinel tells what ZHA itself holds for the device: whether it is available, the date and time its radio last heard it, and how long ZHA waits before marking it unavailable. The wait is ZHA's setting for the device's power, 6 hours for a battery device and 2 hours for a mains one unless ZHA's settings change them. "ZHA reads it as available and last heard from it on December 28, 2026 at 15:04. ZHA waits 6 hours of silence from a battery device before it marks it unavailable." The time is never said as an age: until 0.33.4 it was, the words changed each minute, and both files were written each minute ([STOR-02](Rulebook__18_STOR_Storage.md#stor-02-when-the-files-are-written)). It confirms or doubts a verdict and never decides one. Read from ZHA's own objects (under [STACK-08](#stack-08-reading-an-integrations-private-state)); anything not where it is expected is no opinion, and the sentence is left out.

*Proof:* [`test_zha_last_seen.py`](../tests/test_zha_last_seen.py), [`test_zha_reader.py`](../tests/test_zha_reader.py), [`test_zha_availability_view.py`](../tests/test_zha_availability_view.py).

### STACK-05 Z-Wave

**For each watched Z-Wave device, Device Sentinel reads its Z-Wave status sensor.**
- **Dead:** "dead" makes the device unavailable, dated from the change and kept through a restart or a reload. Values written while it reads dead are not the device speaking.
- **Back from dead:** "alive" or "awake" after dead is the device heard and counts as contact, a restart included, since Z-Wave JS marks a node alive only when it answers.
- **Otherwise:** the status is never a report. It stamps no clock and teaches no rhythm. A device whose status sensor is its only enabled entity is judged by the clock while the node reads up.
- **The backstop:** Z-Wave marks a node dead only when a command to it fails, so for a device nobody tries to reach, the freeze window stays the backstop.
- **On the device page:** a Z-Wave status row sits under Last seen sensor. It reads alive, asleep, awake, dead or "not known yet", or "switched off" with a Turn it on button. Simple shows it only when the node is dead or its sensor is switched off.
- **Sensor switched off:** a device whose status sensor is switched off is listed on the Z-Wave Status Switched Off card (REC). Switching the status sensor off while the node reads dead can be read as the device recovering.

*Proof:* [`test_zwave_dead_node.py`](../tests/test_zwave_dead_node.py), [`test_dead_node_recovery.py`](../tests/test_dead_node_recovery.py), [`test_dead_node_outage_dates.py`](../tests/test_dead_node_outage_dates.py), [`tools/panel_checks/check_node_status.js`](../tools/panel_checks/check_node_status.js).

### STACK-06 Matter and Thread

**There is no Matter device reader.**
- **Spared types:** a Matter device not on a bridge whose type reports only on use (Appliance, Button, Cover, Fan, Light, Lock, Matter Bridge, Plug, Siren, Switch, Vacuum or Valve) is never newly judged frozen while any of its entities reads available, whatever powers it.
- **Not spared:** a sensor, and any other type, keeps the freeze rule. So does a device that measures something, unless its owner set the type.
- **Standing verdicts:** a frozen verdict already standing stays until the device reports, and unavailable is judged as before.
- **What the person sees:** while a device is spared, its page reads "Not called frozen while Home Assistant shows it available." and the Slow Reporting Devices card leaves it off.
- **Each message is the device heard (since 0.30.17; James, 1 December 2026, 19:07):** each message Home Assistant's Matter client receives from a device paired straight to Home Assistant, a value or an event such as a press, counts as the device being heard, as a Last Seen entity moving does ([STACK-04](#stack-04-zha)). Its rhythm is learned from those times, it is judged frozen by the same rule as every other device, and a frozen verdict ends when it speaks. No special wait, floor or learning period. A whole-node update from the server, also sent when it marks a device away, is never contact. A message does not end an unavailable verdict: Home Assistant showing the device available again does, or the next minute would raise it again. The time is the device's last report, kept with its record, so a restart loses nothing, and the startup grace covers Matter reconnecting. The listening runs whether or not Matter is studied. A device that sends nothing is judged by its entities, as before; a device behind a Matter hub has no node of its own and is left as it was until a tester's hub results are in. Why: on a tester's house, two buttons, a scroll wheel, a smart button and a smoke detector were heard 3 to 20 times in 31 hours while their entities had not changed in 7.5 days; their longest silence fell from about 180 hours to 18 to 24. The two devices taken down sent nothing between their removal and Home Assistant marking them unavailable, so they are reported at the same times as before.
- **The standard wait (James, 1 December 2026, 19:00):** Device Sentinel's 3½-minute wait for unavailable stays for Matter. Home Assistant's Matter server already waits 4 to 14 minutes before it marks a device unavailable.
- **Running (since 0.30.16; James, 1 December 2026):** the Networks tab and Matter's page read "Running" while the Matter integration is loaded, as every network that is up does. Home Assistant does not set Matter up while the Matter server cannot be reached, and reloads it when the connection is lost, so loaded means connected. Before, it read "Integration loaded".
- **Next:** the upstream to build next is the Thread network: one problem when each border router carrying it is gone, from measured timings.
- **The Thread role and contact (since 0.30.7):** each Matter device's Thread role is shown, never judged ([STACK-18](#stack-18-the-thread-role)), and Extended Diagnostics records Device Sentinel's own contact clock for each Matter device ([STACK-19](#stack-19-matter-in-extended-diagnostics)). A Matter goal of the 0.30 line (James, 26 November 2026): what the two show on real houses decides whether a router that others route through, or a sleepy sensor that checks in, is spared later.

*Proof:* [`test_matter_awake.py`](../tests/test_matter_awake.py), [`test_matter_heard.py`](../tests/test_matter_heard.py), [`test_networks_tab.py`](../tests/test_networks_tab.py), [`tools/panel_checks/check_device_page_text.js`](../tools/panel_checks/check_device_page_text.js).

### STACK-07 ESPHome

**An ESPHome device that does not deep-sleep is never newly judged frozen while Home Assistant's connection to it is up, whatever its entities read ([FRZ-07](Rulebook__05_FRZ_Freeze.md#frz-07-a-device-is-frozen)).**
- **What it reads:** ESPHome's own deep-sleep and connection flags (under [STACK-08](#stack-08-reading-an-integrations-private-state)).
- **Connection down:** a device that does not deep-sleep and whose connection is down is unavailable within a few minutes, whatever its Status sensor shows. A frozen verdict standing moves to unavailable on the same item.
- **While disconnected:** a value written then, such as the Status sensor turning off, is not the device speaking, and the time it spent off the network is not learned.
- **Freeze rule kept:** a device that deep-sleeps keeps the freeze rule, and so does one whose flags cannot be read.
- **On its page and row (since 0.30.13; James, 28 November 2026):** a device that does not deep-sleep reads "Judged by its connection" with its connection, in place of a window (since 0.33.2 on its Rhythm chart too, which shows its gaps and no wait), as a Bluetooth proxy judged by its connection alone does. Three voice assistants showed 23h to 34h windows they were never judged by.

*Proof:* [`test_esphome_connection.py`](../tests/test_esphome_connection.py), [`test_freeze.py`](../tests/test_freeze.py), [`test_recommendations.py`](../tests/test_recommendations.py).

### STACK-08 Reading an Integration's Private State

**Detection reads an integration's private state only where a rule names the integration and the one field.**
- **Failure is safe:** each read is wrapped, so a missing field, a changed shape or any failure leaves the device on the ordinary rules and logs one line. A Home Assistant update that moves the field costs the exception, never a start, a verdict or a save.
- **Manifest and imports:** such an integration is named in the manifest's after_dependencies, never its dependencies. Nothing is imported from an integration read this way. Home Assistant's recorder is named there too, since 0.28.7, and its public statistics functions are imported for a Z-Wave controller's typical radio noise ([DASH-18](Rulebook__14_DASH_Dashboard.md#dash-18-a-networks-outage-patterns-and-radio-noise)). The Supervisor integration is named there too, since 0.30.23, and the Supervisor client it offers integrations is imported for the Wi-Fi adapters, the scan and the hardware ([UP-12](Rulebook__07_UP_Upstream_Outages.md#up-12-seeing-a-wi-fi-outage)).
- **Listed:** the wiki lists each exception and its field.
- **Who is read:** three integrations: ESPHome (deep sleep and connection), ZHA (when it last heard a device) and Lutron Caséta (the hub's session). Matter, Thread and Z-Wave JS are weighed against their probe data as it arrives.
- **Shown, not judged (since 0.30.7):** Matter's network map, read through the Matter client Home Assistant holds, for the Thread role on the device page and the Networks tab ([STACK-18](#stack-18-the-thread-role)). It decides no verdict. ZHA's and Zigbee2MQTT's power source fill in Powered By ([DEV-06](Rulebook__04_DEV_Device_Identity.md#dev-06-what-powers-a-device)).
- **Extended Diagnostics:** it may also read private state, since it records and never judges.

*Proof:* [`test_manifest_dependencies.py`](../tests/test_manifest_dependencies.py), [`test_freeze.py`](../tests/test_freeze.py), [`test_zha_last_seen.py`](../tests/test_zha_last_seen.py), [`test_lutron_hub.py`](../tests/test_lutron_hub.py).

### STACK-09 Lutron Hubs

**Lutron Caséta is supported, marked experimental. Device Sentinel reads whether each hub is connected from the session its library holds, once a minute, and sends nothing to the hub.**
- **Hub down:** a hub read as not connected on two checks 55 seconds or more apart is down, dated from when it was first seen gone. A hub whose integration failed to set up is not connected. One whose integration is not loaded, or whose session cannot be read, gives no opinion.
- **How each is judged:** a hub is judged by its connection, and each device registered through it by the hub. Those devices are never frozen and never "never reported", since Lutron reports a device only when someone uses it.
- **On the Problem List:** a watched hub that is down is one row. The devices it controls keep their verdicts and are listed on its page until it is back.
- **Device readings:** a Pico press counts as the Pico reporting. Unknown counts as nothing. A device whose entities read unavailable, leaving aside any that read unknown, is unavailable. A device whose entities all read unknown gets no new verdict and keeps one already standing.
- **Integration entry:** a watched hub owns its integration entry. A hub that is not watched is judged by nothing, and its entry is left to the integration outage rule (UP).
- **Mutes:** a hub's mute covers the devices it controls, mute by mute, and a device's own mute stands. A hub muted for freeze is still reported when it goes down (see [MUTE](Rulebook__03_MUTE_Muting_and_Exclusion.md)).
- **What it cannot see:** a single device that loses power while its hub stays up. The hub does not know. Tested on 28 November 2026 with a Diva dimmer's service switch pulled for 23 minutes: the hub accepted each command as delivered, with "Availability" "Available" and "StatusAccuracy" "Good"; the Lutron app showed each change as done; and the device's status, read once a minute, stayed "Availability" "Unknown" with no failed transfers, as for the dimmers with power. Nothing reaches Home Assistant, so there is nothing to read. Lutron support was asked the same day whether the hub can tell (James, 28 November 2026).

*Proof:* [`test_lutron_hub.py`](../tests/test_lutron_hub.py), [`test_lutron_campaign.py`](../tests/test_lutron_campaign.py).

### STACK-10 What a Hub's Rows and Pages Say

**A hub's rows and pages say the following.**
- **Problem List:** its reason is "Hub down" ([LIST-15](Rulebook__11_LIST_Problem_List.md#list-15-the-reason-comes-first)), and its Home Assistant item says when, with "Down since 1:28 PM. The 2 devices it controls are listed on its page, not on the Problem List, until it is back."
- **Notification card:** "Garage Lutron Caseta hub down, 2 devices that it controls".
- **Daily Brief:** it says a hub "went down" and "has been down", and lists a hub that is down as "Hub down", with "The 2 devices it controls can't be reached until it is back."
- **Hub's page:** Up or Down with when, how it is judged, Devices This Hub Controls (DEVICE, TYPE, STANDING, LAST SEEN, PROBLEM) and its outages over 14 days (WENT DOWN, BACK, DOWN FOR, DEVICES IT CONTROLS), with no Reporting group. The TYPE column shows Device Sentinel's type.
- **Controlled device's page:** it reads "Judged by its hub", links the hub and says why its silence cannot be judged. While the hub's connection cannot be read it says "Device Sentinel cannot read {Hub}'s connection right now."
- **Muted with its hub:** the device reads "Muted with its hub" on the hub's page and "Freeze is muted with its hub. Change it on {Hub}'s page." on its own.

*Proof:* [`tools/panel_checks/check_hub_pages.js`](../tools/panel_checks/check_hub_pages.js), [`test_lutron_campaign.py`](../tests/test_lutron_campaign.py), [`test_lutron_hub.py`](../tests/test_lutron_hub.py).

### STACK-11 Extended Diagnostics

**Extended Diagnostics has one switch, Enable Extended Diagnostics, and under it a box for each integration or stack in the house that support is still being built for. Extended Diagnostics records and never judges.**
- **One switch (since 0.31.9; James, 9 December 2026):** off by default. Off, nothing is recorded and no box can be ticked: Configure unticks every box when it saves, and the What's New tab and the Settings page grey them ([DASH-22](Rulebook__14_DASH_Dashboard.md#dash-22-the-settings-page)). On, Problem Sensors and Polling ([STACK-14](#stack-14-problem-sensors-and-polling)) and Logged Errors ([STACK-23](#stack-23-logged-errors)) run, and with them the hardware ticked. Those two are no longer boxes. A house that has never set the switch is on when any box is ticked, so a study under way goes on after the update. Share Names in Diagnostics stays a switch of its own. The switch is on the Extended Diagnostics screen, first, and on the What's New tab's Contribute panel ([DASH-21](Rulebook__14_DASH_Dashboard.md#dash-21-the-whats-new-tab)).
- **Turning one on:** it gathers for that integration only, into the diagnostics download the person attaches to an issue. Nothing is sent anywhere.
- **Turning it off:** gathering stops. The shapes it gathered are dropped at the next midnight fold. Lines already written to the probe file stay until they roll out ([STACK-12](#stack-12-the-stack-probe-file)).
- **Built stacks:** a stack whose support is built may stay on the list, so its data can be gathered if trouble comes.
- **What is offered:** the routers (UniFi, FRITZ!Box, AsusWRT, NETGEAR and MikroTik), Z-Wave, Matter, Hue, SmartThings, Tuya, Lutron Caséta, since 0.28.10 Tado, since 0.29.1 Sonos, read from what Home Assistant's Sonos integration holds for each speaker, since 0.30.3 "Hub: Aqara", and since 0.33.2 Network Health ([STACK-26](#stack-26-the-network-health-study)), each only where the house has it. From 0.28.3 to 0.31.8 Problem Sensors and Polling, and from 0.31.2 Logged Errors, were boxes on every house; the switch runs both since 0.31.9. HomeKit Device and deCONZ are not, and Shelly needs nothing.
- **Hue and SmartThings:** read by sampling only, once a minute from memory, beside Device Sentinel's own record of each device's state changes, with no callback added to either library. A change shorter than a minute can be missed. Nothing judges from them until a house with them has sent its data.
- **SmartThings and Tuya:** they are there for a cloud outage. Once each has recorded a real one, one rule for cloud integrations is built from them and those probes retire.
- **Tado (since 0.28.10):** read from the data Home Assistant's own coordinator holds, never from tado, whose free accounts have 100 requests a day. A line at each change of a device's Connection State, battery or firmware; one at each refresh with the interval set, whether it worked and the requests left; each room's link sensor when it changes; and one a day per device with how often its connection timestamp moved, which tells whether that timestamp is a clock each device could be judged by. The current values are in the download.
- **Hub: Aqara (since 0.30.3):** offered where an Aqara device (maker Aqara or Lumi) reaches Home Assistant through Matter or HomeKit Device, as an Aqara hub shares its own devices. Read from Home Assistant's registries and states alone: a line when an Aqara device's entity turns unavailable or comes back, the hub's own included; a line when three or more Aqara devices report inside the same two seconds, with how many and through which integration; and a line a day per Aqara device with how long since it last reported and the hub it connects through. The download lists each Aqara device, its integration, model, software, the hub it connects through, how many devices connect through that hub, how long since it reported and its entities' states. It answers whether Home Assistant ever marks a device on the hub unavailable, which decides whether Device Sentinel can see a dead leak sensor there (James, 23 November 2026).
- **Matter (more since 0.30.7):** see [STACK-19](#stack-19-matter-in-extended-diagnostics).
- **Judging goes on:** whatever a studied library does, Device Sentinel goes on judging, listing, saving and folding.
- **The page (since 0.29.8):** it opens with Enable Extended Diagnostics (since 0.31.9), then Share Names in Diagnostics ([STOR-21](Rulebook__18_STOR_Storage.md#stor-21-the-diagnostics-download)), then the list, with how to ask for support for listed hardware in the list's own help text.

*Proof:* [`test_study.py`](../tests/test_study.py), [`test_diagnostics_share_names.py`](../tests/test_diagnostics_share_names.py), [`test_stack_probes_hubs.py`](../tests/test_stack_probes_hubs.py), [`test_hue_smartthings_probe.py`](../tests/test_hue_smartthings_probe.py), [`test_probe_guard.py`](../tests/test_probe_guard.py), [`test_lutron_study_gating.py`](../tests/test_lutron_study_gating.py), [`test_tado_recording.py`](../tests/test_tado_recording.py), [`test_sonos_recording.py`](../tests/test_sonos_recording.py), [`test_aqara_recording.py`](../tests/test_aqara_recording.py).

### STACK-12 The Stack Probe File

**Each studied stack writes its lines to one file, stack_probe.md, rolled at 1 MB to .1, .2 and .3.**
- **Each line:** each Z-Wave and Matter line names the node's device beside its node id, with Device Sentinel's own view of the device beside the stack's.
- **Z-Wave:** the probe records node events as they arrive, each device's route and its changes, and one controller health line a day. Its Device Sentinel column says muted, set aside or learning where that is true.
- **Matter:** the probe records each Thread border router appearing and disappearing, with its network name and ID, each Thread device's network ID, and which Matter Wi-Fi devices were away when a Wi-Fi outage opens or closes.
- **Which entries:** only entries set up to run are read. An ignored discovery or a disabled entry is not a controller, bridge, hub or cloud.
- **Several entries:** where a stack has several, each one's lines carry the last eight characters of its entry id, never its title. A lone entry keeps the plain name.
- **A line only when something changes (since 0.28.3):** each device row is remembered by its stack, its node's full id and its device. The NODE column shows a Hue, SmartThings or Tuya id cut to eight characters, and two devices can share those eight; an entry left by an older setup can list the same node as an empty copy of the device. Remembered by the short id alone, the two views took turns and each turn was written: on a tester's house, 2,310 Tuya lines in three and a half hours.

*Proof:* [`test_stack_readers.py`](../tests/test_stack_readers.py), [`test_stack_probes_hubs.py`](../tests/test_stack_probes_hubs.py), [`test_probe_additions.py`](../tests/test_probe_additions.py), [`test_hue_smartthings_probe.py`](../tests/test_hue_smartthings_probe.py), [`test_study_live_entries.py`](../tests/test_study_live_entries.py), [`test_stack_probe_duplicates.py`](../tests/test_stack_probe_duplicates.py).

### STACK-13 What Device Sentinel Never Sends to a Stack

**Device Sentinel reads a stack and never writes to it.** No ping, no re-interview, no configure, no setting changed, no connection opened to a hub, and no message to a hub, a bridge or a cloud.
- **One exception:** with the Matter study on, the Thread border router read may ask the local network for border routers over multicast DNS, and they answer. It is read-only, it is the only way to see them, and it changes nothing.
- **A second, on a person's press (since 0.33.3; James, 19 and 28 December 2026):** "Read the Network Map" on Zigbee2MQTT's page publishes one request for its map ([STACK-27](#stack-27-each-devices-route)). Zigbee2MQTT then asks each router in turn, which keeps the network busy for minutes, so Device Sentinel never asks by itself: not at a start, not on a timer, not at the download. One request at a time, and none for 30 minutes after the last.
- **The internet (since 0.33.1):** nothing is sent out to test it: Device Sentinel reads what Home Assistant OS and the house's own sensors say ([UP-22](Rulebook__07_UP_Upstream_Outages.md#up-22-whether-the-internet-is-up)).
- **Recovery by writing:** recovering a device by writing to its stack is set aside whole until a real incident shows one it would have fixed, and nothing a person reads promises it.

*Proof:* [`test_maintenance.py`](../tests/test_maintenance.py), [`test_hue_smartthings_probe.py`](../tests/test_hue_smartthings_probe.py), [`test_lutron_hub.py`](../tests/test_lutron_hub.py), [`test_lutron_study_gating.py`](../tests/test_lutron_study_gating.py).

### STACK-14 Problem Sensors and Polling

**Since 0.28.3, the Extended Diagnostics choice Problem Sensors and Polling records every problem sensor's state and which integrations update all their devices at once. It records and never judges.**
- **Why:** on a tester's house, Alarm.com polls a cloud and updates its 16 devices together, so what is heard from each device is the poll. When the poll stopped for hours with the integration loaded, every device was reported frozen one by one and the gap was learned as their rhythm. Each device publishes its own health as a Malfunction sensor, a binary sensor of class problem, which nothing read. Problem sensors mean other things elsewhere: a printer's can mean it is out of paper. Both are recorded before either is judged.
- **Run whenever Enable Extended Diagnostics is on (since 0.31.9; [STACK-11](#stack-11-extended-diagnostics)),** since neither is hardware a house may lack. From 0.28.3 to 0.31.8 it was a box offered on every house.
- **Problem sensors:** every enabled binary sensor of class problem on a device. A line in stack_probe.md when its state or its own attributes change, NODE problem, with Device Sentinel's view of the device beside it and the entity and its attributes in DETAIL, so Alarm.com's Trouble says which condition turned it on (since 0.28.10); a count a day per integration by state; and each one's state, attributes and since when in the diagnostics download.
- **Lockstep:** an integration with at least 3 watched devices that each have 5 days of daily longest gaps is measured: a device is in step when each of those gaps is within 1% of the integration's median that day, and never closer than 2 seconds or a tenth of the median, whichever is less, and the integration is lockstep when at least 80% are. Days are matched by date, not by place in the list, a date fewer than 3 devices hold is not compared, and a device with fewer than 3 dates compared is left out of the count, not taken as in step on no evidence (since 0.28.11). A day removed by hand is not counted ([FRZ-25](Rulebook__05_FRZ_Freeze.md#frz-25-a-day-removed-by-hand)). At a 30-second poll 1% is a third of a second, finer than the few seconds a cloud takes to write all its devices: a tester's Alarm.com read 8 of 15 at 1% and 13 of 15 at 2 seconds, while a tester's TP-Link plugs, each reporting about every 10 seconds, stay apart on the house as a whole. On a small house a few such plugs can still read as moving together, which is Rare and costs only the announcement of their update bursts. Measured at the start and at each fold, with a line a day, NODE polling, lockstep or independent. On three houses, Alarm.com is lockstep and nothing else watched is.
- **A stop:** a lockstep integration none of whose watched devices has been heard for twice its usual longest gap, never less than 10 minutes, outside the startup grace. A line when it stops and when any of its devices is heard again, with how long, how many devices and the most of them Device Sentinel listed meanwhile. Ended stops are kept for the download, the last 20.
- **Memory only:** nothing is stored. A restart measures again, and turning Extended Diagnostics off forgets it at once.
- **Each poller's refresh (since 0.28.10):** the download says, for each lockstep integration and each poller, whether Home Assistant's own update coordinator can be read from its entry, and if so its interval and last result. Tado's can; the Alarm.com fork's keeps a hub and cannot.
- **Since 0.28.10:** the lockstep measure also decides the lasting poller verdict and its stop ([UP-17](Rulebook__07_UP_Upstream_Outages.md#up-17-storms-and-pollers)), on every house.
- **Next:** judging a device by its integration's own health sensor, Alarm.com's Malfunction and Trouble and Tado's Connection State, waits on these recordings and a test on a tester's house.

*Proof:* [`test_problem_sensors_and_polling.py`](../tests/test_problem_sensors_and_polling.py), [`test_tado_recording.py`](../tests/test_tado_recording.py).

### STACK-15 A Z-Wave Controller's Own Status

**Since 0.28.5, Device Sentinel records each change of a Z-Wave controller's Status (ready, unresponsive or jammed) with when it began, and shows it. It never judges from it.**
- **Found:** by the sensor's unique id, ending `.controller_status`, whatever the entity is named.
- **Recorded:** each change, on the controller's record; the newest 20 are kept. Unknown and unavailable are the sensor not answering and are not recorded. A start reads the sensor as it stands, and a reading that repeats the last adds nothing.
- **On the Networks tab (since 0.30.13):** a controller that is Ready reads "Running", as every other network that is up does; any other status is named, "Controller Jammed".
- **Shown:** on the controller's device page, in the Reporting group, as "Controller status: Ready, since Nov 8, 9:00 AM". The first reading, taken at an install or an upgrade, reads "first read Nov 8, 4:35 PM", since when it began is not known; the Networks tab gives it no "since" either. Simple shows it only when it is not Ready. Device Telemetry lists every change, newest first.
- **Next:** naming the controller as the cause of an outage waits for a real Unresponsive or Jammed in a house's readings.

*Proof:* [`test_zwave_controller_status.py`](../tests/test_zwave_controller_status.py), `check_status_readings.js`.

### STACK-16 Lightwave Devices and Their Connectivity Sensor

**Since 0.30.0, a Lightwave Smart Series device is judged by its Connectivity sensor, which Lightwave Smart 5.5.0 adds to each device's radio device ("Office Light Device").**
- **Off:** the hub cannot reach the device, about 30 minutes after it loses power. The device is unavailable, dated from the change, as a dead Z-Wave node is ([STACK-05](#stack-05-z-wave)). Off is never the device speaking. Since 0.30.2 it is listed at the next minute check, without the three-minute wait, as a hub's lost connection is ([UNAV-03](Rulebook__06_UNAV_Unavailable.md#unav-03-the-three-minute-debounce)): Lightwave has already waited about 30 minutes.
- **Back on:** the hub has heard the device again, which counts as contact and ends the outage.
- **On:** the device is never newly called frozen, as a connected ESPHome device is not ([STACK-07](#stack-07-esphome)), whatever else it has left to read: a radio device the 5.5 releases left with only this sensor and its firmware notice included (since 0.30.11; James, 27 November 2026). A dimmer used once a week says nothing between uses, and its hub reaches it all the same.
- **A standing verdict (since 0.30.11):** a device listed frozen or never reported is heard when the sensor reads on, whether it came on after off, after unavailable, or read on all along, and its item closes as a recovery at the next minute check. Not inside the startup grace, while a restored reading may be the one saved before the restart ([WATCH-10](Rulebook__02_WATCH_What_Is_Watched.md#watch-10-the-startup-grace)). The silence it ends is not learned as a gap ([FRZ-12](Rulebook__05_FRZ_Freeze.md#frz-12-what-a-completed-gap-teaches)).
- **Never reported:** a device whose sensor reads on is never called never reported. The radio device carries only this sensor and a firmware notice, and a socket nobody has switched since it was added has sent nothing either; the hub reaching them is enough. One that has never sent anything and whose sensor reads off is unavailable.
- **Lights and sockets:** each is a device of its own registered via the radio device, and follows its sensor. Their own entities stay their reports.
- **Says nothing:** unavailable (Home Assistant's Lightwave session down, the hub's own link lost, or a status other than connected or disconnected), not yet known, or switched off. The last word stands for an outage, and the freeze rule stands for a device not known to be down.
- **The hub's Cloud Link sensor:** read since 0.30.2, under [STACK-17](#stack-17-lightwave-hubs-and-their-cloud-link). Connect Series devices, and Lightwave Smart before 5.5.0, have no Connectivity sensor and keep the ordinary rules.
- **On the page:** no Z-Wave status row. Since 0.30.15 a device whose Connectivity sensor is switched off is listed on the Connection Sensor Switched Off card ([REC-05](Rulebook__15_REC_Recommendations.md#rec-05-switched-off-sensors)); the freeze rule judges it meanwhile (James, 30 November 2026).

*Proof:* [`test_lightwave_connectivity.py`](../tests/test_lightwave_connectivity.py), [`test_lightwave_link_only_device.py`](../tests/test_lightwave_link_only_device.py).

### STACK-17 Lightwave Hubs and Their Cloud Link

**Since 0.30.2, a Lightwave hub is judged by its Cloud Link sensor, as a Lutron hub is judged by its connection ([STACK-09](#stack-09-lutron-hubs)). One row tells a hub that has lost its link, not a row for each device it controls.**
- **The hub:** the device carrying Cloud Link (unique id `<hub id>_cloudLink`). Lightwave registers it as a service; it is watched as a hub all the same ([WATCH-03](Rulebook__02_WATCH_What_Is_Watched.md#watch-03-set-aside)), and shows on the Networks tab as a Lutron hub does.
- **Down:** Cloud Link read Disconnected on two checks 55 seconds or more apart, dated from the first, published at once. On a tester's house the sensor turned to Disconnected 2 minutes 23 seconds after the hub's network cable was pulled, and to Connected 38 seconds after it was plugged back in. Its integration failing to start is down too.
- **No opinion:** Cloud Link unavailable, or its integration still starting or unloaded. What was known stands and nothing is confirmed.
- **The devices it controls:** every Lightwave device of the same entry registered under it, directly or through its radio device. While the hub is down, or going, each waits for it with its verdict as it stood, and is listed on the hub's page, not on the Problem List. While the hub is up, each keeps its own judgment ([STACK-16](#stack-16-lightwave-devices-and-their-connectivity-sensor)), unlike a Lutron hub's devices, which report only when used.
- **The hub itself:** judged by Cloud Link alone, never frozen and never "never reported".
- **Its mute:** covers the hub's own outage, and so its devices while they wait for it, and nothing of their own. Muted for unavailable, the hub going down is silent, and a socket it cannot reach while it is up is still listed. Unlike a Lutron hub's mute, which covers its devices in every family ([STACK-09](#stack-09-lutron-hubs)), because a Lutron device has no voice but its hub's (James, 22 November 2026).
- **The return:** Lightwave updates every device at once when the hub comes back, 70 devices 13 seconds after Cloud Link read Connected on the tester's house. That burst is recorded as a storm, as any other ([UP-17](Rulebook__07_UP_Upstream_Outages.md#up-17-storms-and-pollers)).
- **Rows and words:** as for any hub ([STACK-10](#stack-10-what-a-hubs-rows-and-pages-say)): "Hub down", with the number of devices that it controls.
- **Cloud Link switched off:** the hub is watched with no word to give, its devices are judged on their own, and the Connection Sensor Switched Off card (Cloud Link Switched Off before 0.30.15) asks for it on ([REC-05](Rulebook__15_REC_Recommendations.md#rec-05-switched-off-sensors)), in Simple too (James, 22 November 2026).
- **No Cloud Link sensor:** the hub stays set aside as a service, and its devices are judged as before.

*Proof:* [`test_lightwave_hub.py`](../tests/test_lightwave_hub.py).

### STACK-18 The Thread Role

**Since 0.30.7 (James, 26 November 2026, 10:32), Device Sentinel shows each Matter device's Thread role from the map the Matter server keeps, and draws no map of its own: Home Assistant has drawn one on its Matter panel since 2026.9.**
- **The device page, Advanced:** Thread Role, such as "Router, 3 devices route through it" or "Sleepy end device", with "Read from the Matter server's network map, which can lag a few minutes." and a link, Open Home Assistant's Matter map. Thread Link names its strongest link to a router: "Strong to D82 SMHUB House". A Wi-Fi or Ethernet Matter device has neither row.
- **The Matter network page (since 0.30.17; Tim, James 1 December 2026, Option 1):** a Thread section, "Your Thread network (home-thread): 2 border routers, 1 router, 1 end device, 4 sleepy end devices.", with the same note and link. Advanced adds each border router and each device in a router's role, border routers first, with ROUTER (a link to its page where it has one), ROLE, CARRIES (the end devices linked to it) and LINK (its strongest link to another router). The counts name only the roles present, in the words of the ROLE column, router-eligible end devices on their own, so they agree with the rows: a tester's read "1 router" while its only row was a router-eligible end device. Before 0.30.17 this was a card on the Networks tab, where a tester looked for Thread as a row.
- **The Networks tab:** the Matter row carries a line under its name, "Thread: 2 border routers, 6 sleepy end devices", which opens the Matter page.
- **Border router names (since 0.30.17):** a border router is named as Home Assistant names it, the title of its Open Thread Border Router entry ("D82 SMHUB House"), matched by the extended address that entry reads from the router, at most every ten minutes, waiting at most five seconds each. Without one, its maker and model ("SMLIGHT OpenThread Border Router"), else "Border router". Never its Thread host name ("ot4e3229fce065bad7") or address. A Matter device is named by its name in Home Assistant, else its maker and model.
- **How it is read:** through the Matter client Home Assistant already holds, never by importing Matter ([STACK-08](#stack-08-reading-an-integrations-private-state)), on a server with the map (its schema 13 or later). Asked for at most every ten minutes, in the background, waiting at most 30 seconds, and never refreshed: a refresh reads every device over the radio. The server counts leader, router and router-eligible as routers, as Home Assistant's map does. A link reading "none" is no link.
- **A hint, never proof:** the map can lag, and a router taken away can stay on it, so the role changes no verdict ([STACK-06](#stack-06-matter-and-thread)).
- **Failure is safe:** an older server, no client, or a map that cannot be read leaves the rows and the card out, and never stops the minute; the rest of each page draws.

*Proof:* [`test_matter_thread_role.py`](../tests/test_matter_thread_role.py), [`tools/panel_checks/check_thread_role.js`](../tools/panel_checks/check_thread_role.js).

### STACK-19 Matter in Extended Diagnostics

**Since 0.30.7 (James, 26 November 2026, 10:21 and 10:32), with Matter studied, the download carries more for each Matter device, recorded to learn whether Device Sentinel can judge Matter better. Nothing here judges, and nothing is stored. Since 0.30.17 the contact clock it studied judges ([STACK-06](#stack-06-matter-and-thread)); the counts below stay recorded.**
- **Its own contact clock:** Device Sentinel listens to each Matter device through Home Assistant's Matter client and counts any value it sends as contact, even one no entity shows, and any event it sends, such as a press. A whole-node update comes from the server, also when it marks a device unavailable, so it is counted apart and is never contact. Per device: how many times heard, how long since, how long it has listened and the longest silence, a silence still running included. Set beside how long since the device last reported (its entities alone before 0.30.17, since then its messages too). The counts start again at each restart and at a Matter reload; since 0.30.17 they run whether or not Matter is studied. In October a tester's sleepy Thread devices sent a value no entity showed about every 2.2 hours.
- **Check-in state (0.30.7 to 0.30.16):** no longer gathered since 0.30.17 (James, 1 December 2026): on a tester's house Home Assistant never registered a device for check-ins, so the state said nothing.
- **Power Source:** from the device's own Power Source cluster: wired or battery, rechargeable, replaceable, and the battery's replacement words (19), common designation (20), ANSI (21) and IEC (22) designations and count (25), by the Matter specification's attribute numbers. Before 0.30.17 the study read 20 as ANSI, 21 as IEC and 31, the list of endpoints a source powers, as the count.
- **The Thread map:** the routers and what each carries, and each device's role and best link, from the map of [STACK-18](#stack-18-the-thread-role), never refreshed.

*Proof:* [`test_matter_contact_clock.py`](../tests/test_matter_contact_clock.py).

### STACK-20 Tado Devices, Their Bridge and Their Rooms

**Since 0.30.15, a Tado device is judged by its own Connection State sensor alone, never by its clock (James, 30 November 2026).** Tado's cloud sends every device's news together on its own schedule, so a device has no rhythm of its own to learn: a valve in a cold room says nothing between updates. The sensor's unique id is `connection state <serial> <home id>`.
- **Off:** Tado's cloud has lost the device. It is unavailable, dated from the change, listed at the next minute check without the three-minute wait: Tado has already waited about 5 minutes while a room is heating, and up to about 25 while none is, as the tester's diary showed.
- **Back on:** the device is back, which ends the outage.
- **Never frozen, never "never reported":** whatever its clock says, and whether its sensor reads on, unavailable or is switched off. A sensor unavailable gives no word; Tado itself going quiet is one outage for the integration ([UP-17](Rulebook__07_UP_Upstream_Outages.md#up-17-storms-and-pollers)).
- **The Internet Bridge (IB01, IB02):** a hub ([STACK-17](#stack-17-lightwave-hubs-and-their-cloud-link)), judged by its own Connection State sensor. Off is one row, "Hub down", with the number of devices that it controls. Every Tado device registered via it connects through it. While it is down none of them is listed, because the tester's diary showed each room reading disconnected while some valves went on reading connected. Once it is back, each is judged again by its own sensor.
- **Rooms, hot water and the home:** Tado's own groupings, registered with the model Zone or Home, are set aside as "a grouping of devices, not hardware" ([WATCH-03](Rulebook__02_WATCH_What_Is_Watched.md#watch-03-set-aside)). A room's Connectivity sensor reads off whenever any device in it does, so watching it would list one dead valve twice. Its page says: "Tado's grouping of the devices in a room, its hot water or the home. Each device in it is watched by its own Connection State sensor."
- **Switched off:** a device or bridge whose Connection State sensor is switched off gives no word at all, and the Connection Sensor Switched Off card asks for it on ([REC-05](Rulebook__15_REC_Recommendations.md#rec-05-switched-off-sensors)).
- **Other connectivity sensors:** only Lightwave's and Tado's are proven to mean a device can be reached. Any other integration's is recorded for information only, under [STACK-21](#stack-21-connectivity-sensors-recorded-for-information).

*Proof:* [`test_tado_connection.py`](../tests/test_tado_connection.py).

### STACK-21 Connectivity Sensors Recorded for Information

**Since 0.30.15, a connectivity sensor from any integration other than Lightwave and Tado is shown and kept, never used to judge a device (James, 30 November 2026).** Many integrations give a device a binary sensor of class connectivity, but it does not always mean the device can be reached. On testers' houses: TP-Link's "Cloud connection" reads off when TP-Link's cloud is down and the light still works (29 of them on one house); an SMLIGHT coordinator's "Ethernet" reads off when it runs on Wi-Fi; a Tesla's "Charge cable" reads off when the car is unplugged; a Starlink's reads off when the internet link is down. Trusted, each would list working devices as unavailable, or keep a frozen one from being called frozen.
- **Trusted:** only a sensor proven on a tester's house to mean the device can be reached: Lightwave's ([STACK-16](#stack-16-lightwave-devices-and-their-connectivity-sensor), [STACK-17](#stack-17-lightwave-hubs-and-their-cloud-link)) and Tado's ([STACK-20](#stack-20-tado-devices-their-bridge-and-their-rooms)). An integration added to that list is judged by its sensor and joins the Connection Sensor Switched Off card ([REC-05](Rulebook__15_REC_Recommendations.md#rec-05-switched-off-sensors)).
- **Every other one:** a row on its device's page in Advanced, named as Home Assistant names it, with what it reads (Connected, Disconnected or Not known) and the tag "information only, not used to judge it". Never in Simple.
- **The download:** each one with its device, its integration, the integration's own key for the sensor (its name too where names are shared, since an older integration can put the device's name in it) and what it reads, so a tester's file can show what it means.

*Proof:* [`test_connectivity_record.py`](../tests/test_connectivity_record.py), [`tools/panel_checks/check_node_status.js`](../tools/panel_checks/check_node_status.js).

### STACK-22 A Hub's Outage and the Devices Marked Down Around It

**Since 0.30.18, a device behind a hub whose devices keep their own judgment (Tado's Internet Bridge, a Lightwave hub) that goes down from 12 minutes before the hub goes under the hub's outage, and its alert waits for the hub (James, 2 December 2026). Since 0.30.20, once the hub is back its devices are given 30 minutes to reconnect, listed with no alert (James, 4 December 2026).** Tado marks each device down on its own timer, not with its bridge, on its own checks 5 minutes apart: on a tester's house a bridge pulled from its cable read down 27 minutes later, two valves read down 10 minutes and 23 seconds before Device Sentinel dated the bridge down and four more 5 minutes before it, and five more read down the second it came back and stayed so 5 minutes and 1 second. 10 minutes would have missed the first two by 23 seconds. Before, that was one row for the bridge and eleven for its devices.
- **Listed at once:** a device behind such a hub that goes down is on the Problem List at once. While its alert waits, the item's tap-open text adds James's note: "Tado can mark a device down before its Internet Bridge, so if the bridge goes down in the next few minutes, this item will be updated." The integration and the hub are named as the house names them; "the bridge" for a hub whose name says bridge, else "the hub".
- **Its alert waits 14 minutes:** the 12, and the two minute checks a hub's loss takes to confirm ([STACK-09](#stack-09-lutron-hubs)), or the device's own debounce if that is longer. Back in that time, nothing is sent. The note shows while the alert waits.
- **The hub goes down in that time:** the device's item leaves the Problem List as part of the hub's outage, not as a recovery: its alert is never sent, the timeline says it "went down with its hub", and the bus hears `device_sentinel_withdrawn` with the reason `hub_down`. The hub's row, "Hub down, N devices that it controls", and one alert stand for it. Down more than 12 minutes before the hub went, it was broken already and keeps its own row.
- **After the hub is back (since 0.30.20, James, 4 December 2026):** its devices reconnect one at a time, and on a tester's house five took 10 to 15 minutes, one 30. For 30 minutes after the hub returns, a device that is down, whether it went before, with or after the hub, is on the Problem List with no alert, reading "unavailable, its hub came back at 11:55; it may be slow to reconnect". Back in that time, it leaves as part of the hub's outage: no recovery is pushed, the timeline says "came back 10m after its hub", the bus hears `device_sentinel_withdrawn` with the reason `hub_down`, and it is not a repeat offender ([BRIEF-09](Rulebook__13_BRIEF_Daily_Brief.md#brief-09-repeat-offenders)). Down when the 30 minutes have passed, it is a problem of its own, dated from when it went: the row reads "unavailable", the alert is sent, and the timeline says it "did not come back with its hub". Before, a device down 7 minutes after the hub returned was listed as its own problem then.
- **The alert:** the hub is named with its integration, "Tado's Internet Bridge went down.", unless its own name already carries the integration's.
- **The hub's page:** says why a device's alert waits (James's words): "When a Tado Internet Bridge loses its connection to the internet, Tado can report its devices down up to 10 minutes before the bridge. So when a Tado device is reported down, its phone alert waits while Device Sentinel makes sure the bridge is not the cause." Its connected line names the hub's own integration, never Lutron.
- **Not Lutron:** a Lutron device is judged by its hub alone and never goes down on its own ([STACK-09](#stack-09-lutron-hubs)).

*Proof:* [`test_hub_outage_window.py`](../tests/test_hub_outage_window.py).

### STACK-23 Logged Errors

**Since 0.31.2, the Extended Diagnostics choice Logged Errors counts every warning and error Home Assistant logs, by integration and hour, and by device when the record names an entity. It records and never judges (James, 8 December 2026).**
- **Why:** a tester's Leviton switches (decora_wifi) fail to update about a dozen times a day. The integration logs "Update for light.… fails" and the switch keeps showing its last state, so nothing goes unavailable and Device Sentinel sees nothing. Of Home Assistant's 347 integrations that poll, about 46 handle a failed update this way. The log is the only place it shows.
- **Run whenever Enable Extended Diagnostics is on (since 0.31.9; [STACK-11](#stack-11-extended-diagnostics)),** since it is not hardware a house may lack. From 0.31.2 to 0.31.8 it was a box offered on every house.
- **What is kept:** for each hour, a count for each integration, level (warning, error or critical), the logger that wrote it, cut to its leading code parts, and the class of any exception it carried; and the same with the device, when the record's template or arguments name an entity id the entity registry knows, or pass an entity whole. The integration is the logger's own (homeassistant.components.X, custom_components.X, or a library logger listed in exactly one loaded integration's manifest); failing that, the named entity's.
- **Never kept:** the message. A tester's log carried his email address inside an error. Nor the name of an automation or a script (since 0.31.3): Home Assistant writes each one's own logger, "homeassistant.components.automation.lights_out", so the logger kept for one is cut to "homeassistant.components.automation" or "homeassistant.helpers.script", which still says what kind of thing failed. Rows already stored by 0.31.2 keep their names until they age out after 14 days. Only code's own words and the house's own ids are kept, and the device's name is a stand-in when names are not shared ([STOR-21](Rulebook__18_STOR_Storage.md#stor-21-the-diagnostics-download)).
- **Cheap where it runs:** a record is caught in the thread that logged it, and catching only looks for entity ids and queues one small entry. The minute tick counts the queue in the event loop. The queue holds 5,000; a burst beyond it, or an hour's rows beyond 300, is counted as uncounted.
- **Kept 14 days, across restarts.** Each row's words are stored once with a number, and each hour holds only numbers and counts: 30 kinds of message and 10 failing devices every hour for 14 days store about 140 KB. New counts are saved at most every 15 minutes, and always at a stop. Catching starts with the entry, so a start's own errors are counted, and with the switch (since 0.31.3, with the box then): turning it on counts from that moment, never from the next restart, and a field test found the hours between ticking and the next restart missing. Turning it off stops it at once; the counts are dropped at the next fold. An unload takes the counter off the logger.
- **In the download:** each integration row and each device row with its total, first and last hour and count by hour; totals by day and level; and what went uncounted.
- **Next:** what Device Sentinel reports from these counts, and where, is decided from two days of testers' downloads.

*Proof:* [`test_logged_errors.py`](../tests/test_logged_errors.py).

### STACK-24 The Response Times Study

**The Extended Diagnostics choice Response Times keeps each command step by step for the download, on every network in the list, so a house can prove one (James, 13 December 2026).**
- **Offered where a network in the list runs** ([SIG-27](Rulebook__10_SIG_Signal.md#sig-27-response-times-on-other-networks)).
- **Followed for the study alone:** a network not proven is followed with the choice ticked, and nothing is counted and no event is sent. With Measure Response Times off, the study still follows every network, and nothing is counted anywhere.
- **Each command kept:** its integration, whether it is proven and counted, the entity, the service, what it asked the device to become, the limit, when it was sent, when the network heard it, the first six states written after it with the values asked about and whether each carried the command's context, the answer, the outcome and the time taken. Z-Wave adds its node status; Matter its network and whether it answers through a bridge.
- **Never kept:** the command's own data, which can hold a lock's code, or who sent it.
- **Counted a day, by integration:** commands seen, followed, answered, with no response, superseded, and those not followed by the reason (not listed, not watched, entity switched off, nothing to change, an assumed state, a sleeping device, a state written at once, no Zigbee2MQTT bridge).
- **Kept 14 days, across restarts:** the newest 20 commands of each integration and 200 in all. Unticking drops it at once.

*Proof:* [`test_response_study.py`](../tests/test_response_study.py).

### STACK-25 The Thread Study

**With Matter studied, the download carries what each Thread device tells Home Assistant about itself, and how fresh it is, to learn what Device Sentinel could judge on Thread by listening alone (James, 13 December 2026). Nothing here judges.**
- **Listening only:** Device Sentinel listens on Home Assistant's own Matter connection. Nothing is read from a device and nothing is sent: no read, no ping, no refresh of the map, and never the Matter server's own Thread diagnostics, which query every node over the radio.
- **Ten values a Thread node:** its role, neighbour table, route table and addresses; its detach, partition change and parent change counters; its reboot count, uptime and boot reason. Each day, how many times each arrived as an update of its own, and how many times it changed with no update, as when the server rebuilds a node; and when each last arrived.
- **Restarts:** a reboot count higher than the one held is a restart, kept with its time, the boot reason, mains or battery, whether an update or the minute check found it, and the other nodes that restarted within 5 minutes. The last 50.
- **Each node now, at the download:** its role, the role on the server's map beside it and the map's age, its parent and the link both ways (link quality and RSSI), its counters, and how old each value is: seconds since it arrived, or "before listening" where it came with the node when listening began. A child's parent is the router whose short address is the child's with its low ten bits cleared; a router has no parent; a parent that is no Matter node is outside the fabric.
- **Border routers:** each announcement's line ([STACK-19](#stack-19-matter-in-extended-diagnostics)) also carries the router's role and interface from its state bitmap, and its partition and address prefix as numbers in the order seen since the start, so a change shows without the values.
- **Never in the download:** a Thread extended address, a short address, a partition id or an address prefix.
- **Kept 14 days, across restarts.** Taking Matter off drops it at the next midnight; listening stops at once.

*Proof:* [`test_thread_study.py`](../tests/test_thread_study.py).

### STACK-26 The Network Health Study

**With Network Health ticked in Extended Diagnostics, Device Sentinel counts what each Zigbee and Z-Wave network says about itself, for the diagnostics download, to learn what it could one day judge (James, 27 December 2026). Since 0.33.3 the network's page shows it too ([STACK-28](#stack-28-network-health-on-the-page)). Nothing here judges or alerts.**
- **Listening and memory only:** nothing is sent to a network, no message is published and no log level is changed, but for the map a person asks for ([STACK-27](#stack-27-each-devices-route), [STACK-13](#stack-13-what-device-sentinel-never-sends-to-a-stack)).
- **Zigbee2MQTT:** its log, on `bridge/logging`, and its health report, on `bridge/health`, for each Zigbee2MQTT in the house. The log gives the commands and reads that failed, the pings with no answer, the devices that left, the routes that failed, and, on a Silicon Labs coordinator, the hourly counters of its radio and of its link to Zigbee2MQTT. The health report gives the messages from each device, and is counted from the report before it; the one kept on the broker is only the place to count from.
- **ZHA:** the coordinator's counters, on a Silicon Labs coordinator, and each device's path of routers, once a minute from what ZHA holds in memory.
- **Z-Wave:** each device's and the controller's own counters, and the route last used, once a minute from what Z-Wave JS sends Home Assistant. Since 0.33.7 (James, 29 December 2026) also the radio noise the controller hears on each channel, as the number of readings, their sum and the highest, held as decibels above -128 dBm. It goes into the download only, until a house shows what is normal. Only a strength below 0 dBm counts (since 0.33.8): James's controller gives 0 for a channel it does not use.
- **Counters that only rise** are counted from their last reading. The first reading after a start adds nothing, and one lower than the last began again from zero.
- **The log is read as the author of the driver that writes it reads it (since 0.33.8; James, 30 December 2026),** in his Zigbee2MQTT Ember Helper (GPL-3.0-or-later). Each failed try of one message writes a line of its own, up to three, so the same error for the same device within 2.5 seconds of the first is one message. The routes that fail in Zigbee2MQTT's first minute are left out. The coordinator's hourly counters are for the hour before their line, so they are put half an hour back, and those written after midnight belong to the day before. On James's log of 18 to 30 December the lost messages were 6,948 this way and 8,779 as lines. His limits are not used: they are from one house, and he calls them arbitrary.
- **Rejoins and routers that go offline (since 0.33.8; James, 30 December 2026):** a device that announces itself has rejoined, or started again. A router counts as offline when Zigbee2MQTT calls it offline after calling it online. Both are counted by the hour and by the day for each device, and the coordinator's own counter says how many joined through it.
- **More of the log (since 0.33.10; James, 30 December 2026: "I want to show and detect everything it can"),** each line checked against the source of Zigbee2MQTT 2.14.4 and of the drivers of its coordinators:
  - what Zigbee2MQTT would not send (no such device, one it does not support, a part or a setting the device does not have), the pairings and device updates that failed, and the times a Tuya device was not there to be given the time;
  - two devices on one address, a coordinator with no room, and a coordinator's own faults: any error its driver writes, but for a message it could not deliver, which is not the coordinator's fault. One breakdown is several lines, so the errors within a minute of the first are one;
  - two more counters of a Silicon Labs coordinator: messages it threw away as repeats, and ones it could not decrypt; and Zigbee2MQTT's own memory, from its health report.
- **Why a command failed, in each coordinator's words (since 0.33.10):** a Texas Instruments coordinator writes `MAC_NO_ACK`, `NWK_NO_ROUTE`, `MAC_CHANNEL_ACCESS_FAILURE`, `MAC_TRANSACTION_EXPIRED`, `BUFFER_FULL`, `TIMEOUT` and others where a Silicon Labs one writes sentences. Until then most of them were "other".
- **The first minute left out is Zigbee2MQTT's own start (since 0.33.10).** The broker says "online" to each that asks, so before, a restart of Home Assistant left out a minute too. Listening begins with Home Assistant and not at the first minute after it.
- **What can repeat all day is one event an hour** for each device: a command that is not sent, an address conflict and a coordinator's fault. Each is counted every time.
- **What is kept:** a count by the hour for each network and by the day for each device, 14 days; the newest 1,000 (300 before 0.33.7) commands that failed, devices that did not answer and devices that left, each with its time and the reason; and each device's present path.
- **Never kept:** a line of the log, since it can hold anything. A warning or error of a kind not counted keeps the part of Zigbee2MQTT that wrote it, with a count, 40 kinds at most.
- **Never in the download:** a device's address. Its name is hidden with the others when Share Names in Diagnostics is off ([STOR-21](Rulebook__18_STOR_Storage.md#stor-21-the-diagnostics-download)).
- **A repeated line is counted once:** Zigbee2MQTT does not publish a line identical to the one just before it, so its log file can hold more: on James's house on 29 December, 268 expired messages of one sleeping sensor in three hours of the log were 95 here, and each of the 22 other kinds was the same. At a log level above "info" it writes no counters and no routes, so the download gives the level.
- **Stopping:** taking the tick off stops the listening at once, and the counts are dropped at the next midnight, and the kept days ([STACK-28](#stack-28-network-health-on-the-page)) with them.

*Proof:* [`test_network_health_study.py`](../tests/test_network_health_study.py).

### STACK-27 Each Device's Route

**Since 0.33.3 (James, 28 December 2026), with Network Health ticked, Device Sentinel keeps each Zigbee and Z-Wave device's route to its coordinator, how strong each hop is, and when its router changed. The Routes section of the network's page shows it. It is there to see a router that changed and a route that is weak; nothing judges or alerts.**
- **Zigbee2MQTT:** the route is only in its network map, asked for when a person presses Read the Network Map ([STACK-13](#stack-13-what-device-sentinel-never-sends-to-a-stack)). A router's next hop is its active route to the coordinator, and an end device's is the router that lists it as its child. The strength of a hop is the link quality the receiving router measured. The answer can take several minutes; the page asks for itself again every 10 seconds meanwhile. A request with no answer says so after 10 to 60 minutes, by how many devices the network has, and the last routes stay.
- **A router that did not answer** is counted beside the reading, and the devices that connect through it keep their last known route.
- **ZHA:** read from what ZHA holds in memory, with nothing asked. ZHA reads its routers' tables itself, every few hours. Which devices are routers is read from each one's node descriptor (since 0.33.12): before, Device Sentinel asked the device itself, which has no such field, so no ZHA device was a router, each route stopped at its first router, and the page said that none connect straight to the coordinator.
- **A ZHA router that is gone (since 0.33.12):** ZHA keeps the last table of a router that stopped answering, for as long as it knows the router and across restarts. A router not heard for 24 hours is left out, with the devices it once listed, so an unplugged plug has no route and is no device's router. A route kept from an earlier reading goes with it, its own and each one that goes through it, once ZHA has read its routers again since Home Assistant started: after two days without power no router has been heard for a day, and each is there.
- **Z-Wave:** the route last used, from Z-Wave JS, each hop in dBm. A controller that gives no route gives none here.
- **Strength:** link quality above 200 is strong, 101 to 200 medium, 100 or less weak. Z-Wave above -73 dBm is strong, below -83 dBm weak.
- **A change:** the first router on a device's way is another than at the reading before. The newest 20 of each device are kept, each with when it was seen and when it was last read before. On Zigbee2MQTT a change is seen only between two maps.
- **The Routes section, in Simple and Advanced:** how many routes are known, of how many devices (since 0.33.11 without the coordinator, which ZHA and Z-Wave JS list with their devices and which has none), how many connect straight to the coordinator, Routers That Changed (the newest 20), and Weakest Routes (the ten whose weakest hop is lowest). In Advanced, Routers: each with the devices that connect through it and its own route. On a phone each row is a few lines, a heading in front of each.
- **A route that circles,** or is longer than 16 hops, is cut where it repeats.
- **Kept** while the box is ticked, and dropped at the next midnight once it is not. A device that has left Home Assistant is not shown. In the download routers are named as devices are, and never by address.

*Proof:* [`test_network_paths.py`](../tests/test_network_paths.py), [`test_library_fields.py`](../tests/test_library_fields.py), [`tools/panel_checks/check_network_routes.js`](../tools/panel_checks/check_network_routes.js).

### STACK-28 Network Health on the Page

**Since 0.33.3 (James, 28 December 2026), a Zigbee2MQTT network's page shows what [STACK-26](#stack-26-the-network-health-study) counts, in Simple and Advanced, while Network Health is ticked. Nothing on it is judged: no share is called good or bad.**
- **Without radio counters and with squares of their own ([STACK-31](#stack-31-what-went-wrong-for-any-coordinator)),** these charts are left out (since 0.33.10): they would only say what the coordinator does not tell.
- **Since 0.33.9 these charts are The Numbers by Day,** shut until a person opens them, under the bad spells ([STACK-30](#stack-30-bad-spells-and-this-week-against-the-last)), and Network Health comes first on the page, before the Response chart. Where the radio is not counted they stand as before.
- **A bar a day in each chart:** the share of the coordinator's messages that got no answer; since 0.33.7 how many messages it sent again, for every 100; and how many messages were lost on the way: from a device to the coordinator, from the coordinator to a device, or not collected by a sleeping device. Before 0.33.8 the first two were one bar, "its path was lost", under "Times a Device Could Not Be Reached": 78% of them on James's log were messages from the device. Pointing at a day lights it on each, and a sentence above gives its figures. Updates and the other changes around the network ([SIG-32](Rulebook__10_SIG_Signal.md#sig-32-what-changed-around-a-network)) are lines.
- **"Got no answer" is the first step only (since 0.33.8):** the coordinator to the router or device it speaks to directly. The page says so, and that what happens further along is not counted there.
- **For every 100 messages (since 0.33.7; James, 29 December 2026):** a busy day sends more, so a count alone would not compare one day with another. On James's log of 18 to 25 December, messages sent again were 33 to 52 for every 100 in a day, and 5 to 11% got no answer.
- **How often the air was busy (since 0.33.7):** in the day's sentence. It has a chart only once a day reaches 1 for every 100 messages: on James's house it was 2 to 8 times in some 20,000 messages, and a chart of that would look like trouble.
- **The days are kept as long as How Much History to Keep (since 0.33.7),** so that a change can be compared with the days before it ([SIG-31](Rulebook__10_SIG_Signal.md#sig-31-a-networks-response)). Before, they went after 14. A day is added up at the midnight that ends it, and again on the two after it, while all of its hours are there: the coordinator's last counters come after its midnight.
- **The same days as the Response chart above (since 0.33.7),** under the same range buttons, so a day stands under the same day. The days before the count began are shaded and say "not counted yet". A page with no Response chart has the range buttons here, once there are more than 14 days.
- **A day with nothing heard** says so and has no bar, so it is never read as a day with no trouble.
- **The log level comes first (since 0.33.11; James, 30 December 2026):** where it hides something counted here, the page opens with it, what is left out and where to change it, and a written recommendation says the same while Network Health is ticked ([REC-02](Rulebook__15_REC_Recommendations.md#rec-02-the-written-recommendations)). With a Silicon Labs coordinator that is "warning" and "error", since its counters and lost messages are written at "info". With another it is "error" alone. Before Zigbee2MQTT has named its coordinator, nothing is said.
- **A number that can't be had gives its reason:** a log level that hides it; or a coordinator that does not count its radio, since only Silicon Labs coordinators do.
- **Most Messages Lost:** the ten devices with the most messages lost from them, lost to them and not collected in the last seven days, with only the columns that have a number. Before 0.33.8 it was called Hardest to Reach.
- **ZHA and Z-Wave** have their Routes section and no charts yet: their counts wait for a tester's house.

*Proof:* [`test_network_health_page.py`](../tests/test_network_health_page.py), [`test_network_days.py`](../tests/test_network_days.py), [`tools/panel_checks/check_network_health.js`](../tools/panel_checks/check_network_health.js).

### STACK-29 A Network's Hours, Kept

**Since 0.33.8 (James, 30 December 2026), with Network Health ticked, what tells a network's bad hours is kept by the hour for as long as How Much History to Keep: "we can compare and show trends." What is not recorded cannot be compared later, so it is recorded a release before the page shows it ([STACK-30](#stack-30-bad-spells-and-this-week-against-the-last)). Nothing here judges.**
- **For each hour:** the messages the coordinator sent that were answered and that were not, the commands that failed, and the messages sent again. They are taken from the study ([STACK-26](#stack-26-the-network-health-study)) at midnight, and again for as long as it holds the hour, since an hour's counters come after it has ended.
- **What happened in it:** each device that rejoined and each router that went offline, with how many times, written down as it happens.
- **Since 0.33.10 also,** in a part of its own: the messages from the devices, the lines of the log, and the times the coordinator was lost or failed. The first two say that an hour was listened to when nothing went wrong in it. A release before it leaves that part out and keeps the rest.
- **A bad spell is worked out from these,** so it is as old as they are, and is not kept apart.
- **Small:** four numbers an hour, and four more since 0.33.10. James's 12 days are 31 KB, a year about 900 KB.
- **Why Zigbee2MQTT stopped:** when its log says the coordinator was lost in the 90 seconds around its stop, the restart reads "Zigbee2MQTT lost its connection to the coordinator and restarted" ([SIG-32](Rulebook__10_SIG_Signal.md#sig-32-what-changed-around-a-network)), and an outage "which lost its connection to the coordinator" ([UP-11](Rulebook__07_UP_Upstream_Outages.md)). James's did so twice in 12 days, minutes after his router's nightly restart.
- **Kept** while the box is ticked, and dropped at the next midnight once it is not. In the download each device goes by its name, never its address.

*Proof:* [`test_network_hours.py`](../tests/test_network_hours.py), [`test_network_days.py`](../tests/test_network_days.py).

### STACK-30 Bad Spells, and This Week Against the Last

**Since 0.33.9 (James, 30 December 2026), a Zigbee2MQTT network's page says first whether the network is quiet or in trouble, when it was in trouble before, what else happened then, and how this week compares with the last.** He saw it as a mock-up on his own log first: "this was definately worthwhile. The one advantage we have is that we store history, so we can not only present data from now, or from day's past, but we can compare and show trends." It is worked out from the kept hours ([STACK-29](#stack-29-a-networks-hours-kept)) each time the page asks, in Simple and Advanced. Nothing alerts.
- **A bad hour:** at least three times this house's own middle hour of the last 28 days got no answer, and never under 5%. An hour with fewer than 100 messages says nothing, and nothing is called bad before 24 hours are counted. The one house another tool measures against ([STACK-26](#stack-26-the-network-health-study)) is not used. On James's log of 18 to 30 December the middle hour was 3%, so an hour was bad from 9%: a third of them, in 25 spells.
- **A spell:** bad hours with at most one better hour between them.
- **One sentence:** "Quiet since ..." with the last spell, "In trouble since ..." while the newest hour counted is in one, or what it is waiting for. Nothing counted for three hours is said.
- **The squares:** an hour each, a row for each day, for 15 days; beyond that a day each, a column for each week, unless 14 Days is chosen. Four colors: usual, above it, bad, and very bad, from 20% or twice the limit. Usual is up to the house's middle hour, and since 0.33.11 up to 1% whatever that is, as the words round it: half of all hours are over the middle, so on James's house, whose middle was under 1%, half the squares were colored for nothing. A change to the network ([SIG-32](Rulebook__10_SIG_Signal.md#sig-32-what-changed-around-a-network)) outlines its square. Pointing at one, or pressing it, gives its numbers. An hour that comes twice when the clocks go back is both of them.
- **Most bad hours are from ... to ...:** hours of the day bad at least a quarter more often than the average hour, two together at least, once ten hours in a week or more were bad. Not said where they hold less than half of the bad hours.
- **Bad Spells:** the newest six and all on asking, each with its length, share, failed commands, the routers that Zigbee2MQTT called offline and the devices that rejoined five times or more, four of them by name.
- **What Keeps Turning Up:** a device that rejoined, or a router that went offline, in four hours or more, and inside spells more often than chance would give (under 1 in 100), once there are three spells. It and the bad hours of the day are of the last 28 days. The page gives the number chance would give, and says it does not show which causes the other.
- **This Week and Last Week:** the last seven days beside the seven before, for messages with no answer, bad hours, failed commands and rejoins, the last two for a day. Compared only when each week has three days counted.
- **Devices That Rejoined:** the ten that did the most, a day, this week and the week before. More often, or less, from three times and five a day; New where the week before had none. A week that ended before rejoins were counted says so.
- **Before and After Each Change** has a third row, the bad hours on each side ([SIG-31](Rulebook__10_SIG_Signal.md#sig-31-a-networks-response)).

*Proof:* [`test_network_spells.py`](../tests/test_network_spells.py), [`tools/panel_checks/check_network_spells.js`](../tools/panel_checks/check_network_spells.js).

### STACK-31 What Went Wrong, for Any Coordinator

**Since 0.33.10 (James, 30 December 2026: "not later. now. I want Z2m built out now. I want to show and detect everything it can."), a Zigbee2MQTT network's page tells what Zigbee2MQTT saw happen, whatever chip its coordinator has.** Only a Silicon Labs coordinator says how many of its messages got no answer, which the bad spells need ([STACK-30](#stack-30-bad-spells-and-this-week-against-the-last)). The rest is Zigbee2MQTT's own word. It shows in Simple and Advanced. Nothing here judges or alerts.
- **The squares, for a coordinator without those counters:** each hour counts what went wrong in it: failed commands, rejoins, routers that went offline, and faults of the coordinator. A coordinator that fails and is lost in one hour is one fault. Four colors: none, under 3, 3 to 9, and 10 or more; for a day, under 10, 10 to 49, and 50 or more. They are counts, and no hour is called bad. The days, the change marks and the range buttons are those of [STACK-30](#stack-30-bad-spells-and-this-week-against-the-last). An hour with nothing heard has no color.
- **A Silicon Labs coordinator never has them,** not even before its first counters: its page says that nothing is counted yet.
- **This Week and Last Week** and **Devices That Rejoined** as for the bad spells, for a coordinator that has none.
- **Routers That Went Offline:** this week, the week before and when last. Only Zigbee2MQTT's Availability tells it, so with that off the section says where to turn it on.
- **Why Commands Failed:** each reason, how often, on how many devices and when last, from the newest 1,000 events of 14 days.
- **Routers and Other Devices:** both side by side, with their messages a day, failed commands and rejoins of the last seven days. On James's log the 11 routers had 1 failed command and no rejoin in a week, and the 65 other devices 174 and 711: the trouble was at the ends of the network and not in its middle.
- **Busiest Devices:** the ten that sent the most messages in the last seven days, a day, and their share of all.
- **Latest Events:** the newest 10, and up to 100 on asking. The same thing said of the same device several times over is one row with how many times.
- **Zigbee2MQTT and Its Coordinator:** its own figures beside the week before, each with what it means, and only those with something in them.
- **What was not counted yet is said, and is not a zero:** a count that came with a later release has no week before until it has been kept that long.
- **A rate is by the hours listened to,** and never by fewer than 24, so an hour is not told as a day.

*Proof:* [`test_network_events.py`](../tests/test_network_events.py), [`tools/panel_checks/check_network_events.js`](../tools/panel_checks/check_network_events.js).
