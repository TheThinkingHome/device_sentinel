# Device Sentinel Rulebook: Upstream Outages (UP)

*Version: rulebook, 30 December 2026, on Device Sentinel 0.33.11. Index and how the IDs work: [Main__Rulebook.md](Main__Rulebook.md).*

What happens when something between a device and Home Assistant stops: the MQTT broker, a bridge or coordinator, an integration, a Wi-Fi network, or the internet. This section covers how each one is seen to fail and recover, which devices an outage claims, the row, the pushes, the bus events, and the storms a whole integration can throw. How each stack is read is under [STACK](Rulebook__08_STACK_Stacks.md). A device's own frozen and unavailable verdicts are under [FRZ](Rulebook__05_FRZ_Freeze.md) and UNAV. Mutes are under [MUTE](Rulebook__03_MUTE_Muting_and_Exclusion.md), and how the Daily Brief tells an outage is under [BRIEF](Rulebook__13_BRIEF_Daily_Brief.md).

### UP-01 What an Upstream Is, and the Order

**An upstream is what a device reaches Home Assistant through. Each device is asked about its upstreams in a fixed order, and the first one down claims it.**
- **The four kinds:** the MQTT broker, a bridge or coordinator (Zigbee2MQTT's bridge, ZHA's coordinator), a Wi-Fi network, or the device's own integration entry.
- **The order:** broker, bridge, Wi-Fi, then integration.
- **The broker:** it is upstream only to the devices that reach Home Assistant through it: MQTT's own devices and those of an integration whose manifest depends on MQTT, such as Tasmota.
- **Reach:** an integration outage covers only its own entry's devices. A Wi-Fi outage can cover a device of any integration ([UP-15](#up-15-what-a-wi-fi-outage-claims)).

*Proof:* [`test_reachability.py`](../tests/test_reachability.py), [`test_upstream_reporting.py`](../tests/test_upstream_reporting.py), [`test_outage_pairs_and_counts.py`](../tests/test_outage_pairs_and_counts.py).

### UP-02 Watching the Broker

**Device Sentinel watches the MQTT broker itself, because nothing else can see it fail.** While the broker is down, no bridge event is written.
- **A restart:** seen when the broker's reported start time moves forward by more than 30 seconds, so two restarts inside 30 seconds read as one. A restart's outage runs from the last message before it to the first after it, never from the broker's previous start.
- **A broker that dies while Home Assistant runs:** seen by silence past six times its own learned publish interval, with a floor of 30 seconds.
- **At the minute check:** a broker restart since the last minute check is told as Home Assistant stops, with its length.
- **Inside a Home Assistant restart:** a broker restart inside Device Sentinel's own unwatched gap is the restart. The restart's row covers it, and no broker row is written.
- **The sensor:** Broker: MQTT reads running, down or unknown, and says when the broker last started. It reads unknown until it first hears the broker.
- **When the sensor is on:** on by default where Device Sentinel found any stack, ZHA and Z-Wave included, and off otherwise. So a house on ZHA alone has a broker sensor that reads unknown.
- **Silent for a whole run:** a broker heard in an earlier run that says nothing for a whole run past the startup grace is down from the start of that run. One never heard is left alone.

*Proof:* [`test_broker.py`](../tests/test_broker.py), [`test_boot_claim.py`](../tests/test_boot_claim.py), [`test_upstream_events_fleet.py`](../tests/test_upstream_events_fleet.py), [`test_broker_restart_at_stop.py`](../tests/test_broker_restart_at_stop.py).

### UP-03 How a Bridge or Integration Is Seen to Fail

**Zigbee2MQTT's bridge says for itself when it is down. ZHA, and a stack with no reader of its own, are read from their config entries.**
- **ZHA:** it says nothing, so its coordinator is down when no ZHA config entry has read loaded for 60 seconds. A house can hold several ZHA entries, and any one loaded means up.
- **Stacks with no reader:** a device whose stack has no reader of its own depends on its own config entry. That entry is down when it reads anything but loaded for 60 seconds.
- **After Home Assistant has started:** an entry is called down only after it has been seen loaded (a start is under [UP-04](#up-04-starting-up-during-an-outage)). An integration with no watched device is not watched.
- **ESPHome and Tasmota:** they never fail setup, so an outage of either integration is not seen this way.
- **The start time:** where a reader can say when the outage began, that moment is its start, provided it is a real moment in the past. Otherwise the start is when the reader noticed.
- **The wait (since 0.28.0):** an upstream that goes down in the seconds before a restart is part of the restart, as a broker stopping at a restart is ([UP-02](#up-02-watching-the-broker)). A bridge newly read down waits 60 seconds before its outage is written or announced. A Home Assistant stop inside the wait leaves no trace, and a bridge back inside it was never an outage. One down past the wait is dated from the first check that read it down. The wait ends with nothing written when the reader stops reading down, reads unknown, fails, is still loading or goes away, or when the broker goes down, which is then the cause. Its devices are held as they were through the wait. A reader that dates its own outage, as ZHA does after its 60 seconds, is believed at once. An integration entry and a Lutron hub already wait about as long (60 seconds, and a second not-connected reading), so neither is told when lost just before a stop.
- **Why:** on the reference rig Zigbee2MQTT's bridge goes offline 3 to 8 seconds before Home Assistant stops each night. Whether the minute check fell in that gap decided whether a three-minute bridge outage was written, which it was on 6 of 7 nights.

*Proof:* [`test_zha_reader.py`](../tests/test_zha_reader.py), [`test_stacks.py`](../tests/test_stacks.py), [`test_reachability.py`](../tests/test_reachability.py), [`test_upstream_loading.py`](../tests/test_upstream_loading.py), [`test_bridge_down_wait.py`](../tests/test_bridge_down_wait.py).

### UP-04 Starting Up During an Outage

**An upstream that has not loaded since Home Assistant started is loading, not down. Nothing is recorded for it inside the startup grace.**
- **After the grace:** one that never loaded and reads down is down from the start of the run. For an integration only a failed setup counts (setup error, retrying setup or migration error).
- **Inside the grace:** a device whose upstream reads down, or whose integration failed to set up, waits with that upstream. A device that reads unavailable inside the grace, because its integration has not yet published it, records no drop (since 0.28.1, [SIG-16](Rulebook__10_SIG_Signal.md)).
- **The Problem List:** it is first written only after the bridge readers run and the remembered upstream state is restored.
- **An outage from before the restart:** one still open is resumed from when it went down, so its recovery carries its real length.
- **An outage first found at a start:** with no earlier down on record, it is dated from the start of the run and claims each of its devices, including one that failed before the restart.
- **Diagnostics:** each start records how long each upstream took to load. Since 0.28.0 the load is measured every 5 seconds through the startup grace (each bridge, the broker and each watched integration entry), not only at the minute check, so the record says to within 5 seconds when the last upstream loaded. The times are kept to judge how long the grace needs to be.

*Proof:* [`test_boot_claim.py`](../tests/test_boot_claim.py), [`test_upstream_loading.py`](../tests/test_upstream_loading.py), [`test_entry_outages.py`](../tests/test_entry_outages.py), [`test_reachability.py`](../tests/test_reachability.py).

### UP-05 Devices of a Down Upstream

**While a device's upstream is down, its problems are not listed or pushed on their own. One row names the upstream and counts its devices.**
- **Problems from before:** a device whose problem began before the outage keeps its own row, except under an outage dated from the start of a run ([UP-04](#up-04-starting-up-during-an-outage)) and the Wi-Fi lookback ([UP-15](#up-15-what-a-wi-fi-outage-claims)).
- **Muted devices:** an integration outage holds its devices whether or not they are muted for unavailable.
- **A one-device entry:** a device that is its integration entry's only device is never claimed by that entry's outage. It is judged on its own, listed as unavailable with its connection's reason beneath it ("Its SwitchBot connection failed to start."), and stays listed through restarts. An entry of several devices still claims them. A one-device entry whose device is muted for unavailable stays silent.
- **Old rows:** an integration outage row written before 0.22.23 names no entry and can never close, so it is left off the integration's page.
- **The record:** nothing is lost. Each device's verdict, episodes and taints are kept.
- **Counts:** the Device: frozen sensor counts frozen devices only. The outage row carries the outage's count.
- **Not a fault:** the upstream row is not a device fault and takes no part in incidents, device events or the journal.

*Proof:* [`test_upstream_reporting.py`](../tests/test_upstream_reporting.py), [`test_upstream_outage_row.py`](../tests/test_upstream_outage_row.py), [`test_reachability.py`](../tests/test_reachability.py), [`test_entry_outages.py`](../tests/test_entry_outages.py), [`test_outage_pairs_and_counts.py`](../tests/test_outage_pairs_and_counts.py), [`test_integration_outage_fleet_james.py`](../tests/test_integration_outage_fleet_james.py).

### UP-06 A Restart or Outage Says Nothing About the Devices

**Home Assistant's restart, and a broker, bridge, coordinator, integration or network going down and coming back, is no act on a device. It earns no credit for the device's recovery, on any stack.** Through the outage, the startup grace and the rejoin window, each device keeps its state.
- **A working device:** stays working until its own window says otherwise.
- **A frozen device:** stays frozen. A value a stack hands back from its cache on the return is not the device speaking.
- **What counts as the device (since 0.29.1):** a value from a device with no last seen that is not on the list of integrations and models that report cached values is the device answering ([WATCH-12](Rulebook__02_WATCH_What_Is_Watched.md#watch-12-a-value-handed-back-at-a-start)). Z-Wave's dead to alive and ZHA's own Last Seen are read as the device too (see [STACK](Rulebook__08_STACK_Stacks.md)).
- **An unavailable device:** stays unavailable while its stack says so, and recovers when its stack says it is available. One on the list that comes back across a restart or a reload with the values it had waits for a changed value, or for a person's It's Back ([WATCH-12](Rulebook__02_WATCH_What_Is_Watched.md#watch-12-a-value-handed-back-at-a-start)).
- **Muted for unavailable:** a device whose own outage began at least three minutes before the hold, or before Device Sentinel last listened, is a real return.
- **Reports:** restarts are still matched to events to keep their noise out of reports.
- **Learning:** a gap across Device Sentinel's own clean stop is learned minus the time it was stopped. An unclean stop learns nothing of the silence before it (see [FRZ](Rulebook__05_FRZ_Freeze.md)).
- **Maintenance Mode:** a person's declaration, not a restart.
- **A reload is not a restart (since 0.28.12):** reloading Device Sentinel from its menu, or turning it off and on, while Home Assistant runs on is recorded as a reload, and the brief says "Device Sentinel was reloaded at". It ends no outage, which Device Sentinel resumes, and forgets no short drop-out. A pairing window or a burst of updates still open, which live only in memory, ends at the reload. The time nothing was listening is still taken out of each device's silence. The first setup in a Home Assistant run is the restart.

*Proof:* [`test_restart_handback.py`](../tests/test_restart_handback.py), [`test_bridge_hold.py`](../tests/test_bridge_hold.py), [`test_recovery_one_way.py`](../tests/test_recovery_one_way.py), [`test_dead_node_recovery.py`](../tests/test_dead_node_recovery.py), [`test_attribution.py`](../tests/test_attribution.py), [`test_polled_device_returns.py`](../tests/test_polled_device_returns.py), [`test_reload_event.py`](../tests/test_reload_event.py), [`test_reload_pairing_window.py`](../tests/test_reload_pairing_window.py).

### UP-07 Outage Time Is Not a Device's Silence

**When an upstream comes back, the time it was down is taken out of each of its devices' silence, as Device Sentinel's own downtime is.**
- **Verdicts:** a device frozen or unavailable before the outage keeps that verdict, and its last-heard time is never changed.
- **Learning:** a gap an outage touched is not learned, unless the outage was shorter than the device's rhythm and lay wholly inside it. A device with no usable rhythm learns no gap an outage touched, and an outage still open counts as running to the report (see [FRZ](Rulebook__05_FRZ_Freeze.md)).

*Proof:* [`test_outage_credit.py`](../tests/test_outage_credit.py), [`test_open_outage_learning.py`](../tests/test_open_outage_learning.py), [`test_outage_inside_rhythm.py`](../tests/test_outage_inside_rhythm.py).

### UP-08 The Rejoin Window

**When a bridge, coordinator or integration comes back, the devices it carried keep its claim for three minutes while they rejoin.** Its row says recovering and counts what has not come back.
- **Integrations:** an integration holds this per config entry.
- **Wi-Fi:** when a Wi-Fi outage closes, each device it claimed gets the same three minutes.
- **The row:** a device that returns inside the window writes no row. One that does not writes a row dated from the outage, not from the window's end.

*Proof:* [`test_bridge_hold.py`](../tests/test_bridge_hold.py), [`test_upstream_outage_row.py`](../tests/test_upstream_outage_row.py), [`test_integration_handback.py`](../tests/test_integration_handback.py), [`test_bridge_pairing.py`](../tests/test_bridge_pairing.py), [`test_wifi_outage.py`](../tests/test_wifi_outage.py).

### UP-09 Pushing an Outage

**An upstream outage settles for 60 seconds before it is pushed. It is pushed twice: when it is down, and when it is over.**
- **Recovering:** sends no push. The row says it.
- **Sound:** only the first push about an upstream makes a sound. The second is silent.
- **Flapping trackers:** a tracker that flaps during the settle cannot push again, because the phase has not changed.
- **The counts:** the down push states how many devices depend on the upstream, devices muted for unavailable included. The recovery push gives how long it was down and that number, and claims no count already back.

*Proof:* [`test_upstream_reporting.py`](../tests/test_upstream_reporting.py), [`test_upstream_outage_row.py`](../tests/test_upstream_outage_row.py), [`test_wifi_row.py`](../tests/test_wifi_row.py).

### UP-10 The Upstream Bus Events

**An outage fires `device_sentinel_upstream_down` and, when it ends, `device_sentinel_upstream_restored`.**
- **What each carries:** kind (broker, bridge, integration, wifi or, since 0.33.1, internet), name, since and devices. The restored adds for_seconds.
- **Devices:** how many watched devices depend on the upstream, including those muted for unavailable. It is the same on both halves.
- **Integrations:** an integration outage is told per config entry, each entry with its own pair and count. The name on both events is the integration's domain, for a one-device entry too.
- **In the brief and on the page:** the Daily Brief and the integration's page tell a one-device entry by its device's name. An entry with nothing to count prints no count sentence.
- **Wi-Fi:** a Wi-Fi down also carries how many claimed devices already read unavailable, which decides nothing.
- **The startup grace:** nothing is announced during it. An outage that began inside it, or stood across the restart, is held and announced once afterwards with its real start. One that came and went inside the grace says nothing.
- **A down always gets its restored:** an outage open across a restart is owed its recovery, sent even inside the grace with the count it was announced with. An entry deleted while down closes as removed, and one no longer watched closes as such, never as a recovery.

*Proof:* [`test_upstream_events_fleet.py`](../tests/test_upstream_events_fleet.py), [`test_outage_pairs_and_counts.py`](../tests/test_outage_pairs_and_counts.py), [`test_reachability.py`](../tests/test_reachability.py), [`test_wifi_outage.py`](../tests/test_wifi_outage.py).

### UP-11 The Outage Row and Its Counts

**The row names the upstream as a person would and counts against its total: "Zigbee2MQTT down: 74 of 77 total devices unavailable", or for a network, "Wi-Fi network unavailable: 34 of 74 total devices down".**
- **Its line:** says when it stopped, and what went down with it ("Its one device went down with it", "All 77 of its devices went down with it", "60 of its 77 devices went down with it", or before any has gone, "None of its 4 devices have gone down yet. Any that do are counted here instead of listed."). It says those devices are counted here instead of listed, and closes: "Each device keeps its own state while it is down. Anything still down afterwards is listed on its own."
- **A Wi-Fi row:** has its own line, which names the network: "The 'Home' Wi-Fi network became unavailable on November 29, 2026 at 3:01 AM. Currently, 34 of its 74 total devices became unavailable. Device Sentinel is tracking these devices independently and this total will change as this outage develops."
- **Recovering:** the row counts against the devices that went down: "3 of the 56 devices that went down remain unavailable", and with nothing back yet, "ZHA is back: waiting for 14 devices to reconnect".
- **The total:** includes devices muted for unavailable. An integration's row counts its own config entry's devices.
- **The start time:** stays fixed as the count changes.
- **Where it shows:** the Problem List, the notification card and the pushes read the same rows.
- **After it ends:** an ended outage keeps the most devices it had down at once, and the Daily Brief tells it by that: "56 of its 74 devices went down", or "Its one device went down."

*Proof:* [`test_outage_wording.py`](../tests/test_outage_wording.py), [`test_upstream_outage_row.py`](../tests/test_upstream_outage_row.py), [`test_outage_worst.py`](../tests/test_outage_worst.py), [`test_forward_outage_shape.py`](../tests/test_forward_outage_shape.py), [`test_upstream_reporting.py`](../tests/test_upstream_reporting.py), [`test_wifi_row.py`](../tests/test_wifi_row.py).

### UP-12 Seeing a Wi-Fi Outage

**Seeing a Wi-Fi outage and saying which devices went with it are separate jobs.**
- **From the host's radio:** Device Sentinel sees the outage from the host's own radio. A network chosen in Your IoT WiFi Networks is up while any access point broadcasts it, whatever the signal strength.
- **Which adapter (since 0.30.0):** a server with two, such as its own and a USB adapter plugged in for range, is scanned with the one connected to a network, then one the Supervisor calls enabled, then the first listed. The diagnostics download lists every wireless adapter with whether it is set up and connected, marks the one in use, says why none was found (no Supervisor, the Supervisor's error, or no wireless adapter), and names the hardware Home Assistant OS reports. Never a network's name or an address.
- **Asking the Supervisor (since 0.30.23):** the adapters, the scan and the hardware are asked through the Supervisor client Home Assistant offers integrations, and whether there is a Supervisor is asked the same way. From Home Assistant 2026.12 the connection Device Sentinel used before was empty after each restart until a settings page that talks to the Supervisor was opened, so the scan, the channel chart and the Wi-Fi watch stopped until then.
- **Three scans and the Confirmation Delay (since 0.32.7; James, 22 December 2026, on Reifircax's PR #68):** each chosen network is judged on its own (since 0.31.4, Reifircax's PR #58). When its last access point goes missing, it must be missing from three sweeps that count, one after another, and for the Confirmation Delay. If it returns first, nothing is said. If not, the outage is declared and dated from when that network went; two networks missing in turn never add up to one. The count comes from PR #68: Reifircax's server, on Ethernet, heard its neighbours in two scans in a row and missed a network that was up, which two sweeps a minute apart, the rule before, called an outage. His change asked three of an adapter with no connection; James asked it of every adapter.
- **The delay's length (since 0.32.7):** 120 to 300 seconds, 120 by default; it was 30 to 120, 60 by default. A wait shorter than 120 saved by an earlier release is kept as it was saved, read as 120, shown as 120 in Configure, and never told as a repair. A sweep comes a second or so early or late, so a wait within 10 seconds of its end is over. So an outage is declared two to three minutes after the network goes. Each report of a trusted device starts the delay again ([UP-21](#up-21-a-wi-fi-device-that-reports-says-wi-fi-is-up)).
- **The network the adapter is connected to (since 0.32.7):** is up while the Supervisor calls the adapter connected to it, whatever the scan names, and an empty scan by such an adapter proves nothing ("empty_while_connected"). The Supervisor reads its scan from the adapter's own list, which drops a network after two scans that miss it, but never the one it is connected to. This is why the card, the steps and the settings recommend connecting the adapter to the network the IoT devices use, and give the reason (James, 23 November and 22 December 2026).
- **What a scan proves (since 0.31.4):** a sweep counts only when the radio was listening. It proves nothing when the Supervisor does not answer, when the adapter is gone, when the scan fails, or when it hears nothing at all while another network was heard in the last 24 hours. An empty scan counts only where, in the last 24 hours, a chosen network was heard and no other network ever was. A sweep that proves nothing leaves a network waiting, or missing, as it was. Why: Reifircax's server, its adapter switched off, reported 16 outages in two days on 0.31.2, none with a device down, each an empty scan. The diagnostics download says why the last sweep proved nothing ("adapter_disabled", "scan_error", "empty_with_other_networks" and the rest), with network names hidden as stand-ins.
- **An adapter not connected to a network (since 0.32.6; James, 22 December 2026):** the Supervisor reports "enabled" false for an adapter that is not connected to a network, whether or not one is saved. It says the same of an adapter whose own network has just gone down, which is the outage to catch. So such an adapter is scanned like any other, and believed only when its scan names a network: a chosen network missing while another is named is an outage, by the Confirmation Delay as usual. A scan that names none, empty or failed, proves nothing ("adapter_disabled"). An adapter that has named a network since it lost its connection is then given the 5 minutes a connected one has; any other hands Wi-Fi to the router trackers at once, since it may be switched off. Why: James's rig log shows wlo1 "disabled" for a minute or two at 49 drops of its network from 22 October to 21 December 2026, nearly all his router's nightly reboot. Of two drops of two minutes, 7 December (0.30.23) was recorded as an outage and 19 December (0.32.1) was not: from 0.31.4 to 0.32.5 a disabled adapter was not scanned. The drops of 7 November and 7 December also show that the Supervisor answers a scan by such an adapter. That the answer names the neighbours is proven too: on 22 December 2026, on Walter MacVane's server, a search by the unconnected wlo1 listed his three networks and three neighbours'.
- *Known limit:* where the server hears no network but the chosen ones, an outage of the one it is joined to leaves an empty scan from an adapter not connected, which reads the same as an adapter switched off, so the router trackers decide.
- **When the scan cannot be trusted (since 0.31.4):** while the adapter is gone at the last sweep the Supervisor answered, or not connected and never heard since, or the scan has gone 5 minutes without a sweep that counts, the scan is not set up and the router trackers decide alone, as below; before, the scan stood them down and a real outage went unseen. One sweep that proves nothing, a Supervisor restart or a switch flipped for a minute, changes nothing. Where the adapter in use is gone or not connected, another adapter that is connected is used. An outage the scan declared is handed to the trackers once the scan has gone 5 minutes without a sweep that counts, as if the network were heard: with nothing fallen it ends, and with trackers away their recovery decides. A sweep that counts gives the scan back the lead.
- **A router lost while the scan still holds (since 0.31.5):** at the hand-over, the trackers that left since the scan stopped counting are looked at once, and a burst among them starts the hold, dated from the first to fall, as a burst heard live does. Before, a router that died inside the scan's five minutes sent its trackers away while they stood down, their burst was over when they took over, and the outage was never reported. Trackers away before the scan stopped counting are not counted.
- **Kept across a restart (since 0.31.4):** when a chosen network and when any other network was last heard, and each network confirmed missing with when it went, are kept in the main file beside the outage, under a key 0.31.3 skips, so going back to 0.31.3 during an outage keeps the outage. A heard time is written again once it has moved an hour, so a sweep never writes the file on its own. Kept for another choice of networks, the heard times are not used.
- **From router trackers:** where no network is chosen, or the adapter cannot listen, and router trackers are tied to watched devices, a burst declares instead. Three tied trackers, or a tenth of the tied set if that is more, going from home to not_home inside 60 seconds starts a 60-second hold. The outage is declared if as many are still gone at its end, dated from the first fall.
- **What does not count:** a tracker going unavailable is the router failing and does not count. Nothing counts during the startup grace.
- **Muted devices (since 0.29.0):** a device muted for unavailable, or for everything, is not tied, so it never counts toward declaring. Wi-Fi devices switched at the wall, muted, cannot read as the network going down.
- **Neither:** a house with neither a chosen network nor tied trackers has no Wi-Fi outage and pays nothing for it.

*Proof:* [`test_wifi_scan.py`](../tests/test_wifi_scan.py), [`test_wifi_trusted_devices.py`](../tests/test_wifi_trusted_devices.py), [`test_settings_heal.py`](../tests/test_settings_heal.py), [`test_wifi_restart_resume.py`](../tests/test_wifi_restart_resume.py), [`test_wifi_adapters.py`](../tests/test_wifi_adapters.py), [`test_supervisor_client.py`](../tests/test_supervisor_client.py), [`test_wifi_declaration.py`](../tests/test_wifi_declaration.py), [`test_wifi_declaration_fleet.py`](../tests/test_wifi_declaration_fleet.py), [`test_wifi_outage.py`](../tests/test_wifi_outage.py).

### UP-13 Tying a Device to Its Router Tracker

**A watched device is tied to a router tracker by hardware address only. Names are never matched, at any strength.**
- **The two ways:** a MAC address shared between the tracker and the device's registry connections, or the tracker's full 12-character MAC inside one of the device's identifiers. A picker, the third way, is not built.
- **Renames:** the tie is kept as the tracker's entity ID. It survives a rename because the ties are rebuilt by hardware address, though a renamed tracker starts its wired or wireless score again ([UP-14](#up-14-wired-or-wireless)).
- **The trackers' own integration:** a device published by the integration that supplies the trackers is never tied to that integration's own tracker.

*Proof:* [`test_wifi_declaration.py`](../tests/test_wifi_declaration.py), [`test_wifi_declaration_fleet.py`](../tests/test_wifi_declaration_fleet.py), [`test_wifi_outage.py`](../tests/test_wifi_outage.py).

### UP-14 Wired or Wireless

**A tracker the router marks wired (TP-Link's `connection: wired`, Fritz's `connection_type: LAN`) is never tied, so it never counts toward declaring an outage. A tracker with no marker keeps its tie.**
- **Counting:** wired and wireless readings are counted per tracker, only while it is home. An away tracker keeps what it was last judged.
- **A skipped tracker:** one that comes home reading wireless is checked again, and rejoins once its kept score no longer reads wired. So a long wired history keeps it skipped.
- **Plain statements:** what a router states outright is read as stated. A named network and a band say wireless as plainly as an SSID does.
- **Mixed readings:** a minority below a tenth of a tracker's readings is ignored. At or above a tenth, once it rests on twenty readings, the tracker goes to unknown, which keeps the tie.
- **Kept and published:** the scores and the count of readings the scoring rejected are kept per tracker across restarts. They are published in the diagnostics, with the trackers skipped as wired.

*Proof:* [`test_wifi_medium.py`](../tests/test_wifi_medium.py), [`test_wifi_outage.py`](../tests/test_wifi_outage.py).

### UP-15 What a Wi-Fi Outage Claims

**A Wi-Fi outage claims each device that failed in its first 15 minutes, for the life of the outage, not only while its own tracker is away.** That is a tied device whose tracker fell by then, and any other device whose failure began between the outage's start and 15 minutes after it.
- **Later failures (since 0.28.12):** a device that fails later, or whose tracker falls later, is listed on its own, with its own push. An outage can stand for hours: three Wi-Fi devices switched off at the wall read as one, and on a house with no chosen network it stands until they are powered again. Fifteen minutes covers the 41 seconds to four minutes a real outage's devices take to show it.
- **Radio stacks:** a device a radio stack owns (Zigbee, Z-Wave or Matter) is never claimed. Its own bridge answers for it.
- **Wired devices:** a wired device is claimed, though a wired tracker never counts toward declaring.
- **The lookback:** a tied device whose tracker fell in the outage, and whose own failure began no more than five minutes before the outage's start, belongs to the outage. The start is when the first tracker left, or when the network went if the outage was seen from the host's radio. The outage is then dated from the earliest such failure.
- **The burst hold:** when enough tied devices to declare an outage fail inside one burst window, each one's row waits seven minutes for the router. The outage claims it if one is declared. If not, its row appears, dated from its own failure.
- **While a network is missing from the scan (since 0.32.7):** a trusted Wi-Fi device ([UP-21](#up-21-a-wi-fi-device-that-reports-says-wi-fi-is-up)) that failed no more than five minutes before the first miss, or since, waits in the same way, up to the same seven minutes from its own failure, with a router integration or without one. The outage claims it if one is declared. Heard again, or its wait over, its row appears. Without this the longer delay would let each device's own alert, three and a half minutes after it fails, come before the outage's.
- **Dated from the devices (since 0.32.7):** a scan can go on listing a network for a minute or two after it has gone. Where two or more trusted devices failed within 60 seconds of each other in the five minutes before the first miss, with no trusted device heard after them, the outage starts at the first of them and claims them. One alone may have been unplugged, and keeps its own row.
- **While an outage stands:** a burst device that failed within five minutes before it waits as long as the outage does.
- **The row:** names the network: "The 'Home' Wi-Fi network became unavailable on November 29, 2026 at 3:01 AM."

*Proof:* [`test_wifi_row.py`](../tests/test_wifi_row.py), [`test_wifi_lookback.py`](../tests/test_wifi_lookback.py), [`test_wifi_burst_hold.py`](../tests/test_wifi_burst_hold.py), [`test_wifi_trusted_devices.py`](../tests/test_wifi_trusted_devices.py), [`test_wifi_trace_second.py`](../tests/test_wifi_trace_second.py), [`test_outage_hostile.py`](../tests/test_outage_hostile.py), [`test_wifi_claim_window.py`](../tests/test_wifi_claim_window.py).

### UP-16 Ending a Wi-Fi Outage

**A Wi-Fi outage is ended by the return of the devices that fell in it, not by a count of devices still away.**
- **The fallen set:** the trackers that left no more than 60 seconds before the outage's start or at any time after it. It grows while the outage stands. A tracker already away when the outage began is not a casualty.
- **Coming home:** a member that comes home leaves the set for good. Leaving again later is a new event, though it still counts as a loss during the settle.
- **Hearing the network:** this does not end the outage, unless nothing fell in it. An outage with an empty fallen set ends when the network is heard.
- **Recovering:** begins when the network is heard or 40 percent of the fallen set is home, whichever comes first. The row says so and counts what has not reconnected.
- **The settle:** runs while returns keep arriving. It closes after two checks in a row with none, or at once when the whole set is home. Three losses during the settle reopen the outage and the row goes back to down.
- **At the close:** what is still away is handed back to its own detection after the rejoin window ([UP-08](#up-08-the-rejoin-window)).

*Proof:* [`test_wifi_recovery.py`](../tests/test_wifi_recovery.py), [`test_wifi_recovery_fleet.py`](../tests/test_wifi_recovery_fleet.py), [`test_wifi_outage_fleet.py`](../tests/test_wifi_outage_fleet.py), [`test_wifi_row.py`](../tests/test_wifi_row.py).

### UP-17 Storms and Pollers

**A storm is one integration's entry republishing many devices at once: 15 different devices inside 2 seconds. An integration that updates all its devices at once is a poller, and a poller that stops updating is an outage of its own kind.**
- **The record:** each storm is recorded as a `storm_open` and `storm_closed` pair in the system events and as a row in a series. A storm that starts inside the startup grace is not recorded. The event names stay as they are, for the automations that use them.
- **The words (since 0.28.10):** a storm is told as what was seen, never as a cause: "Alarm.com updated 15 devices at once at 5:34 AM.", its size taken from its own end, in one sentence and one table row. Several in a day: "Tado updated its devices all at once 12 times between 1:02 AM and 4:47 AM, as many as 20 at a time." Device Sentinel cannot know whether an integration reloaded, reconnected or polled, so it never says "reloaded" or "settled".
- **A poller, the lasting verdict (since 0.28.10):** taken at each midnight on every house, whether or not Extended Diagnostics is on. An integration is a poller when its devices are in lockstep, the measure of [STACK-14](Rulebook__08_STACK_Stacks.md#stack-14-problem-sensors-and-polling), or when its storm tally holds 48 or more storms a day on 2 of the last 7 days, which reaches a new install in 2 days. Days are counted by date, so two rows for one day count once. The verdict is stored with the day it was first and last seen, kept across a restart, and dropped after 7 days in which neither holds. Its usual longest gap is the middle of its devices' daily longest gaps when they are in lockstep; for one known by its storms, the larger of the time between storms and the middle of its devices' own longest gaps, so a poller that slows at night keeps its nights. Its devices' own longest gaps are read as the freeze rules read them (since 0.28.11): the newest 14 days, the longest set aside, and a day removed by hand ([FRZ-25](Rulebook__05_FRZ_Freeze.md#frz-25-a-day-removed-by-hand)) not counted, so one stall cannot stretch the threshold for as long as its day is kept. A poller known by lockstep keeps the devices found in step.
- **The devices that move together (since 0.30.3):** at the midnight fold, each integration that stormed keeps the devices that took part in at least half of the day's tallied storms. A day with none, as after a restart, keeps those found before, and a week with no storm drops them. A poller known by its storms is judged on them; a poller known by lockstep keeps those found in step. Its stop is judged on them, and its line names them ([UP-18](#up-18-a-line-on-a-poller)), so an integration whose bridge passes its own devices on together, as an Aqara hub does through Matter, keeps its other devices judged on their own. Without the verdict, each of the bridge's bursts would count as a reconnect and cut every silence short, so its devices would never learn (James, 23 November 2026).
- **A poller, the fast path:** ten or more storms in the last hour, as before, for the first days.
- **What a poller's storms do:** they are still recorded and counted and its devices still learn, but they write no event and no episode stamp, so they never cut a silence short and are never told.
- **A poller stops (since 0.28.10):** its entry still loaded, and none of its watched devices heard for twice its regular gap between updates ([UP-20](#up-20-the-gap-a-poller-is-judged-against)), never less than 10 minutes, outside the startup grace. That is an integration outage of a third kind, beside "went down" and "failed to start": "stopped updating". It has everything an outage has: one Problem List row, "Alarm.com stopped updating: 15 devices not heard from", pushed as any outage ([UP-09](#up-09-pushing-an-outage)); the bus pair; the brief, "Alarm.com stopped updating at 12:30 AM, 15 devices." and "Alarm.com was updating again at 2:59 AM, after 2 days and 11 hours."; resuming across a restart; its devices claimed, not listed; and the gap not learned ([FRZ-12](Rulebook__05_FRZ_Freeze.md#frz-12-what-a-completed-gap-teaches)). Since 0.28.11 a stop is judged on the devices found in step, when the poller is known by them and any of them is the entry's, so a device of the entry on a timer of its own, as Alarm.com's cameras are, cannot hide one; and only real reports count, so a clock step, an unclean restart or a device's return, which rewrite a last-report stamp, neither start nor end one. A stop found after a restart is dated from the restart. It ends at the first device heard, with no hand-back, since a poller returns in one update, and only then: a restart's young run, or a verdict dropped, keeps it open, so a restart in the middle of a stop never tells it over and pushes it again. The push at its end says it was updating again, as the brief does. A one-device entry is that device, judged on its own ([UP-05](#up-05-devices-of-a-down-upstream)).
- **On the notification card (since 0.30.14; James, 29 November 2026):** a stopped poller is its own line, "Tado stopped updating", under Home Assistant's name for the integration, with no "Device" label and no count of unavailable devices, since none is. A network or integration that is down stands on its own line in the same way, above the device lines.
- **Keeping storms:** raw storm rows are kept one hour. At the midnight fold each integration that stormed that day keeps one row: the count, and the middle interval, device count and length.
- **Left out of the tally:** a storm is left out when an upstream outage or a maintenance window was open at its start, or one closed or Home Assistant restarted in the five minutes before. Since 0.28.12 an integration's own outage still open leaves out only that integration's storms: one plug's integration down for a week no longer keeps every poller's storms out, which could take a poller known by its storms off the list.
- **A poller that loads again (since 0.28.12):** an entry told as down or failed that loads again is back, before its devices have said anything, and its silence is counted from its return, or from the broker's for one that rides it, so its time down is never told as a second outage. A stop that becomes a failure is said as a failure, from the same start.
- **The broker's riders (since 0.28.12):** a poller that rides the MQTT broker, MQTT's own devices or Tasmota's, is not told as stopped while the broker is down; the broker's outage is told once.

*Proof:* [`test_poller_verdict.py`](../tests/test_poller_verdict.py), [`test_poller_stop.py`](../tests/test_poller_stop.py), [`test_storm_tally.py`](../tests/test_storm_tally.py), [`test_attribution.py`](../tests/test_attribution.py), [`test_learning_rhythm.py`](../tests/test_learning_rhythm.py), [`test_noisy_integration.py`](../tests/test_noisy_integration.py), [`test_poller_scope.py`](../tests/test_poller_scope.py).

### UP-18 A Line on a Poller

**An integration with three or more unexplained storms a day on two of the last seven days gets one line on the Recommendations tab. Since 0.28.10 it is never advised for exclusion.**
- **The line:** what is true and nothing more: "Tado updates all its devices at once, every 5 minutes. Device Sentinel hears Tado's regular update, not each device. It tells you when the whole integration stops updating, but not when one of its devices fails." Exclude stays a button on the Integrations tab.
- **The Integrations tab:** a poller gives no reason to exclude it.
- **Some of its devices (since 0.30.3):** where the devices that move together are only some of the integration's devices ([UP-17](#up-17-storms-and-pollers)), before the poller verdict as well as after, the line names them: "18 of Matter's 22 devices update together, every 20 minutes. Device Sentinel hears that update, not each of those devices, so it tells you when they all stop, but not when one of them fails. Matter's other devices are judged on their own." Where they all connect through one hub, it names the hub: "The 18 devices on Aqara Hub M3 update together…"
- **When it goes:** the line is gone when the integration quiets or is excluded.

*Proof:* [`test_noisy_integration.py`](../tests/test_noisy_integration.py), [`test_storm_tally.py`](../tests/test_storm_tally.py), [`test_recommendations.py`](../tests/test_recommendations.py), [`test_poller_scope.py`](../tests/test_poller_scope.py).

### UP-19 A Wi-Fi Device's Address, and an Address Two Devices Share

**Since 0.28.0, a Wi-Fi device tied to its router's tracker ([UP-13](#up-13-tying-a-device-to-its-router-tracker)) has the address its router gave it, and the access point it is joined to, kept with each change. Two devices holding one address at once for 10 minutes are flagged.**
- **What is read:** the tracker's `ip` attribute, which every router integration carries, and UniFi's `ap_mac`. Nothing is read from an integration's private state. A row is kept each time either changes, with when, held to the History setting; each device keeps its latest row however old, and at most its newest 200 rows, so a device moving between access points all day cannot fill storage. A value longer than 64 characters is not an address and is not kept.
- **The device page:** IP Address and Access Point, each with when it last changed, in Advanced. An access point a router integration registers as a device with its MAC, as UniFi does, is named by that device; any other reads as its address. Simple shows IP Address only while another device holds it too.
- **Shared:** two devices on two different trackers, both seen connected ("home"), holding one address for 10 minutes. A tracker away keeps its last address as a stale attribute, so it is not counted. One tracker tied to two devices (one piece of hardware shown as two) is not a share.
- **Why it is flagged:** two pieces of hardware answering to one address make either one look like it has stopped working, which is the fault Device Sentinel exists to find.
- **Where it shows:** a card on the Recommendations tab, in Simple too, each row naming the address; and a Repairs card that can only be acknowledged ([REP-01](Rulebook__16_REP_Repairs.md)), advising an address reserved for each device in the router's DHCP settings. Both go away by themselves once each device has its own address.
- **Diagnostics:** the address rows and the flagged addresses are in the download, with every address replaced as all others are.

*Proof:* [`test_wifi_addresses.py`](../tests/test_wifi_addresses.py), [`tools/panel_checks/check_wifi_address.js`](../tools/panel_checks/check_wifi_address.js).

### UP-20 The Gap a Poller Is Judged Against

**Since 0.30.15, the gap a poller's stop is judged against is counted by day: the longest gap between its updates seen on enough days (James, 30 November 2026).** Before, it was its devices' longest gaps of recent days. A tester's Tado asks its cloud every 5 minutes while a room heats and every 30 while none does, so days of heating taught a 5-minute gap and the first quiet night read as Tado stopped updating.
- **What is counted:** each gap between two updates of the integration, from the devices it is judged on ([UP-17](#up-17-storms-and-pollers)); reports less than 5 seconds apart are one update. Each gap is rounded to the nearest step of its band: 1 minute under 5 minutes ("Under 1" up to 4), 5 minutes up to an hour, 15 minutes up to 3 hours, and 1 hour beyond, then "Over 24 h". So 62 minutes counts as 1 hour and 1 hour 40 as 1 hour 45. Each day keeps the steps it saw, never how often. These bands are a start, to be adjusted from testers' houses.
- **Not counted:** a gap that began before the run, before the integration or its broker came back, or across a clock step, and one while its stop or outage is told.
- **Regular:** a step seen on 10 of the last 180 days, or on 3 of the last 14. The 180 days keep a slow speed through weeks without it, as a cold spell's; the 14 days learn a new slower speed within days. A gap seen on two days of an outage is never regular.
- **The gap:** the longer of the two longest regular steps. The stop comes after twice it, never under 10 minutes.
- **A known speed:** where an integration's speed is known, the gap is never shorter: Tado's 30 minutes, from the tester's diary ([STACK-20](Rulebook__08_STACK_Stacks.md#stack-20-tado-devices-their-bridge-and-their-rooms)). So a Tado is listed as stopped updating after 60 minutes with no update from any of its devices.
- **Nothing regular yet:** the known speed where there is one, else the gap found before 0.30.15, so no integration is left unwatched by the update. With neither, a stop is not checked.
- **Kept:** 180 days by integration, counted for an integration read as a poller or one whose speed is known, from its first day.
- **Its page:** an integration that reports on a schedule shows Reporting Gaps between its outages and its devices: two charts, "Last 180 Days" and "Last 14 Days", each bar a step and its height the days it was seen, a dashed line at the days a step needs, each chart's longest regular step in blue and Tado's known gap outlined. The words above them name the steps that integration's own chart uses, so Tado's read "in 5-minute steps", and one that also shows a gap over an hour reads "in 5-minute steps up to an hour, and 15-minute steps up to 3 hours" (James, 30 November 2026). Each title gives the days recorded, "47 days recorded · regular at 10 days", or while there are too few, "Learning: 6 of 10 days recorded". Under them: "Tado's gap measured 30 minutes from the last 180 days and 20 minutes from the last 14 days. In order to eliminate false detection, the larger of the two measurements will be used." Then, where it applies, "Tado's known polling gap is 30 minutes, so a shorter measurement is not used.", or "Tado's gap has not been measured yet. Tado's known polling gap of 30 minutes is used until it is.", and "Tado is listed as Stopped Updating after 60 minutes with no update from any Tado device." Where the 10 minutes decide: "Stopped Updating is never checked sooner than 10 minutes, so Alarm.com is listed as Stopped Updating after 10 minutes with no update from any Alarm.com device." No bar can be removed by hand.

*Proof:* [`test_poller_gaps.py`](../tests/test_poller_gaps.py), [`tools/panel_checks/check_reporting_gaps.js`](../tools/panel_checks/check_reporting_gaps.js).

### UP-21 A Wi-Fi Device That Reports Says Wi-Fi Is Up

**Since 0.32.7 (James, 22 December 2026), while a chosen network is missing from the scan, each report by a trusted Wi-Fi device starts the Confirmation Delay again, as a motion light's timer starts again at each movement.** Three scans can miss a network that is up as well as two can; a device that reports over it settles the question.
- **When it is declared:** three sweeps that count have missed the network, and the Confirmation Delay has gone since the first miss or since the last trusted report after it, whichever is later. The outage is dated from that moment.
- **Trusted:** a watched device whose report must have crossed the house's Wi-Fi. Its integration talks to it on the local network (its manifest's iot_class starts with "local"), is not one read as a poller ([UP-17](#up-17-storms-and-pollers)), and no radio stack owns the device. And it is known to be on Wi-Fi: its router calls it wireless ([UP-14](#up-14-wired-or-wireless)), or it gives its own Wi-Fi signal in dBm and its integration is one whose signal is always that (AirGradient, ESPHome, LIFX, Reolink, Roomba, Shelly, Tasmota, TP-Link Smart Home, WiZ, WLED). A router that calls it wired is believed over the signal. A signal alone proves nothing, since Bluetooth, Thread and hub-paired devices give one.
- **Which network:** a device whose router or own sensor names its network speaks only for that one. One that names none speaks for each chosen network, since Device Sentinel cannot tell.
- **What a report is:** what counts as the device speaking for its own rhythm ([UP-06](#up-06-a-restart-or-outage-says-nothing-about-the-devices)). Becoming unavailable is not one.
- **The limit:** a network missing from each sweep for 30 minutes is down whatever the devices say, dated from the first miss. So a device wrongly trusted, or one on another of the house's networks that names none, delays an outage and never hides it. Meanwhile each device that fails is listed on its own after its wait ([UP-15](#up-15-what-a-wi-fi-outage-claims)).
- **With no trusted device:** the three scans and the delay decide alone.
- **Why two minutes:** over 240 days of five test houses, the longest time with no trusted device heard was under a minute on 236 days and under two minutes on 239, and on the last it was over three. Replaying those houses with a network missed by one scan in ten, in runs, the rule before 0.32.7 made 36 false outages a day, three scans alone 18, and the devices with two minutes none. Not yet proven: a real outage with trusted devices going quiet, which a test at James's house or a tester's asks.
- **Diagnostics:** how many trusted devices there are by integration, how many name their network, and each network's missed scans and last trusted report. No names.

*Proof:* [`test_wifi_trusted_devices.py`](../tests/test_wifi_trusted_devices.py).

### UP-22 Whether the Internet Is Up

**Since 0.33.1 (James, 27 December 2026), Device Sentinel says when the house's internet goes down and when it is back. It asks what the house knows and sends nothing out itself.** On the night of 27 December James's internet was gone for 52 minutes and nothing said so. James: "it is the integration that will tell us", and "We measure first. See what we can get."
- **Who decides:** the sensors chosen in Settings, Internet. Home Assistant OS's own check decides where none is chosen, or while none of the chosen has a reading. With several chosen, the internet is down when each one with a reading says so, as for a router with two connections, and up when any says so.
- **Any one of them, where a person has it so (since 0.33.8; James, 30 December 2026):** "if the user wants speed, then he can choose one...and if one goes down, it internet is reported down. Obviously, unavailable and unknonw should be ignored." Report the Internet Down When, under Internet Sensors, is All of the Sensors Say So unless changed. With Any One, the internet is down when any chosen sensor says so and back when none does. A sensor that said it is down and then loses its reading is waited for, half an hour at most, since a router that restarts takes its sensor with it; one that had not said so is ignored. The two minutes stay. Home Assistant OS is not one of them: it decides only where none of the chosen has a reading.
- **The sensors offered:** those of FRITZ!Box Tools, Freebox, SFR Box, SMLIGHT, TP-Link Omada (online detection) and UPnP/IGD, a Ping sensor whose host is out on the internet, and any other connectivity sensor, or sensor reading online or offline, with "internet" or "WAN" in its name. Any entity can be typed in. A sensor of class problem is read the other way round.
- **A source that has never said the internet is up decides nothing:** Home Assistant OS says it is down for good on a network that blocks the page it tests. The page lists it as "Down since Device Sentinel first asked, so it is not used".
- **Home Assistant OS:** tests its own connection, and the Supervisor passes each change on as it finds it, with what it last knew read every five minutes at most. It can take minutes to notice: 8 and a half after James's router. A Container or Core install has none.
- **The hold:** two minutes and two of the minute's checks, both for going and for coming back. James's router restarts each night at 03:01 and cut the connection for 31 to 63 seconds on each of eight nights. Both ends are dated from when they were first said. No reading changes nothing. An outage is not declared in the first minutes after a restart ([WATCH-10](Rulebook__02_WATCH_What_Is_Watched.md#watch-10-the-startup-grace)), since after a power cut a router is up minutes after Home Assistant; one that lasts past them is dated from when it was first said.
- **A router that goes with its connection:** its sensor becomes unavailable, and Home Assistant OS decides. Its word from before the outage does not end it: only one said since does.
- **What is said:** two phone alerts to the targets an outage goes to ([UP-09](#up-09-pushing-an-outage)), "The internet went down at 2:22 AM." and "The internet came back at 3:15 AM after 52m.", the second silent and in place of the first. James: "send both just in case it does get out." The bus events of [UP-10](#up-10-the-upstream-bus-events) with kind "internet", 0 devices and no device ids. A row on the Networks tab with its page ([DASH-17](Rulebook__14_DASH_Dashboard.md#dash-17-the-networks-tab)), and the Daily Brief ([BRIEF-03](Rulebook__13_BRIEF_Daily_Brief.md#brief-03-house-events-in-in-short)). An outage at the same time each day can be marked expected ([DASH-18](Rulebook__14_DASH_Dashboard.md#dash-18-a-networks-outage-patterns-and-radio-noise)).
- **Never on the Problem List (James, 27 December 2026):** "only what actually goes down with it right now." A device that fails during an outage is judged and listed as at any other time, and nothing says yet that the internet was the cause.
- **What is measured:** each source's changes, chosen or not, for 30 days and 400 changes at most; and for the last 20 outages, each integration whose entities became unavailable from 15 minutes before it to its end, when the first went, how many, and when all were back, watched for 30 minutes after. An outage Home Assistant started during adds no integration, since each state is then dated from the start. The page shows the last outage's, saying the internet may not be the cause of each.
- **Before it was watched (since 0.33.2):** until Device Sentinel has watched the internet for the 30 days the tab covers, the row reads "None since Dec 28, 07:17" and the page adds "when Device Sentinel began to watch it", never "None in 30 days": an outage before that is not known. The moment is kept with the record; one of 0.33.1 without it takes its first news.
- **Where nothing could say so (since 0.33.11; James, 30 December 2026: "If you don't use HAOS, do we need a recommendation card to choose an internet sensor?"):** a written recommendation, Internet Outages Can't Be Detected, gives the reason and the way out. At once, outside the startup grace: no Home Assistant OS and no sensor chosen, or no chosen sensor left in Home Assistant and no Home Assistant OS to decide. After an hour, since each may only be slow: chosen sensors that have not once said the internet is up, or Home Assistant OS whose check has only ever failed. It names up to three sensors the house has, else the Ping integration with 1.1.1.1. A chosen sensor that said so before and is quiet now is no reason. It is a problem, not a part of setting up, so no step holds it back ([REC-16](Rulebook__15_REC_Recommendations.md)).
- **Across a restart:** an open outage is kept and ends once. One that nothing in the house can end any more, its sensor no longer chosen on a house without Home Assistant OS, is closed with no alert.

*Proof:* [`test_internet.py`](../tests/test_internet.py), [`check_internet.js`](../tools/panel_checks/check_internet.js).
