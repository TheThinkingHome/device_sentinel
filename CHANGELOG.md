# Changelog

Device Sentinel is under active development. These are the releases published as Latest, newest first, followed by the last release of each early version. Each version links to its full release notes, and the pre-releases from 0.28 on are on the [releases page](https://github.com/TheThinkingHome/device_sentinel/releases).

## [0.32.12](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.32.12), December 26, 2026

Device Sentinel warns you sooner about an old battery, because it uses the drops in the battery's level to estimate its remaining life. The Problem List has a REASON column, such as "Dead battery" or "Unavailable", and you can read it on a phone. When three or more devices of one integration become unavailable together, you get one alert. Short drop-outs have their own section in the Daily Brief, and a Wi-Fi outage is reported only when three scans in a row miss your network and none of your Wi-Fi devices are reporting. The Networks tab helps you set up the Wi-Fi adapter, and the Firmware and Software Updates card tells you what each update is for. A low battery tells you its threshold and what it reads now. Update any automation that looks for the Problem List's old words, for "battery crossed the threshold" or for "battery decay is accelerating".

Co-authored with @EcoHeliGuy, [Walter MacVane](https://github.com/EcoHeliGuy), @tplas, [Tim Plas](https://github.com/tplas), @Reifircax, [Reifircax](https://github.com/Reifircax) and @ChrisJ60, [Chris Jenkins](https://github.com/ChrisJ60).

## [0.31.12](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.31.12), December 2026

Device Sentinel now measures device latency, on Zigbee2MQTT, ZHA, Z-Wave, Matter, ESPHome, Lutron Caséta, Motion Blinds, Tasmota and Shelly, and tells you when one is slower than usual, on its detail page, on Signal Trends, in the Daily Brief and on the Networks tab. Settings in the ⋮ menu opens a Settings page on the dashboard, House Name tells the alerts of two Home Assistants apart, and pressing Refresh twice keeps the dashboard live. A new install gets its recommendations in steps over its first 14 days, the Recommendations tab has Open, Closed and All chips, and every card shows in both Simple and Advanced. A rechargeable battery's charge is recorded without a question, and a device can have its own low battery threshold. A paused Home Assistant no longer sets off false alerts, a Wi-Fi outage counts only when your server's radio was listening, and phone alerts give the time the problem started. Outage events name the devices behind them in `device_ids`, for automations and Latency Sentinel.

Co-authored with @EcoHeliGuy, [Walter MacVane](https://github.com/EcoHeliGuy), @tplas, [Tim Plas](https://github.com/tplas), @Reifircax, [Reifircax](https://github.com/Reifircax) and @ChrisJ60, [Chris Jenkins](https://github.com/ChrisJ60).

## [0.30.23](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.30.23), December 6, 2026

Two fixes to 0.30.21. On some ZHA houses, one unusual device stopped the Recommendations tab, the Networks tab, device pages and the diagnostics download from opening. They open again, and a device that can't be read no longer stops a whole page. A change in Home Assistant 2026.12 stopped the Wi-Fi watch, the radio chart and the Wi-Fi network picker after each restart, until the Network settings page was opened. They work from the first minute again.

Co-authored with @BeardedTinker, [BeardedTinker](https://github.com/BeardedTinker), who found the first, and @EcoHeliGuy, [Walter MacVane](https://github.com/EcoHeliGuy), who found the second.

## [0.30.21](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.30.21), December 5, 2026

A What's New tab shows what changed after each update, breaking changes first, and lets you report a problem or share your house's data from the dashboard. Low battery has a threshold for each battery type, a 3 V lithium cell whose voltage is falling is reported before its percentage drops, and a low battery stays on the Problem List until it is replaced. A Tado or Lightwave hub that goes down is one alert, and its devices get 30 minutes to reconnect when it comes back. Matter devices paired straight to Home Assistant are judged by checking in, not by changing readings, and the Networks tab shows your Thread network. Recommendations can be answered several at a time, the dashboard text is larger, and your settings can be kept when you remove Device Sentinel. Settings are in Polish, thanks to @manguscik.

Co-authored with @tplas, [Tim Plas](https://github.com/tplas), @EcoHeliGuy, [Walter MacVane](https://github.com/EcoHeliGuy), @ChrisJ60, [Chris Jenkins](https://github.com/ChrisJ60) and @Reifircax, [Reifircax](https://github.com/Reifircax).

## [0.29.8](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.29.8), November 19, 2026

A device that comes back after a restart leaves the Problem List, except on the integrations listed under Integrations That Report Cached Values, which can be set by make and model. A Firmware Updates card lists each model with devices behind on firmware, battery forecasts no longer jump from day to day, and Device Sentinel follows Home Assistant 2026.11's naming, adding the area to each alert. Each device page has a Notes row. The diagnostics download never carries a Wi-Fi network name or an address, and Share Names in Diagnostics, on by default, lets you hide your device, entity, area and label names behind placeholders such as Device 12. In Advanced, each device page names the radio channel its device uses, and the Networks tab opens with a chart of the 2.4 GHz band as your server hears it: your Wi-Fi and your neighbours' by name, and the Zigbee channels from 11 to 26. When your Wi-Fi sits on a crowded channel, a recommendation names a clearer one, and the tick on it holds when your router moves channel with the same advice. Every recommendation can be ticked Acknowledged, network cards included, and a whole card can be set aside from its heading. A Telegram chat, and any other notify entity, can be chosen to receive alerts and the brief. Setup and settings are in Spanish, and the reports in `config/device_sentinel` are readable by their owner only.

Co-authored with Tim Plas (@tplas).

## [0.28.13](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.28.13), November 15, 2026

A device that keeps dropping out and coming back goes on the Problem List as a signal problem, and automations that matched `flapping` must match `short_drop_outs`. A new Networks tab shows each network and its own page, and a network that goes down at the same time each night can be marked as expected. The Devices tab lists all the devices Device Sentinel found, replacing the Classification tab, and the Problem List sits at the top of the Daily Brief. Cloud integrations that poll, such as Alarm.com and Tado, are one problem when the cloud stops updating, and recommendations are set one model at a time. Storage survives a Docker stop, a battery that dips for a night is no longer taken for a new one, only an admin can tick a Problem List item, and notification targets take a service, never a typed address. Setup and settings are in French, thanks to TOM (@Tomti06, [issue #24](https://github.com/TheThinkingHome/device_sentinel/issues/24)).

Co-authored with Tim Plas (@tplas).

## [0.27.17](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.27.17), November 1, 2026

Bug fixes and a finished dashboard. Simple shows only what is necessary to act on, and Advanced adds the trends, charts and setup. Each device's page groups its details under Power, Signal, Reporting and Actions, and its status bar turns yellow when the device is late and gray when it is unavailable. There are fewer false alarms: down times are truer, re-pairing one device restarts only that device, and a Matter button nobody has pressed is no longer reported frozen. Battery Trends gives each falling battery's time left as a range, and the Daily Brief tells separate failures separately and names each integration as Home Assistant does.

Co-authored with Tim Plas (@tplas).

## [0.26.8](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.26.8), October 20, 2026

A device that is plugged in and quiet is no longer called frozen: ESPHome devices are judged by their connection, and Matter lights and plugs by being available. A Z-Wave device its network calls dead is reported unavailable, Lutron Caséta is judged by its hub, and freeze and unavailable mute apart. The dashboard opens in Simple, a falling battery's time left comes from its own history, and Music Assistant and your televisions are excluded for you.

Co-authored with Tim Plas (@tplas).

## [0.25.6](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.25.6), October 11, 2026

Each device has a type you can set from its page, and the tabs sort and filter by it. Hardware that several integrations list is watched once, and you can exclude a single device from its page or from Settings.

## [0.24.11](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.24.11), October 6, 2026

One or two bad nights can't hold a device's freeze window open for weeks, and a device learns its rhythm only from time Device Sentinel could hear it. Each device's page shows what powers it, from the Battery Notes library or your own entry, and lets you rename it, give it a room, label it and mute it where you see the problem.

## [0.23.20](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.23.20), October 1, 2026

An outage caused by a hub, broker or integration reaches you as one alert, and a recovery is announced only when a device actually reports again. A device that keeps dropping out becomes one problem instead of dozens. Batteries are read by the week, so a half-point wobble no longer reads as falling, and your brief and reports sit behind Home Assistant's sign-in.

## [0.22.29](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.22.29), September 27, 2026

Device Sentinel starts on any house, whatever your other integrations register, and the diagnostics download works again.

## [0.22.28](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.22.28), September 23, 2026

Device Sentinel gets its own dashboard in the Home Assistant sidebar: the daily brief, the problem list, battery and signal trends, and each device's own page. The daily brief recommends changes to your setup, such as a notification target that no longer exists. Battery, signal and rhythm graphs share one timeline, with outages shaded behind them.

## [0.21.14](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.21.14), September 18, 2026

An outage is reported as one row from start to finish, and Z-Wave, Matter and other integrations get time to rejoin before anything is reported. Each device name in your reports carries its room and can open that device's page.

## [0.21.10](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.21.10), September 16, 2026

Wi-Fi and Zigbee bridge outages are reported as one problem that names the cause, not forty separate devices. Sleeping computers no longer raise a false Wi-Fi alarm. After an outage, slow devices get time to reconnect, and your phone stays quiet while they do.

## [0.20.20](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.20.20), September 12, 2026

Your automations can react to an outage's cause, with the number of devices it affected. Device Sentinel detects a Wi-Fi outage by listening for your network or through your router integration. The battery report reads a history and recognizes a battery change, and the Advanced screen went from nine settings to four.

## [0.19.14](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.19.14), September 2, 2026

Repeat Offenders became a table, and restarts no longer fill the brief with noise. Backups are taken at each save instead of once a day, and Device Sentinel repairs damaged saved data without asking you. ZHA coordinators are watched, and a re-paired ZHA device is recognized on its own.

## [0.18.9](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.18.9), August 28, 2026

A damaged data file no longer takes Device Sentinel offline: it restores itself from its last good backup, and subtler damage comes with a fix you choose. Battery checks wait out Home Assistant's startup, so a slow-waking device is not reported.

## [0.17.10](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.17.10), August 25, 2026

Device Sentinel's data file is smaller and is checked in full each night. Repair cards can be dismissed without accepting the fix, and damaged saved data stops setup with a plain explanation instead of an error trace.

## [0.17.0](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.17.0), August 23, 2026

Exclude and Mute mean different things: excluding stops watching and discards the history, muting hides alerts while Device Sentinel keeps watching. The signal report asks whether a device suddenly got worse, with settings that define a bad day. A Data Trim tool removes the history of a device or integration that recorded bad data, and the settings screens were rebuilt for houses with hundreds of devices.

## [0.16.20](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.16.20), August 22, 2026

Device Sentinel raises its own faults in Home Assistant's Repairs panel, names the devices that keep failing for no clear reason, and reports a weak signal by whether a device got worse. Exclude stops watching a device and mute silences it, and a restart or a jittery sensor no longer fills your phone with alerts.

## [0.16.3](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.16.3), August 20, 2026

Device Sentinel starts reliably and stays up through the morning report.

## [0.15.9](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.15.9), August 19, 2026

Your automations can react to a fault, a recovery or an acknowledgment through events, and the name of each kind of problem is fixed for them. In Short tells only what was unusual.

## [0.15.7](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.15.7), August 18, 2026

Device Sentinel checks its learned data and keeps a backup of the last good copy, so an improper shutdown no longer costs weeks of learning. Where a device reports both signal strength and link quality, both are recorded. A bridge or broker going down reads as one line in the brief instead of a line for each device behind it.

## [0.14.4](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.14.4), August 16, 2026

Mobile App, Fully Kiosk, Spook and Ping are no longer watched by default, since their devices mean nothing to monitor, and you can leave out other integrations too. A device set aside is no longer judged or reported.

## [0.14.0](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.14.0), August 14, 2026

A broker or bridge outage is reported as one fault, announced once, instead of one fault for each device behind it. Disabled devices are set aside without losing what they learned.

## [0.13.11](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.13.11), August 14, 2026

A bridge or broker outage is one row on the Problem List and one message, with how many devices it holds down. Devices Home Assistant has disabled are no longer watched.

## [0.13.0](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.13.0), August 12, 2026

Freeze detection and battery watching became stable. Signal reporting starts working properly, judging strong and weak links fairly on both signal scales.

## [0.12.21](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.12.21), August 12, 2026

Each judgment shows how much history stands behind it, and the signal line is aimed at the weak end of the scale, so a strong link is no longer counted as weak.

## [0.12.16](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.12.16), August 8, 2026

Maintenance Mode lets you say you're working on your hardware, so battery swaps, re-pairings and repairs don't teach Device Sentinel false rhythms. Removing the integration removes everything it wrote.

## [0.12.10](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.12.10), August 7, 2026

Device Sentinel records what happens beneath your devices and names it in the daily brief: Home Assistant restarts, unclean shutdowns, your MQTT broker or coordinator going down, and integrations reloading. It watches the MQTT broker directly, with nothing to configure.

## [0.12.0](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.12.0), August 5, 2026

The 0.11 work came out of pre-release as one version. Device Sentinel watches each device in Home Assistant, learns its own reporting habits instead of asking you for a timeout, and tells you when one stops reporting, when a battery is low or about to be, and when a radio link is failing.

## [0.11.13](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.11.13), August 4, 2026

Each device's learned statistics begin to decide its verdicts, not only to be reported. Problem list items say plainly what they mean, such as "battery 16%, empty in about 2 weeks".

## [0.10.24](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.10.24), August 3, 2026

Routine saves write about ninety percent less to disk: only a small file of activity clocks changes as devices report, and everything else is written when it changes.

## [0.9.12](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.9.12), July 27, 2026

The daily brief can be emailed as a formatted document, with its tables intact. A device that flickers unavailable for a moment is no longer reported later as having been down for hours.

## [0.8.10](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.8.10), July 24, 2026

Device Sentinel reads when the coordinator last actually heard from a device, not when a message about it arrived, so a replayed message can no longer make a silent device look alive. That was why quiet devices had been reported as faulty night after night.

## [0.7.6](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.7.6), July 23, 2026

Device Sentinel records each problem from start to finish and writes a daily brief you can read each morning. The brief closes its day at the time you choose.

## [0.6.8](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.6.8), July 22, 2026

The problem list fills itself: a device appears the moment something is wrong and leaves when its last problem clears. Check a box to silence a problem you've decided to live with.

## [0.5.7](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.5.7), July 21, 2026

Freeze detection arrives, the reason the project exists. A device that stops reporting while still showing its last value is caught, judged against its own learned rhythm, with no timeouts to set.

## [0.4.13](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.4.13), July 20, 2026

Signal watching begins. Each device's radio link is judged against its own history, and a reading that has silently stopped changing is caught. It records only and sends no alerts.

## [0.3.14](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.3.14), July 17, 2026

Low battery detection arrives, with one setting: the threshold. Each settings screen links to its own wiki page.

## [0.2.6](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.2.6), July 13, 2026

Device Sentinel watches each device and learns how often it reports, without judging anything yet, and writes what it learns to readable reports.

## [0.1.2](https://github.com/TheThinkingHome/device_sentinel/releases/tag/0.1.2), July 11, 2026

The first release: setup, saved data and a status sensor, the foundation the rest is built on. It was not yet meant for use.
