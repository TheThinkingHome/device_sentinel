# Device Sentinel Images

The screenshots used in the [README](../../README.md) and the [wiki](https://github.com/TheThinkingHome/device_sentinel/wiki/Screenshots), with what each one shows. They are from a real house running Device Sentinel, except the Recommendations pictures added for 0.30.7, which show an example house so that all the new parts show at once.

To use one from the wiki, link to its raw address: `https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/<file name>`, with each space written as `%20`.

## Setting Up

### Device Page Full.png

Device Sentinel's own page in Home Assistant, under Settings > Devices and Services. The controls are the Maintenance Mode and Regenerate reports buttons. The sensors beneath them count what is wrong, and the diagnostic sensors count what is watched, learned and set aside.

![Device Page Full](./Device%20Page%20Full.png)

### Integration Settings Main.png

The configuration menu. Each entry opens one screen: Notifications and Daily Brief, Exclusions and Muting, Low Battery, Signal Strength, Freeze and Unavailable Detection, Wi-Fi, Advanced and Extended Diagnostics.

![Integration Settings Main](./Integration%20Settings%20Main.png)

### Integration Settings Exclusions and Muting.png

The Exclusions and Muting screen. Excluded integrations are set aside entirely. Muted integrations, labels and devices are still watched, but never reported.

![Integration Settings Exclusions and Muting](./Integration%20Settings%20Exclusions%20and%20Muting.png)

## The Dashboard

### Device Detail - Daily Brief.png

The Daily Brief tab: one calendar day at a time, with the Problem List worst first, its All, Open and Acknowledged chips, Repeat Offenders and What Happened. The status row across the top shows each bridge, the broker, the Wi-Fi network and Maintenance Mode.

![Device Detail - Daily Brief](./Device%20Detail%20-%20Daily%20Brief.png)

### Device Detail - Network Tab.png

The Networks tab on Advanced: What the Server Hears, the Wi-Fi networks around the server drawn against the Zigbee channels, with the network names blurred; then each network your devices report through, its status, its devices, those with a problem and its last outage.

![Device Detail - Network Tab](./Device%20Detail%20-%20Network%20Tab.png)

### Dashboard Battery Trends.png

The Battery Trends tab: every battery by maker and model, then the low cells, the falling cells with their weekly averages and time left, and the steady ones. Click a type to see only that type.

![Dashboard Battery Trends](./Dashboard%20Battery%20Trends.png)

### Dashboard Signal Trends.png

The Signal Trends tab: devices that keep dropping out, days when several devices had a bad day together, one bar per device against its own normal, and the unsteady and steady lists.

![Dashboard Signal Trends](./Dashboard%20Signal%20Trends.png)

### Dashboard Integrations.png

The Integrations tab: one row per integration with its standing, how many of its devices are watched, muted or set aside, its open problems and its outages over fourteen days. The key under the table says what each standing means.

![Dashboard Integrations](./Dashboard%20Integrations.png)

### Dashboard Integration Detail.png

An integration's own page: its devices with problems first, its outages over the last fourteen days, its bursts of updates, and any recommendation that names it.

![Dashboard Integration Detail](./Dashboard%20Integration%20Detail.png)

### Dashboard Devices.png

The Devices tab: every device Device Sentinel found, opening on the watched ones, with each one's type, integration, standing, problem, last report and freeze window. Click a type to narrow the list, or choose the devices with a problem, the muted, the excluded or the ones set aside, each with its reason.

![Dashboard Devices](./Dashboard%20Devices.png)

### Device Detail - Recommendations Open.png

The Recommendations tab with one card: the Wi-Fi channel overlapping a neighbour's network, and the clearer channel to move to. Each card has its Acknowledged box.

![Device Detail - Recommendations Open](./Device%20Detail%20-%20Recommendations%20Open.png)

### Dashboard Recommendations.png

The Recommendations tab from 0.30.7, most serious first and least serious last. The tab and the Active Recommendations button count the answers needed, so "Power Not Set (4)" is 4 answers for 25 devices.

![Dashboard Recommendations](./Dashboard%20Recommendations.png)

### Dashboard Recommendations - Power Not Set Selected.png

Power Not Set open, with two models selected. The bar reads "2 models selected, 18 devices", and one answer with Set selected sets them all. Each row can still be answered on its own.

![Dashboard Recommendations - Power Not Set Selected](./Dashboard%20Recommendations%20-%20Power%20Not%20Set%20Selected.png)

### Dashboard Recommendations - Check Power Typed Under Other.png

A card for power typed under Other before Device Sentinel asked whether it is a battery or wired. Each row shows what was typed, with a Battery and a Wired button and what each one does.

![Dashboard Recommendations - Check Power Typed Under Other](./Dashboard%20Recommendations%20-%20Check%20Power%20Typed%20Under%20Other.png)

### Dashboard Recommendations - Turn All On.png

Last Seen Sensor Switched Off open, with Turn All On above the rows. It turns on each sensor Home Assistant switched off and leaves alone one you switched off yourself.

![Dashboard Recommendations - Turn All On](./Dashboard%20Recommendations%20-%20Turn%20All%20On.png)

### Dashboard Recommendations - Type Not Set.png

Type Not Set open, one row a model, each with a box to select it.

![Dashboard Recommendations - Type Not Set](./Dashboard%20Recommendations%20-%20Type%20Not%20Set.png)

### Dashboard Recommendations - No Area Assigned.png

No Area Assigned open, one row a device, each with a box to select it.

![Dashboard Recommendations - No Area Assigned](./Dashboard%20Recommendations%20-%20No%20Area%20Assigned.png)

Each picture has a dark version, its name ending in " - Dark", and a version marked in purple with what is new, its name ending in " - New in 0.30.7" (" - New in 0.30.7 - Dark" for the dark one).

## A Device's Page

### Device Detail - Door Laundry Frozen.png

A device's page: a door sensor called frozen, its status bar showing the last report against its rhythm and its window, then its identity on the left and its two freeze rules on the right.

![Device Detail - Door Laundry Frozen](./Device%20Detail%20-%20Door%20Laundry%20Frozen.png)

### Dashboard Device Detail Identity.png

The Identity section: name, type, device ID, area, labels, maker, model, integration, how it connects, and its address, followed by the Power, Signal and Last seen groups, the wait rule and the mute buttons. A pencil marks what you can change.

![Dashboard Device Detail Identity](./Dashboard%20Device%20Detail%20Identity.png)

### Dashboard Device Detail Type Picker.png

The Type picker. Choose the device's type from the list, or put it in your own words; the answer covers every device of the same model.

![Dashboard Device Detail Type Picker](./Dashboard%20Device%20Detail%20Type%20Picker.png)

### Dashboard Device Detail Area Picker.png

The label picker open on a device page. Add an existing label, or type a new one and press Create and add. A mute by label takes effect without opening the settings.

![Dashboard Device Detail Area Picker](./Dashboard%20Device%20Detail%20Area%20Picker.png)

### Dashboard Device Detail Power Pencil Open.png

The power pencil open. Pick a common battery and how many, or Mains Powered, USB Powered, USB Direct to Server or PoE Powered, or use the Battery Notes library's answer.

![Dashboard Device Detail Power Pencil Open](./Dashboard%20Device%20Detail%20Power%20Pencil%20Open.png)

### Dashboard Device Detail Clone Hardware.png

The Same hardware row on a Bluetooth proxy's page. Two other integrations list the same hardware; each is named with its integration and why it is not watched.

![Dashboard Device Detail Clone Hardware](./Dashboard%20Device%20Detail%20Clone%20Hardware.png)

### Dashboard Device Detail Rhythm Chart.png

The rhythm graph: each day's longest gap, both rules' waits as dashed lines, the day that set the trimmed wait, days set aside, and a red dot where a gap ran past its window. Outages on the device's path are shaded in the background.

![Dashboard Device Detail Rhythm Chart](./Dashboard%20Device%20Detail%20Rhythm%20Chart.png)

### Battery Chart - Below Threshold.png

The battery history on a device's page: the level over 132 days with its smoothed line and usual bounce, the weekly readings above it, the low threshold as a dashed line, and the time left.

![Battery Chart - Below Threshold](./Battery%20Chart%20-%20Below%20Threshold.png)

### Dashboard Device Detail Signal Chart.png

The signal graph: each day's median and low end against the device's own normal and its bad-day line. A bad day is marked with a red dot.

![Dashboard Device Detail Signal Chart](./Dashboard%20Device%20Detail%20Signal%20Chart.png)

## A Real Frozen Sensor

The Door Laundry door sensor that stopped reporting on 20 November 2026, with notes added in magenta.

### Zigbee2MQTT - Door Laundry Still Online.png

Zigbee2MQTT's page for the sensor three hours after its last report: battery 100%, last seen 3 hours ago, and still online, since Zigbee2MQTT waits 25 hours before it calls a battery device offline.

![Zigbee2MQTT - Door Laundry Still Online](./Zigbee2MQTT%20-%20Door%20Laundry%20Still%20Online.png)

### Device Detail - Door Laundry Reporting.png

The sensor's Power, Signal and Reporting rows: a coin cell reading 100% at 3.005 V, its last report at link quality 168, and its last seen time.

![Device Detail - Door Laundry Reporting](./Device%20Detail%20-%20Door%20Laundry%20Reporting.png)

### Device Detail - Door Laundry Gaps.png

The Gaps, Last 14 Days table: the gap that began at 1:30 PM, and two earlier quiet spells of 1.7 hours that came back inside the window.

![Device Detail - Door Laundry Gaps](./Device%20Detail%20-%20Door%20Laundry%20Gaps.png)

### Device Detail - Door Laundry Signal.png

The sensor's signal chart: its link quality dropped at the start of November, three weeks before it stopped reporting.

![Device Detail - Door Laundry Signal](./Device%20Detail%20-%20Door%20Laundry%20Signal.png)

### Device Detail - Door Laundry Rhythm.png

The sensor's rhythm chart: on most days since July, its longest gap between reports was under an hour.

![Device Detail - Door Laundry Rhythm](./Device%20Detail%20-%20Door%20Laundry%20Rhythm.png)

## Sensors

### sensor.device_sentinel_bridge & _broker.png

The Bridge: Zigbee2MQTT and Broker: MQTT sensors with their attributes: the bridge's permit-join state and availability setting, and the broker's start time, uptime, cadence and threshold.

![sensor.device_sentinel_bridge & _broker](./sensor.device_sentinel_bridge%20&%20_broker.png)

## Repairs

### Repair Card Damaged Data File.png

A Repair card after Device Sentinel repaired a damaged data file. It says what was repaired and where the original is. Nothing is asked of you; Submit records that you read it.

![Repair Card Damaged Data File](./Repair%20Card%20Damaged%20Data%20File.png)

## Your Automations

### Event Automation Example.png

An automation built on Device Sentinel's events. When a presence sensor is reported frozen or unavailable, it power-cycles the sensor's plug and waits for device_sentinel_recovered; if the sensor doesn't come back in fifteen minutes, it raises a notification. A second trigger turns the plug back on if it has been off for a minute.

![Event Automation Example](./Event%20Automation%20Example.png)

## Banners

### device-sentinel-banner.svg

The Device Sentinel banner the overview shows. It turns dark or light with the reader's browser or system setting, on GitHub and on its Marketplace page (its HACS page before Home Assistant 2026.11). The README shows the same banner from xeazy.com.

![device-sentinel-banner](./device-sentinel-banner.svg)

### device-sentinel-banner-light.png

The Device Sentinel banner, light version.

![device-sentinel-banner-light](./device-sentinel-banner-light.png)

### device-sentinel-banner-dark.png

The Device Sentinel banner, dark version.

![device-sentinel-banner-dark](./device-sentinel-banner-dark.png)

## Other Pictures

Kept because the wiki, the dashboard, the Home Assistant forum or xeazy.com may link to them.

| File | What it shows |
|---|---|
| `Dashboard Detail Plug Master - Unavailable.png` | A plug's device page while it is unavailable. |
| `Device Detail Motion Bath - Frozen.png` | A motion sensor's device page while it is frozen. |
| `Device Detail Motion Bath - Good.png` | The same motion sensor's page while it reports normally. |
| `Device Detail Motion Bath - Trouble.png` | The same motion sensor's page in Advanced, with its rhythm charts. |
| `Door Laundry - What Happened.png` | The Daily Brief's What Happened table on 21 November 2026, as the laundry door came back after a Zigbee2MQTT bridge outage and a pairing window. |
| `HA Network - Step 1 Choose the Wi-Fi Interface.png` | Home Assistant's Network settings, choosing the Wi-Fi adapter. |
| `HA Network - Step 2 Open Wi-Fi.png` | Opening the adapter's Wi-Fi settings. |
| `HA Network - Step 3 Search Networks.png` | Searching for Wi-Fi networks. |
| `HA Network - Step 4 Set a Static Address.png` | Giving the adapter a static address. Shown by releases up to 0.32.6; kept for them. |
| `HA Network - Step 5 Choose the Network in Device Sentinel.png` | Choosing the network to watch in Device Sentinel's Wi-Fi settings. |
| `Signal Failing - Temperature Living Room.png` | A sensor's radio link against its own normal and its bad-day line. |
| `Text sizes compared - A and D.png` | Batteries With Problems at two text sizes, A (12 and 14 pixels) and D (13 and 15), from the review that chose the larger text. |
| `Z2M Availability Settings.png` | Zigbee2MQTT's Availability settings. |
| `device-sentinel-footer-dark.png` | The footer banner, dark version. |
| `device-sentinel-footer-light.png` | The footer banner, light version. |
| `Its-Way-Home.png` | Its Way Home on a device's page in 0.33.14, light: the route from a leak sensor to its coordinator. The devices are made up. |
| `Its-Way-Home-Phone.png` | The same route on a phone, where it runs down the page. |
| `latest_light_bars.png` | The What's New tab in 0.30.20, light, with its breaking changes and scroll bars. |
| `network_health_dark.png` | Network Health on a Zigbee2MQTT network's page in 0.33.10, dark: each hour of 18 to 30 December 2026 as a square. |
| `network_health_full_dark.png` | The same page from Network Health to The Numbers by Day, dark. |
| `plan_now_1400.png` | The What's New tab in 0.30.19, dark. |
| `usb_wifi_adapter.png` | A USB Wi-Fi adapter of the kind the Networks tab suggests for a server without one. |
| `wifi_setup_flowchart.svg` | Setting up Wi-Fi, as a flowchart, for the wiki's WiFi page. It turns dark or light with the reader's browser or system setting. |
| `whats-new-mockup.png` | The What's New tab's mock-up. |
| `whats_new_0_30_21_dark.png` | The What's New tab in 0.30.21, dark. |
| `whats_new_0_30_21_light.png` | The What's New tab in 0.30.21, light. |
| `whats_new_0_30_21_phone.png` | The What's New tab in 0.30.21, on a phone. |
