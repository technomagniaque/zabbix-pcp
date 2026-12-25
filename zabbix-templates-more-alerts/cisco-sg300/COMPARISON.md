# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/cisco-sg300/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 19 | the same; "Link down" becomes an *Information*, "In half-duplex mode" is corrected, and 9 stay silent when a more precise alert applies |
| Added alerts | — | 34 |
| Added items | — | for the switch: the state of its configuration, the number of ports with a link, two more SNMP walks; for each port: the time of the last link change and four PoE event counters |
| To configure | nothing | tell which ports matter: see the [README](README.md#tell-it-which-ports-matter) |
| Suits | a switch watched among others, few alerts wanted | the switch that everything depends on, or that powers access points, cameras and phones |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

No threshold comes from the history of a real switch: they come from the standards, from the standard version and from usual values.
Adapt them with the macros after some normal days.

## The switch

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Cisco SG300: Device keeps restarting | HIGH | 3 restarts in 24h | Each restart is only an *Information*, closed after 10 minutes | Failing power adapter, overheating |
| Cisco SG300: No SNMP data although the device answers to ping | AVERAGE | 15m without the uptime, while the ping answers | The standard alert is a *Warning* and says nothing when the availability is unknown | SNMP lost after a restart |
| Cisco SG300: Port states are no longer read | AVERAGE | 15m without the interface walk, while the uptime is read | Every link alert is blind and nothing tells it | Walk longer than the SNMP timeout |
| Cisco SG300: Several ports lost their link at the same time | AVERAGE | 4 ports and half of the active ones, within 10m | One alert per port hides a shared cause | Power cut in one room, dead group of ports |
| Cisco SG300: Configuration was lost at the restart | AVERAGE | name, location or contact different, read less than 2h after a restart | Nothing told that the switch forgot its VLANs | Changes never saved, return to the factory settings |
| Cisco SG300: CPU is saturated | AVERAGE | 99% all the time for 30m | The standard threshold (90%) is close to the usual level of this switch | Loop, spanning tree that no longer works |
| Cisco SG300: CPU utilization is far above the last 7 days | WARNING | 25 points above the average, for 1h | A switch that usually runs at 20% can rise to 80% without a word | Start of a loop, scan of the network |
| Cisco SG300: Packets are lost again and again | WARNING | some packets lost in 15 minutes out of 1h | The standard alert needs 5 bad minutes in a row | Bad cable on the way to the switch |
| Cisco SG300: Running configuration is not saved | INFO | not saved at each reading of the last 24h | These switches do not save by themselves. *Information* because the value was [not verified on a real switch](#not-verified-on-a-real-switch) | Changes lost at the next power cut |
| Cisco SG300: Name, location or contact has changed | INFO | new value, closes within 12h | Explains a change, or shows one that nobody made | Another device at the same address |
| Cisco SG300: Chassis {#ENT.NAME}: Device has been replaced | INFO | new serial number, closes within 12h | Same | Replacement without the configuration |

## Fans and power supplies

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Cisco SG300: Fan {#FAN.DESCR}: Has disappeared | AVERAGE | absent for 5m, present within 7 days | Zabbix disabled the items of a lost fan, without a word | Dead or removed fan |
| Cisco SG300: Power supply {#PSU.DESCR}: Has disappeared | AVERAGE | same | Same | Redundancy lost |
| Cisco SG300: Power supply {#PSU.DESCR}: State changes again and again | AVERAGE | 4 changes in 24h | Each change closes on its own | Loose power cable, failing supply |
| Cisco SG300: Fan {#FAN.DESCR}: State changes again and again | WARNING | 4 changes in 24h | Same | Worn fan |
| Cisco SG300: Power supply {#PSU.DESCR}: Backup supply is in use | WARNING | state backingUp | The standard version does not know this state | Main supply dead, switch still up |
| Cisco SG300: Fan {#FAN.DESCR}: State cannot be read | WARNING | state notAvailable or readingFailed | Same | Blind sensor |
| Cisco SG300: Power supply {#PSU.DESCR}: State cannot be read | WARNING | same | Same | Same |

## PoE

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Cisco SG300: PoE PSE {#SNMPINDEX}: Power is cut on all the ports | HIGH | controller off or faulty, 0 W for 3m, power used within 24h | The same *Warning* as a controller that nobody uses | All access points and cameras dead |
| Cisco SG300: Interface {#IFNAME}: Important powered device has no power | HIGH | 3m, ports that you declare | The standard alert is the same for a spare phone and for the only access point | Access point or camera dead |
| Cisco SG300: Interface {#IFNAME}: Power was cut by an overload or a short circuit | AVERAGE | 1 event within 1h | A cut shorter than one minute is not seen in the state of the port | Wet or damaged cable |
| Cisco SG300: Interface {#IFNAME}: Power was refused to a device | AVERAGE | 1 event within 1h | The port only shows "searching" | New device on a full PoE budget |
| Cisco SG300: PoE PSE {#SNMPINDEX}: Power budget is exhausted | AVERAGE | 97% for 5m | One level only in the standard version, at 90% | Ports of low priority cut |
| Cisco SG300: PoE PSE {#SNMPINDEX}: Power budget is smaller than before | AVERAGE | less than within 7 days | No standard alert reads the budget | Power supply or stack member lost |
| Cisco SG300: PoE PSE {#SNMPINDEX}: PoE data is no longer read | AVERAGE | 15m without the PoE walk, while the uptime is read | Every PoE alert is blind and nothing tells it | SNMP view changed |
| Cisco SG300: Interface {#IFNAME}: Powered device keeps losing its power | WARNING | 3 losses within 1h | A cut of a few seconds is not seen in the state of the port | Loose cable, device that restarts in a loop |
| Cisco SG300: Interface {#IFNAME}: Powered device draws almost nothing | WARNING | below 20% of the average of 7 days for 30m, and 2 W on average at least | The port still says "delivering power" | Access point that hangs |
| Cisco SG300: Interface {#IFNAME}: PoE voltage is out of range | WARNING | outside 44 to 57 V for 10m | No standard alert reads it | Failing power supply |

## Links

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Cisco SG300: Interface {#IFNAME}({#IFALIAS}): Important port is down | HIGH | 2m, port enabled, ports that you declare | The standard alert is the same for a computer and for the uplink | Server, uplink or access point cut off |
| Cisco SG300: Interface {#IFNAME}({#IFALIAS}): Important port has been disabled | AVERAGE | disabled in the configuration, ports that you declare | Nothing told it, and a disabled port has no other alert | Mistake on the page of the ports |
| Cisco SG300: Interface {#IFNAME}({#IFALIAS}): Important port is unstable | AVERAGE | 6 link changes in 24h, ports that you declare | Each cut closes on its own, or is too short to be seen | Bad cable of an uplink |
| Cisco SG300: Interface {#IFNAME}({#IFALIAS}): Link keeps going down and up | WARNING | 10 link changes in 1h | Same | Damaged cable, device that restarts in a loop |
| Cisco SG300: Interface {#IFNAME}({#IFALIAS}): Link is slower than before | WARNING | below the best speed of 7 days, for 15m, ports that you declare | A slow link still looks up | One damaged pair: 100 Mbit/s instead of 1 Gbit/s |
| Cisco SG300: Interface {#IFNAME}({#IFALIAS}): Port has been disabled | INFO | enabled before, disabled now, on a port that is not declared as important; closes within 6h | Explains a port that no longer works | Mistake on the page of the ports |

## Changed behaviour

| Object | Change | Why |
|---|---|---|
| "Link down" | *Information* instead of *Average* | It opens for any port, so every computer that is switched off in the evening opened an *Average* alert. The ports that you declare have a *High* one instead |
| "In half-duplex mode" | Needs 5 minutes of link and half duplex, instead of the last values. The duplex is stored at each reading | A port without link answers "half duplex". When the link comes back, its state is stored just before its duplex, and the alert opened for a second at each return of a link |
| State of a link, of the PoE of a port, of the PoE of the switch | Stored at each reading, instead of when it changes and every 6 hours | "Link down", "PoE fault", "PoE stopped delivering power", "PSE is faulty" and "PSE is off" wait for a more serious alert. When one value closes both, Zabbix closes the one that waits at the next stored value: it stayed open for up to 6 hours |
| A value that is missing from an answer | Left out. In the standard version the item becomes unsupported | Zabbix does not evaluate an alert that reads an unsupported item: one missing column muted alerts about something else |
| A fan or power supply that leaves the table | Counts as "notPresent", and its items stay for 7 days | Otherwise the loss switches off its own alert |
| Models without PoE | The PoE discovery rules find nothing, without an error | In the standard version they must be disabled by hand |
| "Device has been restarted", "No SNMP data collection", "High CPU utilization", "PSE is faulty", "PSE is off", "High power budget usage", "PoE fault", "PoE stopped delivering power", "Link down" | Wait for the more precise alert | One cause raises one alert |

## With RMON by SNMP on the same switch

Link both: [`rmon`](../rmon/) reads the traffic and the frames, this template reads the switch. What to leave to whom:

| Subject | Leave it to | How to avoid two alerts for one cause |
|---|---|---|
| Traffic, saturated link, frame errors, broadcast storm, loop | `rmon` | nothing to do: this template has no such alert |
| Processor, restart, fans, power, PoE, configuration, speed | this template | nothing to do: `rmon` has no such alert |
| Port that must never go down | this template, with `{$SG300.IF.CRITICAL}` | do **not** declare the same port in `{$RMON.IF.CRITICAL}`, or a cut link opens two *High* alerts. Declare it there only if you also want to know that a link is up but carries nothing |
| Port that powers an important device | `{$SG300.POE.CRITICAL}` | do not declare it in `{$SG300.IF.CRITICAL}` too: without power, its link is down as well |
| Duplex | both: this template tells that a port is in half duplex, `rmon` that frames are damaged because the two sides differ | with `rmon`, disable "In half-duplex mode" on the host if you use old half-duplex devices |
| SNMP no longer answers | this template | "No statistics data" of `rmon` (*Warning*) opens too. Notify on *Average* and above, or disable it on the host |
| Uplink of the switch cut | this template cannot tell it: the server no longer reaches the switch ("Unavailable by ICMP ping") | nothing to do |

Zabbix has no dependency between the alerts of two templates that are not always linked together, so these double alerts cannot be hidden automatically.

## Not verified on a real switch

These objects are in the MIB files, but no real SG300 was asked for them. If the firmware does not have one, its items stay empty and its alerts never open.

| Object | Alerts that need it |
|---|---|
| `rlRunningCDBequalToStartupCDB` | "Running configuration is not saved". The name of the object says "equal", its description says "there are changes": if the alert opens on a saved switch, set `{$SG300.CONFIG.UNSAVED}` to `1`. The alert is an *Information* until someone checks it; raise its severity once you have |
| `ifLastChange` | "Important port is unstable", "Link keeps going down and up" |
| `pethPsePortMPSAbsentCounter`, `PowerDeniedCounter`, `OverLoadCounter`, `ShortCounter` | the three PoE alerts about events |

## What this template cannot see

- **Memory and temperature**: the standard version explains why no object of these switches could be trusted. The fans, the power supplies and the processor are the only signs of heat.
- A device that hangs while its link is up and its PoE power is as usual: watch it with its own template or a ping.
- A port suspended by the switch (loop, security): it only looks down. The reason is in the log of the switch.
- The uptime counter goes back to zero after 497 days: "Device has been restarted" then opens once.
