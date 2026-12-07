[![Stars](https://img.shields.io/github/stars/TheThinkingHome/device_sentinel?label=Stars&color=41BDF5&logo=github&logoColor=white&style=flat)](https://github.com/TheThinkingHome/device_sentinel/stargazers)
[![Active Installs](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.device_sentinel.total&label=Active%20Installs&color=41BDF5&logo=home-assistant&logoColor=white)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/analytics.yml)
[![Rank](https://img.shields.io/endpoint?url=https%3A%2F%2Fgist.githubusercontent.com%2FTheThinkingHome%2F6ee88798694fd6030d13e67ff64bd6df%2Fraw%2Fdevice_sentinel_rank.json)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/analytics.yml)
[![Version](https://img.shields.io/github/v/release/TheThinkingHome/device_sentinel?label=Version&color=41BDF5)](https://github.com/TheThinkingHome/device_sentinel/releases/latest)
[![License](https://img.shields.io/github/license/TheThinkingHome/device_sentinel?label=License&color=41BDF5)](../LICENSE)

<img alt="Device Sentinel. Finds the devices that have stopped reporting." src="https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/device-sentinel-banner.svg">

# Device Sentinel

[![Tests](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/test.yml?branch=main&label=Tests)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/test.yml)
[![Validate](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/validate.yml?branch=main&label=Validate)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/validate.yml)
[![Lint](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/lint.yml?branch=main&label=Lint)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/lint.yml)
[![CodeQL](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/codeql.yml?branch=main&label=CodeQL)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/codeql.yml)
[![Breakage Radar](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/breakage_radar.yml?branch=main&label=Breakage%20Radar)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/breakage_radar.yml)

**Your dashboard cannot tell a quiet device from a dead one. Device Sentinel can, and it catches failing batteries and dropping radio links before they take your smart home down.**

To install Device Sentinel, get help or report an issue, see the [README](../README.md).

&nbsp;
&nbsp;

![A door sensor that stopped reporting: it usually reports about once an hour, and Device Sentinel calls it frozen after 2.4 hours of silence](https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/Device%20Detail%20-%20Door%20Laundry%20Frozen.png)

&nbsp;
&nbsp;

## The Blind Spot

Home Assistant only reacts to what your devices tell it. When a device quietly dies, Home Assistant doesn't blink. The last value reported stays on your dashboard forever. Nothing turns red. Nothing throws an error.

* A freezer sensor drops off the mesh. Your dashboard shows a comfortable -18°C while the food inside slowly thaws.
* A door sensor dies while the door is closed. Your security automations happily believe that door is secure, indefinitely.
* The batteries in your smart lock have been draining for a month. Nothing warns you until you are standing outside, locked out.

It happened in our own laundry room on 20 November 2026. The door stood open, and Home Assistant said it was closed. The sensor had last reported at 1:30 PM. Device Sentinel reported it frozen at 3:54 PM. Three hours later, Zigbee2MQTT still showed it online, because it waits 25 hours before it calls a battery device offline.

![Zigbee2MQTT at 5:29 PM with the door open: battery 100%, last seen 3 hours ago, still online](https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/Zigbee2MQTT%20-%20Door%20Laundry%20Still%20Online.png)

The early warning signs are usually there, in battery levels and radio signal data, but nobody acts on them, because a battery reading of 20% means "two weeks left" on one device and "dead this afternoon" on another. 

## The Solution

Device Sentinel doesn't guess. It watches how often each device *actually* reports and learns its unique rhythm. 

There are no watch lists to maintain and no arbitrary timeouts to assign. A chatty motion sensor earns a tight window and is reported within minutes if it goes dark. A twice-a-day rain gauge earns a generous window and is left alone. 

Device Sentinel applies the same logic to your batteries and radio links. A radio link is judged against the baseline *that specific device* normally holds. A battery is judged three ways: against the low threshold you choose for its type, by how fast it is draining, and, for a 3 V lithium cell, by its voltage, which falls before its percentage does. 

If a battery is projected to reach empty inside your chosen horizon, say thirty days, Device Sentinel reports it before it reaches your low threshold.

### What It Catches

| Problem | Why you care |
|---|---|
| **Frozen** | Silent while still showing a healthy value. Your automations are acting on a dead reading. |
| **Unavailable** | Home Assistant knows it's gone. You probably don't. |
| **Short drop-outs** | Becomes unavailable for a few minutes and recovers, again and again. One alert, not dozens. |
| **Never reported** | Devices that have never sent a reading, including ones that died before you installed Device Sentinel. |
| **Low or falling battery** | Warned while you can still act, before it reaches your low threshold. |
| **Weak or stuck signal** | Links degrade before they fail. |

![A door sensor's battery over 132 days: falling about 1.5 points a week, now under its 15% threshold, with about 5 to 7 weeks left](https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/Battery%20Chart%20-%20Below%20Threshold.png)

![The same device's radio link against its own normal and its bad-day line](https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/Signal%20Failing%20-%20Temperature%20Living%20Room.png)

## What You Get

**Zero-Config Monitoring From Day One**
Device Sentinel watches the devices in Home Assistant from the moment you install it. Non-hardware entries (like Sun or the Marketplace) and disabled devices are automatically ignored, and hardware that two integrations both list is watched once.

**One Unified Problem List**
Every fault lands in one Home Assistant to-do list. A device that is both frozen and low on battery is one line, not two. Tick the item to acknowledge it, and it stops making noise on your phone while staying on the list until it recovers.

**One Alert When a Coordinator, Broker, Hub or Wi-Fi Network Goes Down**
When a coordinator, broker, hub or Wi-Fi network goes down, every device that depends on it goes quiet. Device Sentinel reports the one failure you can fix, rather than giving you sixty separate alerts for sixty silent devices. When it comes back, Device Sentinel gives each device time to rejoin, then reports only the ones that didn't. A house with two or more Zigbee2MQTT bridges gets this for each bridge on its own, so one bridge going down never takes the blame for the devices on another. A Tado or Lightwave hub works the same way: one "Hub down" alert, and when the hub comes back, its devices get 30 minutes to reconnect before any alert is sent.

![The Networks tab: the Wi-Fi networks the server hears beside the Zigbee channels, and each network with its devices and last outage](https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/Device%20Detail%20-%20Network%20Tab.png)

**A Dashboard in Your Sidebar**
The daily brief, the problem list, battery and signal trends, and each device's own page, one click apart. Every device has a type, such as Leak Sensor, Plug or Camera, so you can look at all your door sensors at once, and a recommendations tab lists what you can set right there. After each update, a What's New tab shows what changed, breaking changes first, and lets you report a problem or share your house's data without leaving Home Assistant. Administrators only.

**Alerts That Respect Your Evening**
Live push notifications are sent for real faults, and quiet hours keep your phone silent overnight. A daily brief, delivered by email or push on your schedule, summarizes what happened and highlights devices that keep failing for no clear reason.

Every screen and setting is explained in the [wiki](https://github.com/TheThinkingHome/device_sentinel/wiki).

![The Daily Brief tab: today's Problem List, worst first, with Repeat Offenders and what happened since midnight](https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/Device%20Detail%20-%20Daily%20Brief.png)

## Installation

Device Sentinel is in the Home Assistant Marketplace, and in HACS before Home Assistant 2026.11. It needs Home Assistant 2026.5 or newer.

[![Open Device Sentinel in your Home Assistant's Marketplace, or in HACS before 2026.11.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=TheThinkingHome&repository=device_sentinel&category=integration)

### Home Assistant 2026.11 and Newer

1. Go to **Settings > Marketplace**, search for **Device Sentinel**, and open it.
2. Select **Install**, then **Install** again in the dialog.
3. If the setup page doesn't open on its own, go to **Settings > Devices and Services > Add Integration** and search for Device Sentinel. If Home Assistant needs a restart first, a repair under **Settings > System > Repairs** restarts it for you.

### Home Assistant 2026.5 to 2026.10

1. Open **HACS**, search for **Device Sentinel**, and open it.
2. Click **Download**, then **Restart Home Assistant**.
3. Go to **Settings > Devices and Services > Add Integration** and search for Device Sentinel.

### First Steps

Device Sentinel works with its defaults from the start. Two steps on day one make it far more useful:
1. Open the integration settings and configure **Notifications and Daily Brief**.
2. Open the Recommendations tab on the Device Sentinel dashboard. Where a card lists a device whose Battery, Last Seen or Z-Wave status sensor is switched off, turn it on so the integration has data to learn from. Signal and battery voltage sensors are listed when you switch the dashboard to Advanced.

![The Device Sentinel device page in Home Assistant, with its controls and sensors](https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/Device%20Page%20Full.png)

It takes time to learn your house. Freeze detection arms after a week, signal baselines settle after three weeks, and a battery is judged falling after four weeks of readings.

## Settings

Device Sentinel's settings are designed to be set once and forgotten. For complete details, see the [Wiki Configuration Guide](https://github.com/TheThinkingHome/device_sentinel/wiki).

![Device Sentinel's configuration menu in Home Assistant](https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/Integration%20Settings%20Main.png)

| Section | What it controls |
|---|---|
| **[Notifications and Daily Brief](https://github.com/TheThinkingHome/device_sentinel/wiki/Notifications-and-Daily-Brief)** | Where your instant alerts go, your quiet hours, when the Daily Brief is generated and sent, and whether device names in the daily brief open their pages on the dashboard. |
| **[Exclusions and Muting](https://github.com/TheThinkingHome/device_sentinel/wiki/Exclusions-and-Muting)** | Manage the hardware you want ignored. *Exclude* integrations that provide useless data (like mobile apps). *Mute* devices to stop alerts while keeping their history. |
| **[Low Battery](https://github.com/TheThinkingHome/device_sentinel/wiki/Low-Battery)** | Set the low threshold for each battery type (alkaline, lithium and other, rechargeable), and your "Days Till Low Warning" horizon. |
| **[Signal Strength](https://github.com/TheThinkingHome/device_sentinel/wiki/Signal-Strength)** | Define what constitutes a "bad signal day" by adjusting how far a signal must drop below its own normal baseline. |
| **[Freeze and Unavailable Detection](https://github.com/TheThinkingHome/device_sentinel/wiki/Freeze-Detection)** | Set how much grace a device gets beyond its own rhythm before Device Sentinel reports it frozen, and which devices are muted for freeze or for unavailable. |
| **[Wi-Fi](#wi-fi-outage-confirmation)** | Watch your server's wireless adapter and optionally confirm an outage with device availability. |
| **[Advanced](https://github.com/TheThinkingHome/device_sentinel/wiki/Advanced)** | Storage, history and maintenance-window settings, whether the dashboard opens in Simple or Advanced, whether What's New appears after an update, Keep Settings After Removal, and the Data Trim tool. |
| **[Extended Diagnostics](https://github.com/TheThinkingHome/device_sentinel/wiki/Extended-Diagnostics)** | Whether names are shared in your diagnostics download, and hardware data you volunteer to help build support for new routers and coordinators. |

## Wi-Fi outage confirmation

Open Device Sentinel's configuration and select **Wi-Fi**. Choose the SSIDs to watch. Any access point broadcasting the chosen SSID is enough for that network to be considered visible, regardless of signal strength. The host still scans once a minute; the settings below do not change the scan rate.

| Setting | Default | What it does |
|---|---|---|
| **Confirmation Delay** | 60 seconds | Minimum time since the first valid observation of continuous absence. Existing values (30 to 120 seconds) are kept. |
| **Minimum Consecutive Missed Scans** | 3 | Number of valid scans missing the same SSID. Both this and the delay must be met. At a minute per scan, three observations span about two minutes after the first miss. |
| **Outage Confirmation Mode** | SSID only | Choose whether the radio observations need device evidence as well. |
| **Minimum Unavailable Devices** | 1 | In a device confirmation mode, the number of associated devices that must newly become unavailable. |

- **SSID only**: use the radio observations alone. This is the default for existing installations as well.
- **SSID + device availability**: wait for the required number of associated devices to become unavailable. An SSID without enough usable associated devices cannot declare a radio outage in this mode.
- **SSID + device availability (when available)**: apply the same check if enough devices provide reliable evidence; otherwise use the radio observations alone. For example, with a threshold of two and two reliably available devices, no outage is declared while either stays available. If fewer than two devices provide usable evidence, the mode falls back to scans alone.

The two device modes open a device threshold form and then one device picker per SSID. Pick always-on Wi-Fi devices that reliably report availability to Home Assistant and that you know are on that network. Device Sentinel doesn't infer SSID membership from router trackers. A device must have been observed available with a recent report and must have a new, explicit unavailable state during the absence. Muted or excluded devices, disabled devices, known sleeping ESPHome devices, and unknown, restored, or stale readings do not confirm a failure. Integrations that do not expose sleep reliably cannot be detected automatically; do not select sleeping or roaming devices as evidence.

One empty scan is provisional. A second consecutive empty scan validates the pair, so an actual loss of all access points can still be detected. A malformed response or a technical error breaks pending confirmation, not a confirmed outage. Several SSIDs can be confirmed independently but still share the existing Wi-Fi events and notifications. The radio considers the outage over when the confirmed SSIDs return; the existing router-tracker recovery and device counts remain separate, so a radio outage can still report zero attributable devices. Router-only detection is unchanged when the host radio watch is not configured.

Enable DEBUG logging for `custom_components.device_sentinel` to see scan quality, observed SSIDs and the reason for each decision. DEBUG logs can contain local and neighboring SSID names; review them before sharing. The integration's diagnostics download replaces SSIDs with placeholders and redacts device assignments.

## AI Disclosure

Device Sentinel was built with AI assistance under my direction. Every design decision is mine, and nothing reaches this repository without my review and a full test gate, with detection proven on real hardware. [AI_DISCLOSURE.md](../AI_DISCLOSURE.md) explains exactly what the AI did and how every release is checked.

## From The Thinking Home

The full story: [From Blueprints to Integration: Why Device Sentinel Exists](https://xeazy.com/reliable-home-assistant-dead-sensor-detection/). 

---

**License:** GPL-3.0-or-later. Copyright (C) 2026 James Lander, The Thinking Home.

---

Battery types come from the device library of [Battery Notes](https://github.com/andrew-codechimp/HA-Battery-Notes) by Andrew Jackson, shipped with Device Sentinel under its MIT licence. The notice is in `custom_components/device_sentinel/data/BATTERY_LIBRARY_LICENSE.md`.
