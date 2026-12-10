# Fleets

Real houses' Device Sentinel storage, anonymized, so the suite and
continuous integration run on data no constructed house has the shape
of. `tools/anonymise_fleet.py` builds this folder from the private
archive's real files and an alias key the owner keeps; neither is ever
committed.

| Folder | House |
|---|---|
| `reference/` | the owner's own system, Zigbee2MQTT and ZHA |
| `second/` | the second fleet: ZHA, Z-Wave, Matter, ESPHome and UniFi |
| `fourth/` | the fourth fleet: Lutron Caseta, Z-Wave and Frigate |
| `fifth/` | the fifth fleet: Alarm.com, SmartThings, Tuya, Hue, ZHA, Z-Wave and ESPHome |
| `sixth/` | the sixth fleet: a cloud-pushed lighting system, a cloud thermostat that polls, Shelly and Matter, in Docker |
| `seventh/` | the seventh fleet: two Zigbee2MQTT bridges, a router that lists each Wi-Fi client, and ESPHome |
| `eighth/` | the eighth fleet: a Matter bridge whose devices report together, TP-Link plugs, an Omada network that lists each Wi-Fi client, Lutron Caseta, Hue and Frigate |
| `upgrade/reference/`, `upgrade/second/` | the first two houses as they stood on 0.25, kept for the tests that prove an upgrade from a house written before the history file |

Each holds the storage file, the clocks file, the history file where the
house is on 0.26.2 or later (every day older than the storage file's
thirty), the answers file where the house has one (what powers each device and what it is, as its owner set
them with the pencil), and in place of the diagnostics download a small file with the
only things the suite reads from it: each device's name and the entry's
options.

Registry ids, config entry ids, device names, router client trackers,
Wi-Fi network names, notification targets and the answers file's model
keys are stand-ins. A model key keeps its shape, maker, model and model
ID with the same parts empty, because an ESPHome device's maker is often
a name its owner chose. Everything
learned, every timestamp and every count is as the house recorded it.
The set is refreshed when the owner decides, as a commit of its own
with its new Test Baseline line and no product code.

A test reads a house through `fleet_data` in `tests/conftest.py`, which
joins the history file back in front of each series and table, so every
test sees the whole house as it would before 0.26.2. A house with no
history file, such as the upgrade houses and `fourth/`, reads as it
stands.

Last refreshed 9 December 2026: `reference/` from the owner's files of
that morning on 0.31.2, `sixth/` from a contributor's diagnostics
download of 5 December on 0.30.20, and the new `eighth/` from a
contributor's download of 3 December on 0.30.14 (128 devices, two weeks
after its install). `sixth/` and `eighth/` sent only their diagnostics
download, which carries each device's whole record and every table:
their storage, clocks and answers files were rebuilt from it, and what
the download does not carry (the first-sighting lists, storms, the
brief's closed day, the battery curves) starts as an established house
would have it. `second/` (Tim Plas's files of 25 November on 0.30.5,
kept under the older file names, `device_sentinel_storage.json` and the
rest, which the suite reads for this house), `fourth/`, `fifth/` and
`seventh/` (a contributor's download of 27 November on 0.30.7, made
hours after its install with name sharing off) are unchanged.
