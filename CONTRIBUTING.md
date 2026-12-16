# Contributing to Device Sentinel

Home Assistant works with almost any device. Device Sentinel knows only what it has already seen, on a limited number of houses. Your setup almost certainly has a hub, an integration, or a device not seen before. Sharing your data is how Device Sentinel learns, and you don't need to write a line of code to do that. Your data, your problem reports and your opinion are what shape it.

## Your House Is What's Missing

Hubs and integrations each report in their own way. A Z-Wave device that has died can still read "available" in Home Assistant. A Thread device drops out only when all the border routers it can reach have gone. Each one has to be read differently, and the only way to learn how is a record of it misbehaving on a real system.

Data from these is wanted most:

- **Z-Wave**: how the controller marks a device dead and alive again. See [Z-Wave](https://github.com/TheThinkingHome/device_sentinel/wiki/Z-Wave).
- **Matter and Thread**: what happens when a device or a border router drops out. See [Matter](https://github.com/TheThinkingHome/device_sentinel/wiki/Matter).
- **Philips Hue, SmartThings, Tuya and Lutron Caséta**: how each hub reports a device it can no longer reach.
- **Routers** (UniFi, FRITZ!Box, AsusWRT, NETGEAR and MikroTik): how each one sees a Wi-Fi device leave and come back. See [WiFi](https://github.com/TheThinkingHome/device_sentinel/wiki/WiFi).
- **Large Zigbee meshes**: one branch failing while the coordinator stays up. See [ZHA](https://github.com/TheThinkingHome/device_sentinel/wiki/ZHA) and [Zigbee2MQTT](https://github.com/TheThinkingHome/device_sentinel/wiki/Zigbee2MQTT).
- **Setups not seen yet**: more than one Zigbee2MQTT instance, or Home Assistant Container or Core instead of Home Assistant OS.

## How to Share Your Data

It takes about ten minutes to set up, then a few days of using your house normally.

1. Open Device Sentinel's settings, choose **Extended Diagnostics**, turn on **Enable Extended Diagnostics**, then tick the hardware you'd like supported under **Hardware to Study**. Nothing can be ticked until Enable Extended Diagnostics is on. It changes nothing about how Device Sentinel behaves; it only records. The same switches are on the dashboard's What's New tab, under **Talk to the Developers**, **Contribute my house's data**.
2. Use your house normally for a few days.
3. Run three short tests and note the time of each: unplug a device for ten minutes, take a battery out until the device reads frozen, and unplug your hub for ten minutes.
4. Collect two things:
   - **The diagnostics download:** **Settings > Devices and Services > Device Sentinel**, the three dots, **Download diagnostics**.
   - **The probe log:** `stack_probe.md` from your `config/device_sentinel/` folder, with any older copies beside it (`stack_probe.md.1` to `.3`). This is where Extended Diagnostics records what your hub says about each device, and it is the file support is built from. The File editor or Samba share add-on can reach the folder. Zipping the whole folder is the simplest way to send it.
5. Open an issue titled with the hardware, for example "Extended Diagnostics: Z-Wave". Say what you tested and when, and attach both.

The [Extended Diagnostics](https://github.com/TheThinkingHome/device_sentinel/wiki/Extended-Diagnostics) page in the wiki walks through each step.

Nothing leaves your system unless you attach it yourself. Device Sentinel writes the files to your own configuration folder and sends nothing anywhere.

## What's in the File

Before you post anything, open the file in a text editor and read it. Here is what to expect in the diagnostics download.

**Never included:** passwords, tokens or other credentials, your email addresses, the notification targets you set, your home network addresses, your Wi-Fi network names, or the full MAC address of any device.

**Included:** makers and models, your time zone, the readings themselves, and your device, entity, area and label names. Names are included because a name is often what lets someone match a reading to the problem you described. To leave them out, turn off **Share Names in Diagnostics** on the **Extended Diagnostics** screen in settings. Each name is then replaced with a placeholder such as Device 12.

The probe log and the other files in your `config/device_sentinel/` folder carry device names and readings, and no passwords or tokens. If you turned on links in reports, the daily brief's links carry your Home Assistant address.

If you'd rather not post your files publicly at all, open the issue without them, and you'll be given an email address to send them to.

## Ask for Your Hub or Integration

If you run a hub or integration that Device Sentinel doesn't support yet, open an issue titled "Extend support for *name* integration" or "Extend support for *name* hub". Say what it is, what Device Sentinel does with its devices today, and what you'd like it to do.

## Tell Us What You Think

Run it for a week or two, then tell us how it went. What do you like? What don't you like? What confused you, and what did you expect it to do that it didn't? Say it plainly in [Discussion & Reviews](https://github.com/TheThinkingHome/device_sentinel/discussions/63). A short honest review is worth more than a long polite one.

## Something Not Working?

Use the bug report form. It asks for your diagnostics download (**Settings > Devices and Services > Device Sentinel**, the three dots, **Download diagnostics**), because that file answers most questions before they're asked. Say what you expected to see and what happened instead. A report with diagnostics gets fixed fastest.

## Feature Requests

Welcome, especially the real-situation kind: what happened in your home that this would have caught? Catching real failures comes first, everything else after.

## The Rules Device Sentinel Follows

Everything Device Sentinel does follows a written rule, in plain words, in the [Device Sentinel Rulebook](developer/Main__Rulebook.md). Each rule has an ID, such as FRZ-05, and the code cites that ID wherever it carries the rule out. When Device Sentinel does something you didn't expect, the rulebook says what it is meant to do, and an issue can name the rule it breaks.

## Pull Requests

Code is held until 1.0. Device Sentinel follows a single design under active development, and outside code, however good, would collide with work already in motion. After 1.0 this section changes.

Documentation is welcome now. A correction to a page in this repository, or a note of hardware you have run Device Sentinel on, can come as a pull request: open the file on GitHub, click the pencil, make the change and choose **Propose changes**.

## License

GPL-3.0-or-later. Contributions, when they open, are accepted under the same license. Copyright (C) 2026 James Lander, The Thinking Home.
