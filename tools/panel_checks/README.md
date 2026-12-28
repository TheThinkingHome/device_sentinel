<!-- File: tools/panel_checks/README.md, Version: 0.33.3 (2026-12-28) -->
# Panel Checks

The dashboard is JavaScript, which pytest cannot run. These checks load
`custom_components/device_sentinel/frontend/panel.js` into a simulated
browser (jsdom), answer its WebSocket calls with replies captured from
the integration, paint each tab, and check what it draws. Each file
holds the checks for one subject, named for it (since 0.23.19; they
were named for the release that wrote them, which said when a check was
written rather than what it proves).

| Where | File | Checks | What it proves |
|---|---|---|---|
| Every tab | `check_tab_addresses.js` | 31 | each tab's own address, Classification's old address opening the Devices tab, the Problem List's opening the Daily Brief, and the dashboard opening on the Daily Brief |
| Every tab | `check_back_links.js` | 19 | back links to the exact page a view was opened from, and Print beside the ⋮ menu |
| Every tab | `check_controls_band.js` | 20 | the controls in a band above the tabs, and tabs that read as tabs |
| Every tab | `check_tab_row.js` | 11 | on a narrow or zoomed screen the open tab scrolled into the tab row's view, at either end; a refresh of the same tab leaving the row where the person put it; a row wide enough never moving; a row not yet laid out tried again at the next paint |
| Every tab | `check_more_menu.js` | 26 | the ⋮ menu at the top right, in place of the gear: Send Brief, Regenerate Reports and Settings, Send Brief greyed with its reason when no target can take the brief, the note saying what happened, and the menu closing on a press elsewhere or Escape |
| Networks | `check_wifi_adapter_card.js` | 108 | the Wi-Fi adapter card at the top of the Networks tab: its four cases, "Networks (1)", Yes and where it goes, No folding it and Show opening it, a kept No, a refused No, the empty tab, and no card where the server reports none |
| Every tab | `check_clock.js` | 26 | times and dates follow the viewer's Home Assistant profile as Home Assistant stores it, never the browser: 12 or 24 hours, the order of day and month, "use system locale" following the language, Home Assistant's own time zone and day whatever the profile or browser says, Home Assistant's language when nothing is saved, the profile read again when it changes, English words, and a device page on 24 hours |
| Every tab | `check_tables_hold_columns.js` | 17 | every table pinned, so filters and sorts leave the columns still, and a table on a narrow screen as wide as each of its columns needs, measured column by column |
| Every tab | `check_words_whole.py` | 56 | the Settings page opened out is no wider than a phone; in a real browser at 360 and 390 pixels, and on a phone turned from its side, in Simple and Advanced, each word of each heading and cell fits inside its column, in every table on show, on each tab and on a device's page with its battery weeks |
| Every tab | `check_stale_tab.js` | 35 | a tab left open across an update: no error from the new copy, a line offering a reload, and its glow |
| Every tab | `check_release_line.js` | 11 | the release running at the foot, in Simple and Advanced, linked to its notes, with Talk to the Developers beside it |
| Every tab | `check_type_filters.js` | 40 | types on Battery Trends, Devices and Recommendations (a device that names no product kept a row of its own when a type is chosen), a type in a row as a link that narrows the tab and Not Set to set one, a type set from a card saying so, and no "null" on a quiet day |
| Every tab | `check_not_set.js` | 17 | "Not Set" for a type, an area or a battery: a link that sets it in place on the Devices tab, Battery Trends and the device page, saved with where it was pressed, and "Not Watched" on the Devices tab's Excluded and Set aside chips for a device not watched, offered under its own words in the Type filter |
| Every tab | `check_acknowledged_rows.js` | 21 | an acknowledged row fades to 75% but its tick and "Acknowledged", with the hover, on the Daily Brief's Problem List, a past day's problems with nothing to press, and the Recommendations cards; a whole card ticked from its heading, closed, leaves the count and comes back when opened; the Maintenance Mode button's words |
| Every tab | `check_no_stray_words.js` | 56 | no "null" or "undefined" drawn on any tab, in Simple or Advanced |
| Integrations | `check_integrations_tab.js` | 60 | the Integrations tab's columns and buttons in both views, its chips and recommendations, and the Devices tab's columns in Simple and Advanced |
| Networks | `check_networks.js` | 51 | the Networks tab after Integrations in Simple and Advanced, its columns in each, a network's page with its counts, sensors and settings in Simple, and its coordinator, 30 days of outages, signal health and pairing in Advanced, Turn it on from the page, a count opening the Devices tab on those devices, and the other tabs drawing when the Networks answer fails; no Signal Health on a network with no signal readings; Wi-Fi waiting for its router integration |
| Networks | `check_empty_networks.js` | 30 | an empty Networks tab, in Simple and Advanced, saying why from the server's Wi-Fi scan: no Supervisor and a router instead, no adapter with a USB adapter, its chips, its photo and the four steps, an adapter off or not connected with the four steps and their pictures from the repository, an adapter connected with where to choose the network, and an older server's answer with only the first line |
| Networks, a device's page, Recommendations | `check_radio_channels.js` | 53 | the radio chart first on Advanced's Networks tab at its own width, thin lines, one shape for a channel's networks within four points, a name over each channel's networks with the rest counted, the Zigbee channels 11 to 26 along the top with the ones in use in colour, red where the overlap is bad, the house's own in its own colour, a bar per Zigbee network, the red key only when something is red, why no Wi-Fi is drawn, no chart in Simple or with nothing to draw, a 0.29.5 answer still painting; the Radio Channel row and its warning in Advanced only; Networks the Server Hears and the channel card on the Wi-Fi page, its Acknowledged tick sending the card's own key and a ticked card staying, faded; Thread Channels on the Matter page; the channel card on the Recommendations tab, a ticked one leaving the count |
| A network's page, more | `check_network_page_extras.js` | 55 | the Open buttons for a network's own page and its app, the Availability notice's button, its devices, makeup, offenders, firmware, Wi-Fi changes and radio noise, outage patterns with their one sentence used twice, Yes it is expected and Stop expecting this, the logbook button, the same cards on the Recommendations tab, the expected outages on the Integrations tab, and a refused button saying why |
| The internet's page | `check_internet.js` | 32 | the Internet row on the Networks tab and its page: what tells Device Sentinel, its outages, and what became unavailable in the last one, in Simple as in Advanced |
| Battery Trends, a device's page | `check_battery_question.js` | 38 | the question about a battery's rise, the battery card's dated weeks and its rows on a phone |
| Every tab | `check_help_above_tables.js` | 14 | a table's help above it, on every tab and page, in Simple and Advanced |
| A network's page | `check_network_health.js` | 26 | Network Health: today and the day under the pointer in a sentence, the share of the coordinator's messages with no answer, paths lost and messages not collected by day, a day with nothing heard, the reason when a number can't be had, before the first count, a phone's width, and Hardest to Reach with only the columns that have a number |
| A network's page, a device's | `check_network_routes.js` | 33 | the button that reads Zigbee2MQTT's map (not asked until pressed, reading, refused, waiting, never came), routers that changed, the weakest routes, the routers in Advanced, Z-Wave in dBm, and Its Way Home on a device's page with its router's changes as lines on its charts |
| Daily Brief | `check_repeat_offenders.js` | 12 | the Repeat Offenders table, and the devices on MQTT's page that ride the broker, under Also on the Broker and Outages, Last 14 Days |
| Every tab | `check_simple_dashboard.js` | 60 | Simple and Advanced: the setting opens the dashboard, the switch holds while the page is open and through a hidden tab, Simple's tabs, its device page with Not Set to set an unanswered Type or Power, a set value in grey, no Labels row and a label's mute pointing to Advanced, no Rename, no Trimmed Maximum button, no turn-on buttons and no Firmware row, its battery chart with the time left, and no Mute by label anywhere; Device ID kept in Simple while the Model ID and address rows are Advanced's, and no note at the foot of the page |
| Recommendations | `check_recommendations.js` | 60 | the opening line and its count, which agrees with the tab and the button and reads Nothing to recommend right now at zero, the Slow Reporting Devices card, the switched-off cards' Turn on chips, Battery Voltage Switched Off among them, each saying it was pressed on the tab, a tick on each row, the count on the tab, the top band and each card's title, and a card that stays open after a tick, and the area, name and model type set in each card's rows, a move that would share a name held for Save anyway |
| Recommendations | `check_recommendation_steps.js` | 30 | a new install's steps: the steps card first, headed with the step and the day and opening with what the steps are for, the five steps with the current one's words and what is left, a finished one Done, an empty one with nothing to do, a waiting one with its day; a held card neither drawn nor counted; a step's tick sending the step and a skipped one ticked; Show all recommendations and the line that takes it back, for an admin only; the steps reading the same in Simple and Advanced; a house without steps, or an older server, drawing as before |
| Recommendations | `check_recommendation_models.js` | 12 | the cards whose answer covers a model, one row per model: the maker and model with its device count, one chooser and one tick for them all, its devices listed when opened, a device with no model on its own row, and the title counting models and devices |
| A device's page, Recommendations | `check_after_a_restart.js` | 37 | how a device's model is read after a restart: the After a restart row with its three choices, the one in use highlighted and a device with no model unable to set it, the notes Back after a restart? and Frozen since a restart? with their counts and buttons, It's Back alone and with the model set, the row and note in Simple, and the two Recommendations cards with one row a model, the button that sets it and where it was pressed |
| Battery Trends, Signal Trends | `check_learning_screens.js` | 21 | the tabs on a new install: the box that says when trends start, why there is a wait, what works from the first day and how far along the house is; Signal Trends' Still Learning list with each device's signal, days and start, alone before any device has its days and under the regular page after; Battery Trends' plain headline and "learning" rates; no box once trends start |
| Recommendations | `check_firmware_card.js` | 17 | the Firmware and Software Updates card: each update of a device that has several on its own line with its own tick, one row a model with what is behind, its devices linked to their Home Assistant pages with the version each is on, the Zigbee2MQTT words with a link to its panel where one is in the sidebar, a tick a row, and a device that names no model as a row of its own |
| Recommendations | `check_exclusion_card.js` | 18 | the card that recommends excluding a newly seen integration, and Send to Battery Notes after a type is saved from the Power Not Set card |
| Devices | `check_classification_sources.js` | 16 | Settings in the ⋮ menu, the date beside "As of", the Devices tab's Watched, Excluded and Set aside chips with each one's STANDING, Classification's old address opening Set aside, and Simple without Set aside |
| Devices | `check_integration_names.js` | 4 | the INTEGRATION column shows and sorts by the integration's name, its link keeping the id |
| Every tab | `check_device_links.js` | 7 | a device's name opens a page that is there: its page here when Device Sentinel has one, Home Assistant's own device page for any other device still in Home Assistant, plain words for one removed from it, in the Daily Brief's tables, MQTT's Also on the Broker and a network page's hardware |
| Daily Brief | `check_problem_list.js` | 29 | the Problem List at the head of the Daily Brief: its REASON and DETAILS columns, their colours, and REASON sorting worst first; one tab, its sections Problem List, Repeat Offenders and What Happened, today's list with its filters, ticks and mutes, a past day's to read only and kept through a device page, today again from another tab or the tab pressed, a late answer never drawn over another tab, today's list kept when the rest fails, the old address, the notification card's link opening today while the same address handed back keeps the day, and a never-reported device's SINCE reading "discovered" with the time |
| Integrations | `check_no_hardware_integrations.js` | 12 | an integration with no hardware of its own on the Integrations tab, and a summary led by the All chip's total |
| Integrations | `check_no_hardware_pages.js` | 18 | its page, and a helper's, naming the devices it adds entities to |
| A device's page | `check_device_page_layout.js` | 62 | the page's order and its four groups (Power, Signal, Reporting, Actions), the Notes row closing the first group and the Radio Channel row after the addresses, the Firmware row with its history or one line for one version, live values, sensor links, both rule charts, headings in Title Case, Previous and Next from every page that lists devices (staying in the table or list pressed, stepping to set-aside and excluded devices with a page here and passing by those without, grey after a reload), and the device cards, which say where each answer was given, and Last seen carrying its day when it is not today |
| A device's page | `check_device_actions.js` | 66 | rename, area with No area asking first, a search box over 8 or more areas or labels that narrows the list as you type and takes the first one left on Enter, a move that would share a name asking first with Move anyway, labels with the one that mutes drawn lit by its id (a comma in its name included), Last Seen and the sensors turned on from the page, saying so, mute buttons showing only the device's own mutes, a refused write, and excluding one device |
| A device's page | `check_device_notes.js` | 19 | the Notes row in Simple and Advanced: last in the first Identity group before Power, empty by default, the pencil, Save, Clear and Cancel, one line of up to 500 characters, and a refused note keeping the old one |
| A device's page | `check_names_and_mutes.js` | 17 | names, the Last seen fallback and inherited mutes, on the page and the Problem List |
| A device's page | `check_power_row.js` | 46 | the Powered by row: its words and icons, the shield naming the device an answer was set on, the pencil, an answer saying it came from the page, and the report to Battery Notes; Battery last replaced beside it |
| A device's page | `check_node_status.js` | 15 | the Z-Wave status row: the node's status, red when dead, any other reading as not known yet, a switched-off sensor with its button, which says it was pressed on the page, and no row for other stacks |
| A device's page | `check_hub_pages.js` | 42 | a hub's page and the pages of the devices it controls, and a hub and a device judged by its hub in the Devices tab's STANDING; a Tado bridge's page naming Tado, never Lutron, and saying why a device's alert waits |
| A device's page | `check_device_type.js` | 31 | the Type row, an answer saying it came from the page, and the Devices tab's Type column and filter |
| A device's page | `check_same_hardware.js` | 16 | the Same hardware row and the Type row's clear label |
| A device's page | `check_removed_days.js` | 21 | a day removed by hand: any bar pressable in Advanced for a person who may act, the removal's warning and the question to count it again, nothing sent before the answer, the removed day in its own colour at its height and never hatched or grey, the keyboard, a refusal under the charts, and nothing to press in Simple or for a viewer |
| A device's page | `check_status_readings.js` | 9 | a Z-Wave controller's status with when it began, shown in Simple only when it is not Ready; a Tasmota device's last restart and reason with the earlier ones folded under it, in Advanced only |
| A device's page | `check_rhythm_rules.js` | 16 | both freeze rules on the rhythm chart, the rule in use, a swatch on every legend, and Use the 14-Day Trimmed Maximum only while the Log-Normal Percentile is in use |
| A device's page | `check_rhythm_words.js` | 19 | "learning" for a window not yet learned, a device judged by its connection, gaps rather than silences, "1 day", the LEARNED column in plain words, and the line where the 42-day chart stood while it counts again, naming why when it is known |
| A device's page | `check_real_device.js` | 6 | a page built by the server from a real mains plug's history |
| A device's page | `check_device_not_speaking.js` | 11 | what the page says when the device is not speaking |
| A device's page | `check_judged_by_line.js` | 22 | a device never judged for freezing: Judged by its hub, with a link to the hub, or Judged by its connection, in place of the window, the wait rule and the learning line, on its page and the Devices tab |
| A device's page | `check_connects_line.js` | 4 | the Connects line, after Integration, absent where nothing is declared |
| A device's page | `check_mutes_shown.js` | 10 | mutes named on the page, the Devices tab and an integration's page, which counts them as the Integrations tab does |
| A device's page | `check_dated_histories.js` | 4 | a skipped day breaks a chart's line |
| A device's page | `check_status_bar.js` | 16 | the status bar: green within the rhythm, yellow past it, red when frozen, gray for unavailable with "Unavailable since" (with the date when it went on an earlier day) and the bar stopped when the device went, and no NaN from a time that cannot be read; and Its Rhythm's line under the wait rule, the button at its own width, chart titles at 16px and room between the charts |
| A device's page | `check_device_page_text.js` | 24 | the page reads at one size: secondary text at 14px, the heartbeat line plain, sensor names in the page's font, and other tabs unchanged; the Identity table lines up under its heading and its group names read at its size |
| Every tab | `check_text_sizes.js` | 60 | the text sizes of 0.30.13: rows and buttons 15px, small help, column headings and their sort buttons 13px, chips, "As of" and the header labels 14px, Bank counts and chart axes 12px, no grey paragraph with a size of its own, a device's page at 15px, and the printout unchanged |
| Devices | `check_device_finders.js` | 55 | the Devices tab's search, Area and Label filters, an area in a row as a link that narrows the list, its Excluded chip, information only, and Set aside chip, each chip's own choices, the known type of an excluded device, the page a name opens, and an integration's page with the Integrations tab's five buttons, lit when on and undone by a second press, saying whether its history is still kept, and wording and counting its devices as the Devices tab does |
| Battery | `check_battery_steps.js` | 9 | how a battery reports, "Battery reports in" on its page in Advanced, and on Battery Trends |
| Battery | `check_battery_weeks.js` | 78 | five weekly averages, a model's pace as the slowest to the fastest of its other cells, an accelerating cell's sentence and no knee, a cell above twice the threshold not judged, the weekly columns, a battery that may run low soon under Batteries to Watch, each other battery under Other Devices, with Not set where none is known, and a summary whose parts add up |
| Battery | `check_battery_future.js` | 44 | the device page's Future view: the expected fall as a shaded range, drawn as Simple's chart is, and today's reading kept clear of the word "today" |
| Battery | `check_battery_chart.js` | 26 | the weekly bars and the fitted line only at 30 and 14 days, no straight line beside an accelerating cell's curve, and the smoothed line broken by more than three days with no reading, never by a rise not counted as a new battery |
| Signal | `check_short_drop_outs.js` | 19 | a device with short drop-outs, on its page, on Signal Trends and in the Daily Brief's own section, and its Short drop-outs row |
| Battery | `check_battery_change_line.js` | 12 | the old battery's curve on the history chart, the Future view and Simple's chart, with the green line where the battery was changed or charged |
| A device's page | `check_wifi_address.js` | 11 | a Wi-Fi device's IP Address and Access Point, and devices sharing one address on the Recommendations tab |
| Signal | `check_signal_trends.js` | 26 | Signal Trends' rows add up: THIS WEEK, BEFORE THIS WEEK and CHANGE, the caption's fixed wording, and no "+0" or "-0.0"; VARIANCE and BAD-DAY THRESHOLD |
| Signal | `check_signal_chart.js` | 14 | the Signal chart on a device's page: RSSI named, the railed-day rings in the legend, and "recording began" inside the chart, above the plot area and clear of every line |
| What's New | `check_whats_new.js` | 80 | the What's New tab: on the row after an update with its version, hidden by the tick or the setting and still opened by its address, in Simple too; the heading with its since and the tick on one line, the note at the foot, the boxes in their columns, one line per release, the breaking changes inside the What's New box and counted in its title, or the chip saying none, How to help, the welcome on a new install with its paragraphs and wiki links, the four ways to talk to the developers, each showing every text field of its GitHub form in order and filling it, no dropdown on the page, the title asked for, the attachments and their downloads, the folded study switches and Share Names, two-line text boxes, the More at each box's foot, the download, a long message shortened, and the footer's link opening the page hidden or not |
| A device's page | `check_battery_low_at.js` | 12 | the Low at row under Battery level: the line the battery is judged by, its own or its type's; Advanced's pencil sending a whole percentage, or none to go back to the type's; a refusal under the row; Simple showing the row only when the line is the device's own |
| Every tab | `check_live_refresh.js` | 26 | Live: two presses of Refresh within half a second keep the page live, reading again when there is something new, at most every 5 seconds, never while someone types, and stopping on a press, on a past day of the Daily Brief and when the page is left |
| Recommendations | `check_other_power.js` | 9 | words typed under Other as a battery or a wired source: the chooser asks which, a wired answer sends no quantity, and Check Power Typed Under Other answers each device, each answer saying what it does |
| Recommendations | `check_recommendation_chips.js` | 18 | the Open, Closed and All chips: the tab opening on Open, Closed at full strength, All with the acknowledged ones faded, each chip's count, and the tab's count the Open count |
| Recommendations | `check_recommendation_order.js` | 24 | most severe first, each card drawn on its own, a missing day read as unknown, cards counted rather than rows, rows answered together, and Turn All On on a switched-off card |
| A network's page | `check_reporting_gaps.js` | 12 | the Reporting Gaps section of an integration that reports on a schedule, and the words on how Tado's devices are judged |
| A device's page | `check_response_note.js` | 17 | why a device's commands are not timed: the Response card with its reason and, where a house could help, an invitation; one line on the integration's page; none for a cloud or polled integration; figures instead of the note when timed; nothing in Simple |
| A device's page, a network's | `check_response_card.js` | 43 | the Response card: missed and slow of those sent, how often it fails and how often its network's other devices do, the week in a sentence, a bar a day, the day under the pointer, which light and the latest six in Advanced, few commands, none and learning, and a network's card with its Worst Offenders |
| A device's page | `check_chart_lines.js` | 12 | each line on a device's charts saying what it is beside the pointer, at a mouse's reach and a finger's, no more than four at once, and nothing stray wherever the pointer is |
| A device's page | `check_firmware_lines.js` | 33 | the purple lines of firmware updates on each chart, what each says, and the firmware history |
| Battery | `check_battery_today.js` | 23 | today's high, low and current reading on the battery chart and its columns |
| Settings | `check_settings_page.js` | 31 | the Settings page from the ⋮ menu: six headings, each closed until clicked, Save saving every change made on the page and only those, on the real page the server sends |
| Recommendations | `check_simple_recommendations.js` | 3 | Simple showing every recommendation Advanced shows, drawn and counted, and the emailed brief's link opening its card |
| Recommendations | `check_switch_on_to_watch.js` | 5 | the Switch On to Watch card: each row's button naming the sensor it turns on, and Turn All On sending only what Home Assistant switched off |
| Networks, a device's page | `check_thread_role.js` | 26 | the Thread role: a Matter device's role, what it carries, its best link and the Matter map link in Advanced; the Matter page's Thread counts, border routers and routers; the Networks tab's Thread line; a missing or damaged map leaving the rest drawn |

2443 checks in 88 files, as of 28 December 2026 (0.33.3).

## Running Them

The build container's setup script installs jsdom, and the gate runs
every check here against the tree it is gating. By hand:

```
NODE_PATH=/home/claude/jsdom/node_modules node tools/panel_checks/check_tables_hold_columns.js
```

`check_words_whole.py` lays the page out, which jsdom cannot, so it
runs the panel in Google Chrome or Chromium through Playwright, and says
SKIP where neither is installed:

```
python3 tools/panel_checks/check_words_whole.py
```

Each check reads the repository's own `panel.js` unless a path to
another is passed as the first argument. `npm ci` in this folder
works as well, if jsdom is wanted beside the checks: the lockfile pins
jsdom and everything it pulls in.

## The Replies They Read

`payloads.json` comes from a four-device test house built by
`capture_test_house.py`. `payloads_fleet.json` comes from the committed
reference fleet in `tests/fleets/`, anonymized, through
`capture_reference_fleet.py`, because widths and volumes only show on a
real house. To capture again, copy the script into `tests/`, run it
with pytest, and delete the copy. Never commit replies captured from
the private archive's real files: they carry real device names.

A harness has to behave like Home Assistant's router. A tab click moves
the address and waits for Home Assistant to hand the panel a new route,
so a harness that never sets `panel.route` shows tabs that never paint.
