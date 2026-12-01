<img alt="Device Sentinel. Finds the devices that have stopped reporting." src="https://xeazy.com/wp-content/uploads/device-sentinel-banner.svg">

# Device Sentinel

![Stars](https://img.shields.io/github/stars/TheThinkingHome/device_sentinel?label=Stars&color=41BDF5&logo=github&logoColor=white&style=flat)
![Active Installs](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.device_sentinel.total&label=Active%20Installs&color=41BDF5&logo=home-assistant&logoColor=white)
![Rank](https://img.shields.io/endpoint?url=https%3A%2F%2Fgist.githubusercontent.com%2FTheThinkingHome%2F6ee88798694fd6030d13e67ff64bd6df%2Fraw%2Fdevice_sentinel_rank.json)
![Version](https://img.shields.io/github/v/release/TheThinkingHome/device_sentinel?label=Version&color=41BDF5)
![License](https://img.shields.io/github/license/TheThinkingHome/device_sentinel?label=License&color=41BDF5)

![Tests](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/test.yml?branch=main&label=Tests)
![Validate](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/validate.yml?branch=main&label=Validate)
![Lint](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/lint.yml?branch=main&label=Lint)
![CodeQL](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/codeql.yml?branch=main&label=CodeQL)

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
| **Low or falling battery** | A battery under your threshold, or draining fast enough to reach it soon. |
| **Weak or stuck signal** | A radio link weaker than normal, or a reading stuck at one value. |

When a Zigbee coordinator, the MQTT broker or your Wi-Fi network goes down, Device Sentinel reports that one failure, not each of its devices individually.

The story behind Device Sentinel, with more pictures, is in the [overview](docs/OVERVIEW.md).

## Installation

Device Sentinel is in the HACS default store.

[![Open your Home Assistant instance and open this repository inside HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=TheThinkingHome&repository=device_sentinel&category=integration)

1. Open **HACS**, search for **Device Sentinel**, and open it.
2. Click **Download**, then **Restart Home Assistant**.
3. Go to **Settings > Devices and Services > Add Integration** and search for Device Sentinel.

*(Requires Home Assistant 2026.5 or newer)*

To reinstall later without setting Device Sentinel up again, see [Remove Device Sentinel](https://github.com/TheThinkingHome/device_sentinel/wiki/Installation-and-Setup#remove-device-sentinel).

## Your First Two Weeks

Device Sentinel works with its defaults at the start. It begins learning your house during the first two weeks.

1. **Day one.** Open the integration settings and set up **Notifications and Daily Brief**. Leave High-Priority targets empty for now, set Quiet Hours, and choose where to send the Daily Brief. Then open the **Recommendations** tab on the Device Sentinel dashboard and turn on any Last Seen, Battery or Z-Wave status sensors it lists as switched off. With Last Seen on, a frozen device is caught in minutes rather than hours.
2. **Week one: clear out the noise.** While Device Sentinel learns, you may see things that aren't hardware, such as ping trackers, phone apps or a wall tablet. On the **Exclusions and Muting** screen in settings, or the dashboard's Integrations or Devices tab, exclude what isn't hardware, and mute what you don't mind going quiet. 
3. **Week two: frozen devices are reported.** From day 7, a device that stays quiet longer than its own usual is reported frozen. Expect a few false alarms. Mute devices that come and go by nature, such as a car sensor that leaves the driveway, or a device that becomes unavailable when switched off, like most TVs. By day 14, you can trust a frozen report.
4. **After that.** Signal baselines settle after three weeks, and a battery is judged falling after four weeks of readings.

[Installation and Setup](https://github.com/TheThinkingHome/device_sentinel/wiki/Installation-and-Setup) in the wiki has each step in full.

## Documentation

The [wiki](https://github.com/TheThinkingHome/device_sentinel/wiki) explains each screen and setting.

- [Installation and Setup](https://github.com/TheThinkingHome/device_sentinel/wiki/Installation-and-Setup)
- [The Dashboard](https://github.com/TheThinkingHome/device_sentinel/wiki/The-Dashboard)
- [The Daily Brief](https://github.com/TheThinkingHome/device_sentinel/wiki/The-Daily-Brief)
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
- **Your opinion:** run Device Sentinel for a week or two, then open an issue titled "Review" and tell me what worked and what didn't.
- **Code:** read [CONTRIBUTING.md](CONTRIBUTING.md) first. Device Sentinel's rules are in the [`developer`](developer/Main__Rulebook.md) folder, and the code refers to them by name.

The hardware that has already run on real houses is listed in [TESTED_HARDWARE.md](docs/TESTED_HARDWARE.md). The integrations checked for how they report after a restart are listed in [TRUSTED_INTEGRATIONS.md](docs/TRUSTED_INTEGRATIONS.md), and the makes and models in [UNTRUSTED_DEVICES.md](docs/UNTRUSTED_DEVICES.md).

## Integration Status

| Area | Status | Notes |
|---|---|---|
| **Dashboard** | Working | Simple shows what is broken and what to do about it; Advanced adds the trends, charts and setup. Administrators only. |
| **Freeze Detection** | Stable | Frozen and unavailable devices, and short drop-outs, each judged against its own rhythm. |
| **Battery** | Stable | Low batteries, and batteries falling or speeding up, predicting their time left. |
| **Signal** | Experimental | Weak links shown on the dashboard; stuck readings alert. |
| **Storage** | Hardened | Survives power cuts and restores itself from a backup. |
| **Zigbee2MQTT** | Working | A bridge outage is one alert, and your re-pairs are never mistaken for faults. Each bridge is watched on its own, whatever its base topic. |
| **MQTT** | Working | A broker outage is one alert, not one per device. |
| **ZHA** | Working | A coordinator outage is one alert, and your re-pairs are recognized. |
| **Wi-Fi** | Working | A Wi-Fi outage is one alert. Needs a wireless adapter on your server or a supported router. |
| **Z-Wave** | Working | A node Z-Wave JS reports dead makes its device unavailable. |
| **Matter** | Working | A light, plug or button that reports only when used is not reported frozen because it is quiet. |
| **Lutron Caséta** | Experimental | Devices are judged by their hub: a hub that goes down is one alert. |

Each Latest release is listed in the [changelog](CHANGELOG.md) and on the [releases page](https://github.com/TheThinkingHome/device_sentinel/releases).

## How Device Sentinel Is Tested

![Tests](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/test.yml?branch=main&label=Tests)
![Validate](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/validate.yml?branch=main&label=Validate)
![Lint](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/lint.yml?branch=main&label=Lint)
![CodeQL](https://img.shields.io/github/actions/workflow/status/TheThinkingHome/device_sentinel/codeql.yml?branch=main&label=CodeQL)

GitHub checks each change as it is uploaded, and a release is proven on real houses before it becomes Latest.

- **Tests:** the full test suite runs on three Home Assistant releases: the oldest Device Sentinel supports (2026.5), the one the test houses run, and the newest. A test fails if Home Assistant reports Device Sentinel using anything it plans to remove.
- **Validate:** Home Assistant's own checks for an integration, and the checks HACS makes before listing one.
- **Lint:** the code style check, at a fixed version so its rules can't change under a release.
- **CodeQL:** GitHub's security scan of the code.

Before a release is published, it also runs against recorded days from contributors' houses, and against damaged storage files, restarts and power cuts. A release becomes Latest only after it has run through two midnights on my own house and been confirmed on contributors' houses.

## AI Disclosure

Device Sentinel was built with AI assistance under our direction. Every design decision is ours, and nothing reaches this repository without our review and a full test gate, with detection proven on real hardware. [AI_DISCLOSURE.md](AI_DISCLOSURE.md) explains exactly what the AI did and how every release is checked.

---

**License:** GPL-3.0-or-later. Copyright (C) 2026 James Lander, The Thinking Home.

Battery types come from the device library of [Battery Notes](https://github.com/andrew-codechimp/HA-Battery-Notes) by Andrew Jackson, shipped with Device Sentinel under its MIT licence. The notice is in `custom_components/device_sentinel/data/BATTERY_LIBRARY_LICENSE.md`.
