[![Stars](https://img.shields.io/github/stars/TheThinkingHome/device_sentinel?label=Stars&color=41BDF5&logo=github&logoColor=white&style=flat)](https://github.com/TheThinkingHome/device_sentinel/stargazers)
[![Active Installs](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.device_sentinel.total&label=Active%20Installs&color=41BDF5&logo=home-assistant&logoColor=white)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/analytics.yml)
[![Rank](https://img.shields.io/endpoint?url=https%3A%2F%2Fgist.githubusercontent.com%2FTheThinkingHome%2F6ee88798694fd6030d13e67ff64bd6df%2Fraw%2Fdevice_sentinel_rank.json)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/analytics.yml)
[![Version](https://img.shields.io/github/v/release/TheThinkingHome/device_sentinel?label=Version&color=41BDF5)](https://github.com/TheThinkingHome/device_sentinel/releases/latest)
[![License](https://img.shields.io/github/license/TheThinkingHome/device_sentinel?label=License&color=41BDF5)](LICENSE)

<img alt="Device Sentinel. Finds the devices that have stopped reporting." src="https://xeazy.com/wp-content/uploads/device-sentinel-banner.svg">

[![Tests](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/test.yml?branch=main&label=Tests)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/test.yml)
[![Validate](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/validate.yml?branch=main&label=Validate)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/validate.yml)
[![Lint](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/lint.yml?branch=main&label=Lint)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/lint.yml)
[![CodeQL](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/codeql.yml?branch=main&label=CodeQL)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/codeql.yml)
[![Breakage Radar](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/breakage_radar.yml?branch=main&label=Breakage%20Radar)](https://github.com/TheThinkingHome/device_sentinel/actions/workflows/breakage_radar.yml)

# Device Sentinel

**Device Sentinel tells you when a device in your house has stopped reporting, has a falling battery, or a low signal, even while Home Assistant still shows its last value.**

![A door sensor that stopped reporting: it usually reports about once an hour, and Device Sentinel calls it frozen after 2.4 hours of silence](https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/Device%20Detail%20-%20Door%20Laundry%20Frozen.png)

## What It Does

Home Assistant can't tell a quiet device from a dead one: a door sensor with a dead battery keeps reading "closed". Device Sentinel learns how often each device in your home reports and tells you when one goes quiet for longer than its normal. It also watches batteries and radio links, each against that device's own history.

| Problem | What Device Sentinel reports |
|---|---|
| **Frozen** | A device that stopped reporting while still showing a value. |
| **Unavailable** | A device Home Assistant has marked unavailable. |
| **Short drop-outs** | A device that becomes unavailable for a few minutes and recovers, again and again. |
| **Never reported** | A device that has never sent a reading. |
| **Low or falling battery** | A battery under the threshold for its type, a 3 V lithium cell whose voltage is falling, or a battery draining fast enough to reach its threshold soon. |
| **Weak or stuck signal** | A radio link weaker than normal, or a reading stuck at one value. |
| **Slow or missed commands** | A device that takes longer than its normal to carry out a command from Home Assistant, and how often it misses one. |

When a Zigbee coordinator, the MQTT broker, your Wi-Fi network, or a Tado or Lightwave hub goes down, Device Sentinel reports that one failure, not each of its devices individually. When three or more devices of one integration become unavailable together, you get one alert for all of them. It also tells you when your internet went down, when it came back, and how long it was gone.

When a light misses a command, Device Sentinel helps you find out if it was the light or the network. Your Zigbee2MQTT network's page shows each hour your network was in trouble, and which devices went offline or rejoined at the time. Each Zigbee and Z-Wave device's page draws the route it takes to the coordinator, with the weak link in red.

The story behind Device Sentinel, with more pictures, is in the [overview](docs/OVERVIEW.md).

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

To reinstall later without setting Device Sentinel up again, see [Remove Device Sentinel](https://github.com/TheThinkingHome/device_sentinel/wiki/Installation-and-Setup#remove-device-sentinel).

## Your First Two Weeks

Device Sentinel works with its defaults at the start. It begins learning your house during the first two weeks.

1. **Day one.** Open **Settings** in the ⋮ menu at the top right of the Device Sentinel dashboard, or the integration settings, and set up **Notifications and Daily Brief**. Leave High-Priority targets empty for now, set Quiet Hours, and choose where to send the Daily Brief. If your router has a sensor in Home Assistant that says the internet is up, choose it under **Internet**, so you hear about an outage sooner. Then open the **Recommendations** tab on the Device Sentinel dashboard and turn on any Last Seen, Battery or Z-Wave status sensors it lists as switched off. With Last Seen on, a frozen device is caught in minutes rather than hours.
2. **Week one: clear out the noise.** While Device Sentinel learns, you may see things that aren't hardware, such as ping trackers, phone apps or a wall tablet. On the **Exclusions and Muting** screen in settings, or the dashboard's Integrations or Devices tab, exclude what isn't hardware, and mute what you don't mind going quiet. 
3. **Week two: frozen devices are reported.** From day 7, a device that stays quiet longer than its own usual is reported frozen. Expect a few false alarms. Mute devices that come and go by nature, such as a car sensor that leaves the driveway, or a device that becomes unavailable when switched off, like most TVs. By day 14, you can trust a frozen report.
4. **After that.** Signal baselines settle after three weeks, and a battery is judged falling after four weeks of readings.

[Installation and Setup](https://github.com/TheThinkingHome/device_sentinel/wiki/Installation-and-Setup) in the wiki has each step in full.

## Documentation

The [wiki](https://github.com/TheThinkingHome/device_sentinel/wiki) explains each screen and setting.

- [Installation and Setup](https://github.com/TheThinkingHome/device_sentinel/wiki/Installation-and-Setup)
- [The Dashboard](https://github.com/TheThinkingHome/device_sentinel/wiki/The-Dashboard)
- [The Daily Brief](https://github.com/TheThinkingHome/device_sentinel/wiki/The-Daily-Brief)
- [Response Times](https://github.com/TheThinkingHome/device_sentinel/wiki/Response-Times)
- [Internet Outages](https://github.com/TheThinkingHome/device_sentinel/wiki/Internet-Outages)
- [Zigbee Network Health](https://github.com/TheThinkingHome/device_sentinel/wiki/Zigbee-Network-Health)
- [Wi-Fi Network Health](https://github.com/TheThinkingHome/device_sentinel/wiki/Wi-Fi-Network-Health)
- [Weak Routes and Router Changes](https://github.com/TheThinkingHome/device_sentinel/wiki/Weak-Routes-and-Router-Changes)
- [FAQ and Troubleshooting](https://github.com/TheThinkingHome/device_sentinel/wiki/FAQ-and-Troubleshooting)
- [Screenshots](https://github.com/TheThinkingHome/device_sentinel/wiki/Screenshots)

## Getting Help

- **Something isn't working:** open a [bug report](https://github.com/TheThinkingHome/device_sentinel/issues/new/choose) and attach your diagnostics download (**Settings > Devices and Services > Device Sentinel**, the three dots, **Download diagnostics**). Some questions don't require it, but it lets us see what your system is up to, so we can diagnose your problem quickly and tell you about anything else we see. We take steps to protect your privacy.
- **A question:** ask in the [Device Sentinel thread](https://community.home-assistant.io/t/1029252) on the Home Assistant forum, or open an issue.
- **An idea:** open a [feature request](https://github.com/TheThinkingHome/device_sentinel/issues/new/choose). Say what happened in your home that it would have caught.
- **A security problem:** report it privately, as [SECURITY.md](SECURITY.md) describes. Don't open a public issue.

## Contributing

You don't need to write code to help. Device Sentinel learns from real houses.

- **Your hardware:** if your hub, integration or router isn't fully supported, turn on Extended Diagnostics and send the files. [CONTRIBUTING.md](CONTRIBUTING.md) walks through it.
- **Your opinion:** run Device Sentinel for a week or two, then tell us what worked and what didn't in [Discussion & Reviews](https://github.com/TheThinkingHome/device_sentinel/discussions/63).
- **Code:** read [CONTRIBUTING.md](CONTRIBUTING.md) first. Device Sentinel's rules are in the [`developer`](developer/Main__Rulebook.md) folder, and the code refers to them by name.

The hardware that has already run on real houses is listed in [TESTED_HARDWARE.md](docs/TESTED_HARDWARE.md). The integrations checked for how they report after a restart are listed in [TRUSTED_INTEGRATIONS.md](docs/TRUSTED_INTEGRATIONS.md), and the makes and models in [UNTRUSTED_DEVICES.md](docs/UNTRUSTED_DEVICES.md).

## Integration Status

| Area | Status | Notes |
|---|---|---|
| **Dashboard** | Working | Simple shows what is broken and what to do about it; Advanced adds the trends, charts and setup. Administrators only. |
| **Freeze Detection** | Stable | Frozen and unavailable devices, and short drop-outs, each judged against its own rhythm. |
| **Battery** | Stable | A threshold for each battery type, and batteries falling or speeding up, predicting their time left. A device that goes quiet with a low battery reads "Possible dead battery". |
| **Signal** | Experimental | Weak links shown on the dashboard; railed readings alert. |
| **Response Times** | Working | How long each device takes to carry out a command, and how often it misses one, on Zigbee2MQTT, ZHA, Z-Wave, Matter, ESPHome, Lutron Caséta, Motion Blinds, Tasmota and Shelly, with a slow device shown on its page, on Signal Trends and in the Daily Brief. Each network's page lists its worst offenders. |
| **Network Health** | Experimental | The hours your Zigbee2MQTT network was in trouble, and why. Routes on Zigbee2MQTT, ZHA and Z-Wave, and when a Z-Wave device went dead. Which Wi-Fi devices dropped off, and when. On by default. |
| **Internet** | Working | An internet outage is one alert when it begins and one when it ends. Works on Home Assistant OS without setup; on Home Assistant Container, choose a sensor. |
| **Storage** | Hardened | Survives power cuts and restores itself from a backup. |
| **Zigbee2MQTT** | Working | A bridge outage is one alert, and your re-pairs are never mistaken for faults. Each bridge is watched on its own, whatever its base topic. |
| **MQTT** | Working | A broker outage is one alert, not one per device. |
| **ZHA** | Working | A coordinator outage is one alert, and your re-pairs are recognized. |
| **Wi-Fi** | Working | A Wi-Fi outage is one alert. Needs a wireless adapter on your server or a supported router. With an adapter, the Networks tab shows which Wi-Fi networks share your Zigbee channel. |
| **Z-Wave** | Working | A node Z-Wave JS reports dead makes its device unavailable. |
| **Matter** | Working | A device paired straight to Home Assistant is judged by checking in, so a quiet button or sensor is not reported frozen. Thread roles are shown on the Networks tab. |
| **Tado and Lightwave** | Working | A hub that goes down is one alert, and its devices get 30 minutes to reconnect when it comes back. |
| **Lutron Caséta** | Working | Devices are judged by their hub: a hub that goes down is one alert. |

Each Latest release is listed in the [changelog](CHANGELOG.md) and on the [releases page](https://github.com/TheThinkingHome/device_sentinel/releases).

## AI Disclosure

Device Sentinel was built with AI assistance under our direction. Every design decision is ours, and nothing reaches this repository without our review and a full test gate, with detection proven on real hardware. [AI_DISCLOSURE.md](AI_DISCLOSURE.md) explains exactly what the AI did and how every release is checked.

---

**License:** GPL-3.0-or-later. Copyright (C) 2026 James Lander, The Thinking Home.

Battery types come from the device library of [Battery Notes](https://github.com/andrew-codechimp/HA-Battery-Notes) by Andrew Jackson, shipped with Device Sentinel under its MIT licence. The notice is in `custom_components/device_sentinel/data/BATTERY_LIBRARY_LICENSE.md`. 
