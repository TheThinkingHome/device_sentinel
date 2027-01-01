# Device Sentinel Rulebook: Device Identity (DEV)

*Version: rulebook, 1 January 2027, on Device Sentinel 0.33.17. Index and how the IDs work: [Main__Rulebook.md](Main__Rulebook.md).*

This section covers what a device is called, what kind of device it is, what powers it and how it connects. It also covers which other devices it is grouped with and what firmware it has run. How the battery itself is read and judged is under [BAT](Rulebook__09_BAT_Battery.md), and where the answers are stored is under [STOR](Rulebook__18_STOR_Storage.md). The Power Not Set, Type Not Set and Model With More Than One Type cards are under [REC](Rulebook__15_REC_Recommendations.md); the rest of the device page is under [DASH](Rulebook__14_DASH_Dashboard.md).

### DEV-01 A Device Is Never Shown as Its Id

**A device is never shown to a person as its 32-character registry id.** Each surface asks one place for a device's name.
- **The order it tries:** the name the person gave it; the integration's name for it; its make, model and MAC address where all three are known; its integration and MAC address; its integration and the last eight characters of its id.
- **The one exception:** the diagnostics download. It is for maintainers, is keyed by id, and gives the registry's own name, which can be empty.

*Proof:* [`test_naming.py`](../tests/test_naming.py), [`test_nameless_surfaces.py`](../tests/test_nameless_surfaces.py), [`test_fleet_invariants.py`](../tests/test_fleet_invariants.py).

### DEV-02 The Name a Device Has Today

**Each surface that shows a stored name, the brief and Repeat Offenders included, shows the name the device has today. It never shows the name the device had when the row was written. Only a device Home Assistant no longer knows is named by what it was called then.**

*Proof:* [`test_brief_wording.py`](../tests/test_brief_wording.py), [`test_name_today.py`](../tests/test_name_today.py).

### DEV-03 Long Names

**A device name is shown at most 60 characters long, with an ellipsis marking the cut. Two names that differ only after the cut read the same, and are listed as sharing a name.**

*Proof:* [`test_naming.py`](../tests/test_naming.py).

### DEV-04 Names in the Settings Lists

**In the Settings lists where a person picks devices, each device carries its integration's short name in brackets, "Kitchen Plug (zha)". That way the same hardware listed by two integrations can be told apart.**
- **Where:** the integration is added once, and each Settings list carries it, Low Battery and Signal included.
- **Elsewhere:** the brief and the dashboard keep the plain name.

*Proof:* [`test_exclusions.py`](../tests/test_exclusions.py), [`test_settings_list_names.py`](../tests/test_settings_list_names.py), [`test_plain_names.py`](../tests/test_plain_names.py), [`test_stale_picks.py`](../tests/test_stale_picks.py).

### DEV-05 Renaming a Device

**A device is renamed from its device page, through Home Assistant's own registry.**
- **A name already in use:** a name another device already shows, ignoring capitals, is held when the two could not be told apart: both in the same area, or either with no area ([REC-04](Rulebook__15_REC_Recommendations.md#rec-04-the-device-cards)). The page warns, naming the other device's area, and offers Change name or Save anyway. Since 0.29.4, a name used by a device in another area is saved without asking, as Home Assistant 2026.11 names devices for what they are and tells them apart by their area.
- **An empty name:** puts back the integration's name.
- **Hidden characters:** a name holding hidden or control characters is refused.
- **Emoji:** accents, single emoji, skin tones and country flags are welcome. An emoji joined from several, such as a family, the rainbow flag or the England flag, or one newer than Home Assistant's own character tables, is refused. A person who wants one renames the device on its Home Assistant page.

*Proof:* [`test_device_actions.py`](../tests/test_device_actions.py), [`test_hostile_names.py`](../tests/test_hostile_names.py), `check_device_actions.js`.

### DEV-06 What Powers a Device

**What powers a device comes from, in order: the answer given for that device, the answer given for its model, the Battery Notes library shipped inside Device Sentinel, then, since 0.30.17, the battery a Matter device reports, then, since 0.30.7, its own Zigbee coordinator. Otherwise it reads "Not known".**
- **A model's answer:** an answer entered on one device covers each device of the same model, meaning the same manufacturer, model and model ID exactly as Home Assistant reports them. The hardware version is left out. A device with no manufacturer or no model keeps its answer to itself.
- **A maker or model that stands for none (since 0.28.10):** "Default-Manufacturer", "Default-Model", "Unknown" and the like, compared without capitals, count as none: devices that share one are not the same hardware, so an answer on one covers only that one. An answer stored that way before belongs to the device that gave it. On a tester's house, four HomeKit accessories reported Default-Manufacturer and Default-Model. Tasmota's "Generic" counts as none, and so does a maker that names the chip, not the product: ESPHome reports a device built on a bare board as made by Espressif, with the board as its model, and on two testers' houses one board name covered a dryer sensor, a furnace monitor and a display, or a dimmer and audio boards. Since 0.28.12 the other chip makers ESPHome reports do too: Beken, Realtek and Lightning, as converted Tuya hardware reports, and Nordic Semiconductor. Raspberry Pi does not, since its own products report that maker. A device given its own project name keeps it as its model.
- **The Zigbee coordinator (since 0.30.7; James, 26 November 2026):** a device Zigbee2MQTT or ZHA reports as mains is Mains Powered, reported by that coordinator, and leaves Power Not Set. Only mains is taken: a battery or DC answer is left to the person, who must still name the battery. A device that reports a battery level is never taken as mains on the coordinator's word. Read again at most once a minute.
- **A Matter device's own report (since 0.30.17; James, 1 December 2026):** a Matter device paired straight to Home Assistant names its battery in its Power Source: by its common designation (1 is AAA, 29 is CR123A), its IEC or ANSI designation, or its replacement words when those are a designation alone ("AAA", "CR123A"). A count of 0, or none, is taken as 1: "We can't have 0 batteries. And that is what the pencil is for." Words that are a sentence ("Remove the back cover and replace the battery.") fill nothing, and neither does a device that reports no battery: a plug or lamp that says nothing is not mains. Only a battery Device Sentinel knows by name is taken. The row's icon is a cell, "Reported by the device through Matter". On a tester's house it named the HEIMAN "Smoke sensor(S1)", model 4102, CR123A, which Battery Notes' library does not list. Read again at most once a minute.
- **The library:** it is read-only and never downloaded while running. An installed Battery Notes is never read, linked or depended on.
- **The match:** the lookup is Battery Notes' own, because a match that is not certain is worse than "Not known" and a report to the library. One answer goes further:
- **A device that gives no hardware version (since 0.33.12; James, 30 December 2026):** the library lists some models only with a hardware version, and Battery Notes then has no answer for a device that gives none. Device Sentinel looks at each entry of the same maker and model, and of the same model ID where the entry names one. Where they all name the same battery and the same number of them, it is used; where two differ, one is marked MANUAL, or each is for a model ID the device does not give, there is no answer. It is asked last, after a Matter device's own report and the coordinator's. Of 318 devices the library lists with a version, 298 get an answer this way and 12 had one. The risk accepted: a version the library does not list may take another battery, and the pencil corrects it.
- **Bad entries:** a malformed library entry is skipped and the rest kept, with one warning naming the count. A device's own fields are read as text.

*Proof:* [`test_power_source.py`](../tests/test_power_source.py), [`test_matter_power.py`](../tests/test_matter_power.py), [`test_fleet_answers.py`](../tests/test_fleet_answers.py), [`test_recommendation_models.py`](../tests/test_recommendation_models.py).

### DEV-07 The Power Row

**The device page's Power row reads, for example, "2× CR2032", "USB Powered" or "Not Set", with an icon for where the answer came from and a pencil.**
- **The icons:** the library's icon is redrawn from Battery Notes' own, in light and dark, and opens the Battery Notes repository in a new tab. A person's answer carries Device Sentinel's shield.
- **The coordinator's icon (since 0.30.7):** a plug, whose hover reads "Reported by Zigbee2MQTT" or "Reported by ZHA".
- **Hovering:** it names the source. On a device covered by another device's answer it names that device, "Entered on Button Master Shower".
- **A model's answer:** an answer that covers a model reads "set on Button Master Shower, covers 4 devices of this model". The brief records where it was set: "power set to 2× AAA, for all 4 devices of this model, from its device page", or "from the Recommendations tab".
- **Where power is set:** on the device page, in the Recommendations tab's Power Not Set list, and from "Not Set" in Battery Trends' CELL column ([DASH-04](Rulebook__14_DASH_Dashboard.md#dash-04-what-simple-shows)). The battery problem row and the Daily Brief show it as plain text, with no icons.
- **In Simple:** an answer is read-only, in grey. A device with no answer reads "Not Set" there as in Advanced, a link that sets it.
- **Its own words:** "Not Set" and "Not known" are refused as a battery typed under Other.
- **The Type row:** it shows a person's answer the same way: the shield, the hover naming where it was entered, and the line saying which device set it and how many devices of the model it covers.

*Proof:* `check_power_row.js`, `check_device_page_layout.js`, `check_simple_dashboard.js`, `check_recommendations.js`, [`test_power_source.py`](../tests/test_power_source.py), [`test_action_source.py`](../tests/test_action_source.py), `check_device_type.js`, `check_not_set.js`.

### DEV-08 The Pencil's Choices

**The pencil offers AA, AAA, CR2032, CR2450, Rechargeable, CR123A, CR2, CR2477, CR1632 and CR2430, then Mains Powered, USB Powered, USB Direct to Server and PoE Powered, then Other with a text box.**
- **Quantity:** a quantity of 1 to 8 sits beside the battery choices.
- **Use the library:** "Use the library" clears this device's answer. Where its model has an answer, the button reads "Use the model's answer" instead.
- **Not offered:** there is no "Irreplaceable" or "Not Replaceable", and no "Mains" label until the mains power project ships. Switched mains is typed under Other (James, 26 November 2026). A UPS or battery backup is its own tick box, never a power choice ([DEV-20](#dev-20-ups-or-battery-backup)).
- **Battery or wired (since 0.30.7; James, 26 November 2026):** text typed under Other asks whether it is a battery or wired, on the device page and on the Recommendations tab, and is not saved until one is chosen ("Choose battery or wired."). Battery asks how many and is tracked as a battery. Wired asks no quantity and is judged as a mains device, the typed words kept as its name. Before 0.30.7 everything typed under Other was saved as a battery with a count of 1, so "UPS" made a device a battery device. Such an answer, whose words name no battery Device Sentinel knows (any one word such as AA, LR44 or CR2032 is enough), is listed on Check Power Typed Under Other until answered ([REC-04](Rulebook__15_REC_Recommendations.md#rec-04-the-device-cards)), and treated as a battery meanwhile.
- **Text under Other:** it is tidied to single spaces, and refused if empty, over 40 characters, or holding hidden or control characters. Text that means USB Direct to Server, whatever its capitals, reads as that choice from the moment it is saved.

*Proof:* `check_power_row.js`, [`test_power_source.py`](../tests/test_power_source.py), [`test_hostile_names.py`](../tests/test_hostile_names.py).

### DEV-09 Sending a Battery to Battery Notes

**After a battery type is added or changed, a button opens Battery Notes' New Device form, filled in.**
- **Where:** on the device page, in Simple and Advanced and after "Not Set" there, or in the Recommendations tab's Power Not Set list.
- **The form:** it is titled "[Device]: <manufacturer> <model> (<model ID>)". A correction uses the same form, and Battery Notes' author reviews each entry by hand.
- **Not offered:** for a wired choice, one typed under Other included; for an answer that says exactly what the library says; or for a device with no manufacturer or model.

*Proof:* `check_power_row.js`, [`test_power_source.py`](../tests/test_power_source.py).

### DEV-10 A Device's Type

**Device Sentinel works out each device's type. With nothing matched it reads "Not Set", never a guess, in Simple and Advanced alike, and "Not Set" opens the way to set it ([DASH-04](Rulebook__14_DASH_Dashboard.md#dash-04-what-simple-shows)).**
- **The order:** a known model; its role on its network; an appliance integration; its own entities; and last, a role read from the device itself (a printer, an ESPHome device or Bluetooth proxy, a Zigbee router, a Z-Wave repeater, a hub).
- **The person's answer:** the answer from the pencil wins and covers each device of the model.
- **Putting the answer back:** the button that puts Device Sentinel's own answer back reads "Use what its entities say" where the entities gave it, "Use Device Sentinel's answer" where a known model or a role gave it, and "Use the model's answer" where its model has an answer.
- **Where it shows:** as a row on the device page, and as a column and filter on the Devices tab, in Simple and Advanced. Once set it is read-only in Simple.
- **The words "Not Set":** a person cannot give them as a type of their own, nor "Not known".
- **Why:** the point is comparing hardware of one kind across brands and versions.
- **Diagnostics:** they list each device's entities by domain, device class and category, without their readings.

*Proof:* [`test_device_type.py`](../tests/test_device_type.py), [`test_device_type_roles.py`](../tests/test_device_type_roles.py), [`test_diagnostics_entities.py`](../tests/test_diagnostics_entities.py), `check_device_type.js`, `check_simple_dashboard.js`.

### DEV-11 The Type List

**The types are Appliance, Bluetooth Proxy, Button, Camera, CO Alarm, Cover, Dashboard, Door/Window Sensor, ESPHome Device, Fan, Hub, IR Remote, Leak Sensor, Light, Lock, Matter Bridge, Motion Sensor, Multi Sensor, NAS, Plant Waterer, Plug, Presence Sensor, Printer, Router, Siren, Smoke Alarm, Soil Sensor, Switch, Temperature Sensor, Thermostat, Thread Border Router, Thread Router, UPS, Vacuum, Valve, Vibration Sensor, Voice Assistant, Z-Wave Controller, Z-Wave Repeater, Zigbee Coordinator (ZHA), Zigbee Coordinator (Zigbee2MQTT) and Zigbee Router, then Other.**
- **ESPHome:** an ESPHome device is typed by its entities. One with a Bluetooth adapter under it is a Bluetooth Proxy, and ESPHome Device is the last resort.
- **Multi Sensor:** it reports motion with temperature, humidity and light, all four.
- **Which type wins:** a device with a vacuum entity is a Vacuum, ahead of its camera. One with a cover and a lock is a Cover. One with a remote entity and no media player is an IR Remote. A device of ge_home, geappliances, home_connect or miele is an Appliance.
- **Words under Other:** words typed under Other that name a listed type, in any case or spacing or by an earlier name (ZHA Coordinator, Zigbee2MQTT Coordinator, Z2M Coordinator, Z-Wave Coordinator, RF IR Remote), are saved as the list's name.

*Proof:* [`test_device_type.py`](../tests/test_device_type.py), [`test_device_type_roles.py`](../tests/test_device_type_roles.py), [`test_type_list_names.py`](../tests/test_type_list_names.py).

### DEV-12 Types Where Devices Are Compared

**Battery Trends and the Devices tab each sort and filter by type.**
- **Choosing a type:** from the list at the top, it narrows the whole page to that type, "Not Set" included. On the Devices tab it combines with each of its chips ([DASH-12](Rulebook__14_DASH_Dashboard.md#dash-12-finding-a-device)).
- **A type in a row:** it is a link. Pressing it narrows the page to that type, the same as choosing it from the list, in Simple and Advanced. A row with no type reads "Not Set", which sets it ([DASH-04](Rulebook__14_DASH_Dashboard.md#dash-04-what-simple-shows)).
- **A device not watched:** on the Devices tab's Excluded and Set aside chips, one Device Sentinel does not watch and knows no type for reads "Not Watched" in grey, with nothing to press. The Type filter there offers "Not Watched" in place of "Not Set", so "Not Set" holds only watched devices with no type.
- **By Model:** it counts by type, and lists each type with its count where a model's devices disagree.
- **Each page its own:** each page keeps its own type choice; switching tabs never carries it over.

*Proof:* [`test_type_columns.py`](../tests/test_type_columns.py), `check_type_filters.js`, `check_not_set.js`.

### DEV-13 How a Device Connects and Its Addresses

**A device's page says how it connects, from its integration's declared class, in six approved phrasings.**
- **An example:** "Through the maker's cloud. It stops reporting if their servers or your internet go down."
- **Left out:** the Connects row is left out for a device that reports changes on the local network as they happen, as most do.
- **Addresses:** each address has its own row named by its kind: MAC Address, Zigbee Address, Bluetooth Address, UPnP ID, Z-Wave Node and, for a Matter device, Serial Number.

*Proof:* `check_connects_line.js`, `check_tab_addresses.js`, [`test_device_page.py`](../tests/test_device_page.py).

### DEV-14 Model Groups

**Devices of the same maker, model and hardware version form a group, with firmware shown inside it.** Two models of one name on different hardware are different hardware.
- **Names:** the model id names the group where the device gives one, and the model name is what a person reads.
- **No product named (since 0.28.11):** a maker or model that stands for none ([DEV-06](#dev-06-what-powers-a-device)), a placeholder or a chip maker with its board as the model, forms no group: unrelated hardware would share one.
- **No firmware given:** the device stays in its group, shown as "not given".
- **No hardware version given:** the device joins its model's only given version. Where the model gives several or none, it stands with the others that give none.
- **Using the data:** a group's data is recorded and shown before anything is judged on it, and the owner decides how each use of it is built.

*Proof:* [`test_model_groups.py`](../tests/test_model_groups.py).

### DEV-15 Firmware History

**A device's firmware version is recorded once it has held ten minutes, so a version that flickers back at a restart is never recorded.**
- **Checking:** each minute after the startup grace.
- **Keeping:** firmware history is kept for the How Much History to Keep setting's days, and the current version always stays.
- **Zigbee2MQTT's own version is not firmware (since 0.32.12):** Zigbee2MQTT gives its own version, "Zigbee2MQTT 2.14.4", for a device that reports none. It is never recorded or shown as the device's firmware, and the start removes it from histories an older release wrote. Before, each update of Zigbee2MQTT read as a firmware update of those devices: it started their Log-Normal Percentile again, measured their battery's scale again, and named their models as running different versions.
- **After an update:** a recorded update has the battery's scale measured again (see [BAT](Rulebook__09_BAT_Battery.md)).
- **On the device page:** Advanced shows the version now and when it was first seen, "1.00.69, first seen Sep 25, 10:39 AM". Simple never shows it. Since 0.33.0 the version opens the firmware history where there is more to show; before, the versions were listed in the row.
- **The firmware history (since 0.33.0; James, 26 December 2026):** a pop-up, newest first, with DATE, WHAT, VERSION and BEFORE: the versions this device has run, and the updates of what it reports through. A device that gives no version of its own reads "Not known" and opens the updates of its coordinator, hub or Zigbee2MQTT.
- **Update lines on the graphs (since 0.33.0; James, 26 December 2026):** a purple line on the battery, signal, response and rhythm charts, on the day of each update, so a change in the device can be seen beside it. Solid for the device's own firmware, dashed for what it reports through. The first version recorded is no update. Updates on one day share a line, solid where one is the device's own. Pointing at a line says what was updated, from and to which version, and when ([DASH-24](Rulebook__14_DASH_Dashboard.md#dash-24-what-a-line-on-a-chart-is); until 0.33.2 a name stood above the chart where there was room); the day's values, the table's UPDATES column and the firmware history name each. The charts end yesterday, so an update made today is in the history at once and on the charts tomorrow; the Response card has today. Advanced only, but for the Response card.
- **Other changes on the same lines (since 0.33.5):** a change to the network that is no update, such as its Zigbee channel or a router that left, has the same dashed line and is told in the same box ([SIG-32](Rulebook__10_SIG_Signal.md#sig-32-what-changed-around-a-network)). It is not in the firmware history pop-up.
- **What a device reports through:** its Zigbee2MQTT coordinator, that coordinator's firmware as Zigbee2MQTT reads it, and Zigbee2MQTT's own version; its ZHA coordinator or Z-Wave controller, where Home Assistant shows it as a device; or its hub. Zigbee2MQTT's versions and its coordinator's firmware are recorded from 0.33.0 on, for as many days as How Much History to Keep has. A coordinator that Home Assistant shows as a device has its own history, which goes back further; the same update read a second time through Zigbee2MQTT within a day is not told twice.
- **Only what changed is named:** a version with several parts, "core: v3.4.7 / zigbee: 20261208", is told by the part that moved, "zigbee 20261208".
- **Shown, never judged:** the lines change no rhythm, threshold or alert, and a fault reading them leaves the page without the lines, never without the page.

*Proof:* [`test_firmware_hold.py`](../tests/test_firmware_hold.py), [`test_model_groups.py`](../tests/test_model_groups.py), [`test_device_page_firmware.py`](../tests/test_device_page_firmware.py), [`test_firmware_lines.py`](../tests/test_firmware_lines.py), [`check_firmware_lines.js`](../tools/panel_checks/check_firmware_lines.js), `check_device_page_layout.js`, `check_simple_dashboard.js`.

### DEV-16 What the Diagnostics Say About Hardware

**The diagnostics download names what the hardware is, not only how it behaves. It gives each device's manufacturer, model, model id and hardware and software versions, and a block naming the house's stacks, its MQTT broker if one runs, and each router integration. These are read live when the file is downloaded and stored nowhere.**
- **Each entry's source and state (since 0.29.3):** each integration entry in the block gives how it came to be and whether it is switched off, so an ignored discovery reads as one, not as a second integration that failed to load.

*Proof:* [`test_infrastructure.py`](../tests/test_infrastructure.py).

### DEV-17 Why a Tasmota Device Restarted

**Since 0.28.5, Device Sentinel records why and when each Tasmota device restarted, from its Restart Reason and Last Restart Time sensors, and shows it. It explains a gap and never decides one.**
- **Found:** by the sensors' unique ids, ending `_status_restart_reason` and `_last_restart_time`, whatever the entities are named.
- **Recorded:** Tasmota sends both once, each time the device connects. Each restart is a reason with its time; the newest 10 are kept. A time within two minutes of the last one recorded is the same restart, since Tasmota works out the time from its uptime, and the recorded time follows the newest reading, so small drifts never add up to a restart that did not happen; a reason that arrives after its time corrects that restart, within 10 minutes of it. A new reason paired with the last restart's time, which the time sensor still holds until the new time arrives, is the next restart's, and waits for its time rather than rewriting why the last restart happened. A time before 2020, from a device whose clock was never set, is no reading.
- **Shown:** in Advanced, in the device page's Reporting group, "Last restart: Exception, Nov 8, 4:00 AM", with the earlier restarts folded under it. Simple does not show it. Device Telemetry lists every restart, newest first.

*Proof:* [`test_tasmota_restarts.py`](../tests/test_tasmota_restarts.py), `check_status_readings.js`.

### DEV-18 A Child Device's Name and Area

**Since 0.29.4, a child device is named and placed the way Home Assistant shows it.**
- **Its area:** a child device with no area of its own is in its parent device's area, as Home Assistant 2026.9 and later places it. The Problem List, the Daily Brief, the notifications, the dashboard and the No Area Assigned card all read it so.
- **Its name:** a child device with no area of its own is named after its parent, "Power strip Socket 1". A child device in an area of its own is named alone, "Socket 1". A child whose own name already begins with its parent's is not named twice.
- **Renaming it:** the rename box starts from the child's own name, and a name typed with the parent's in front is saved without it, since Home Assistant adds the parent's name itself. A rename is checked against other devices with the parent's name in front, as it will be shown. Since 0.29.5 renaming or moving the parent checks each such child too, and moving a child into an area of its own checks it by its own name ([DASH-10](Rulebook__14_DASH_Dashboard.md#dash-10-confirmations-and-refusals)).
- **On its page:** the Area row says whose area it is in, "Kitchen, from Power strip". The area picker's first choice, for every child device whose parent has an area, reads "Same as Power strip (Kitchen)" and puts it there without asking, and the brief says "set to its parent's area, Kitchen". Choosing an area gives the child one of its own, and it is then named alone.
- **Why:** Home Assistant names a child for its part and adds the parent's name where the child has no area of its own, so two power strips' "Socket 1" read apart.

*Proof:* [`test_child_devices.py`](../tests/test_child_devices.py), [`test_devices_sharing_a_name.py`](../tests/test_devices_sharing_a_name.py).

### DEV-19 Notes

**Since 0.29.5, each device has a Notes row on its page, for the person's own words about it.** "Previously the terrace door sensor in the guest room", or "Put in service on 10 October 2025".
- **Where:** last in the Identity section's first group, before Power, in Simple and in Advanced. Empty until a person writes one; nothing suggests what to write and no card asks for one.
- **Writing one:** a pencil, as for the name, opens a box of up to 500 characters on one line, with Save, Clear and Cancel. A character that cannot be shown, a line break among them, is refused, as in a rename ([DEV-05](#dev-05-renaming-a-device)), and so is a note over 500 characters; the old note stays.
- **Where it is kept:** in the answers file ([STOR-20](Rulebook__18_STOR_Storage.md#stor-20-the-answers-file)), so a Data Trim keeps it, and so does excluding the device. It goes once the device has left Home Assistant and its held record is gone, as a power answer does.
- **The brief:** writing, changing or clearing a note is a house event, "note added, from its device page", without the words.
- **The download:** the words are never in it, since a note can hold anything; each device says only whether it has one ([STOR-21](Rulebook__18_STOR_Storage.md#stor-21-the-diagnostics-download)).

*Proof:* [`test_device_notes.py`](../tests/test_device_notes.py), [`tools/panel_checks/check_device_notes.js`](../tools/panel_checks/check_device_notes.js).

### DEV-20 UPS or Battery Backup

**Since 0.30.7 (James, 26 November 2026, 09:10 to 09:17; asked for by Walter and Tim), a wired device's page has a "UPS or Battery Backup" tick box under Power, for that one device.**
- **Why its own line:** a UPS is where a device is plugged in, not what powers it. A plug on a UPS still runs on mains, and a USB device charging from one still runs on USB, so Powered By keeps one answer per model ([DEV-06](#dev-06-what-powers-a-device)) with no exception. As a power choice, the last answer on any device of a model would turn the others to it without a word.
- **Where:** shown only while the device's power is mains, USB or PoE. A battery device, or one whose power is not known, cannot be ticked. A tick on a device whose power later turns battery is kept but not shown.
- **Kept** in the answers file, by device, as a mark and never as words; it goes once the device has left Home Assistant and its held record is gone, as a note does ([DEV-19](#dev-19-notes)).
- **What it changes:** nothing yet. It records the fact, which the mains power project will read as the device's backup mark.

*Proof:* [`test_backup_power.py`](../tests/test_backup_power.py), [`tools/panel_checks/check_power_row.js`](../tools/panel_checks/check_power_row.js).

### DEV-21 Its Way Home

**Since 0.33.3 (James, 28 December 2026), while Network Health is on ([STACK-26](Rulebook__08_STACK_Stacks.md#stack-26-the-network-health-study)), a Zigbee or Z-Wave device's page shows its route to the coordinator: each router on the way, and how strong each hop is.** It shows in Simple and in Advanced, so a person can see a changed router or a weak hop.
- **The route is drawn (since 0.33.14; James, 31 December 2026: "it should also name the type for someone like me analyzing someone elses data"):** a picture for each device on the way, the device itself first and outlined, with its type, its name as a link to its page, and what went wrong with it. Before it was a line of words, which a tester could not read: it did not show which two devices a signal was between.
- **Between each two devices:** an arrow with the signal of that link, "Weak, 68", or in dBm for Z-Wave. Strengths are worded as in [STACK-27](Rulebook__08_STACK_Stacks.md#stack-27-each-devices-route): strong is green, medium blue, and weak red and dashed, so the color is never the only sign. A link nobody measured says "No reading".
- **The end:** the coordinator or the controller, with its network's name as a link. A route that stops short of it ends in "Not known", and a router Home Assistant has no device for says so.
- **What went wrong, over seven days:** its drop-outs ([SIG-16](Rulebook__10_SIG_Signal.md#sig-16-short-drops-recorded), long ones too), how often it stopped reporting with nothing to explain it, as Repeat Offenders counts it ([BRIEF-09](Rulebook__13_BRIEF_Daily_Brief.md#brief-09-repeat-offenders)), and how often it rejoined, on Zigbee2MQTT and, since 0.33.15, ZHA; and what is wrong now: unavailable, frozen or never reported. "No drop-outs" where there were none. Rejoins are red from 10.
- **The pictures:** one for each type on the list ([DEV-11](#dev-11-the-type-list)), from Material Design Icons, the set Home Assistant draws with. A type in the owner's own words has a plain box, and "Type not set" a question mark.
- **Across, staggered or down:** with no router between, the two pictures stand level. With one to three, and room for it, they stand high and low by turns, with the line and its arrow drawn from one to the next (since 0.33.17; James, 1 January 2027: level pictures with a word between them did not look joined). On a phone, or with more than five devices, the route runs down the page.
- **Where it stands:** in the second column beside Identity, under the rhythm where there is one, in Simple and in Advanced (since 0.33.17).
- **When it was read** is under it, with a link to the network's page and what the numbers are: which end of the scale is better, and, since 0.33.15 (a tester, 31 December 2026), that each is one reading and not an average.
- **Its router's changes:** the first router on the way is the one compared. The newest six are listed under the route, with their times, and each is a teal dotted line on the device's charts, which says from which router to which, when it was seen, and when it was last read before that ([DASH-24](Rulebook__14_DASH_Dashboard.md#dash-24-what-a-line-on-a-chart-is)).
- **A router's page** also lists the devices that connect through it, each with the strength of its hop.
- **Not read yet:** a Zigbee2MQTT device says its route is known only from the network map, with a link to the network's page. A ZHA or Z-Wave device with nothing known has no section.
- **Nothing judges:** a weak hop or a changed router is shown, never alerted.

*Proof:* [`test_network_paths.py`](../tests/test_network_paths.py), [`test_way_home_and_rejoins.py`](../tests/test_way_home_and_rejoins.py), [`tools/panel_checks/check_way_home_picture.js`](../tools/panel_checks/check_way_home_picture.js), [`tools/panel_checks/check_network_routes.js`](../tools/panel_checks/check_network_routes.js).

### DEV-22 Why Its Commands Failed

**Since 0.33.7 (James, 29 December 2026), while Network Health is on ([STACK-26](Rulebook__08_STACK_Stacks.md#stack-26-the-network-health-study)), a Zigbee2MQTT device's page says how many of its commands Zigbee2MQTT reported as failed in the last 14 days, and why.** It shows in Simple and in Advanced, and only on a device that had one.
- **The reasons are Zigbee2MQTT's own,** read from its log ([STACK-26](Rulebook__08_STACK_Stacks.md#stack-26-the-network-health-study)): no answer in time, not acknowledged, no route, delivery failed, air busy, coordinator full, not collected (since 0.33.10), or another. Each has a row with how often, what it means and the latest.
- **It is not the Response card's count.** Zigbee2MQTT reports a command that got no reply within its own wait, whoever sent it; the Response card goes by whether the device did what Home Assistant asked ([SIG-30](Rulebook__10_SIG_Signal.md)). A device can carry out a command and have its reply lost, so "no answer in time" says so. On James's house all 328 failures of nine days were of that kind.
- **Where the newest 1,000 events of a network no longer hold a failure,** the number still counts it, and its reason is not shown.
- **Nothing judges.**

*Proof:* [`test_network_days.py`](../tests/test_network_days.py), [`tools/panel_checks/check_failed_commands.js`](../tools/panel_checks/check_failed_commands.js).

### DEV-23 A Device Zigbee2MQTT Could Not Set Up

**Since 0.33.8 (James, 30 December 2026), while Network Health is on ([STACK-26](Rulebook__08_STACK_Stacks.md#stack-26-the-network-health-study)), a device's page says when Zigbee2MQTT last failed to set it up, and what to do.** Zigbee2MQTT tells a device what to report when it joins and at each start. One that sleeps through it may never report its battery.
- **From its log:** "Failed to configure", three tries at each start. It goes when Zigbee2MQTT says it has set the device up, or after 14 days with no new failure.
- **What to do:** wake the device and press Reconfigure on its page in Zigbee2MQTT.
- **In Simple and Advanced.** Nothing judges.

*Proof:* [`test_network_days.py`](../tests/test_network_days.py), [`tools/panel_checks/check_failed_commands.js`](../tools/panel_checks/check_failed_commands.js).

### DEV-24 What Zigbee2MQTT Counted of a Device

**Since 0.33.10 (James, 30 December 2026), while Network Health is on ([STACK-26](Rulebook__08_STACK_Stacks.md#stack-26-the-network-health-study)), a Zigbee2MQTT device's page has what Zigbee2MQTT counted of it in the last seven days, beside the seven before.** Its messages a day; how often it rejoined, went offline, left the network, got a new address or shared one; the messages lost from it, lost to it and not collected; the commands that failed or were not sent; and the other messages it did not answer, such as a reading after a reconnect or the time of day.
- **Only the rows with something in them,** and no section where there is none.
- **The week before** shows once it has three days, and says "Not counted yet" for what was not counted then ([STACK-31](Rulebook__08_STACK_Stacks.md#stack-31-what-went-wrong-for-any-coordinator)).
- **In Simple and Advanced.** Nothing judges.

*Proof:* [`test_network_events.py`](../tests/test_network_events.py), [`tools/panel_checks/check_network_events.js`](../tools/panel_checks/check_network_events.js).
