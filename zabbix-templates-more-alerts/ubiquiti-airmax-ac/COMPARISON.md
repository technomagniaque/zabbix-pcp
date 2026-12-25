# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/ubiquiti-airmax-ac/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 15 | the same; "Link down" and "Ethernet speed degraded" are corrected, the ping alert has an adjustable delay, and 3 stay silent when a more precise alert applies |
| Added alerts | — | 18 |
| Added items | — | the number of interfaces reported (no request to the device) |
| To configure | nothing | nothing for one end; two macros and one dependency when [both ends](#both-ends-of-a-bridge) are monitored |
| Suits | a link watched among others, few alerts wanted | the bridge that a whole building depends on |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

The units and the usual level of each value come from one SNMP reading of each end of a real bridge (LiteBeam 5AC, some hundred meters, -40 dBm, 1 to 2 dB between the chains).
The thresholds are usual values, not measured over a season: adapt them with the macros.

## The radio link

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Ubiquiti airMAX: Station {#STA.NAME} ({#STA.IP}): Link keeps dropping | AVERAGE | 4 new connections in 24h, restarts of this device left out | The standard alert needs 2 minutes without any station, and closes at once | Loose bracket in the wind, radar on a DFS channel |
| Ubiquiti airMAX: A station is missing | AVERAGE | 0.5 below the average number of the last 7 days, for 15m | With several stations, the standard alert waits until all of them are gone | One building of three without network |
| Ubiquiti airMAX: Noise almost covers the signal | AVERAGE | less than 15 dB between them for 15m | The standard version collects the noise and never reads it | New transmitter on the same channel |
| Ubiquiti airMAX: Station {#STA.NAME} ({#STA.IP}): Signal is weaker than usual | WARNING | 6 dB below the last week, or below 4 weeks ago, for 6h | The standard alert waits for -72 dBm: a bridge at -40 dBm can lose 99.9% of its power before it opens | Antenna moved by the wind, snow on the dish, tree that grows |
| Ubiquiti airMAX: Noise is higher than usual | WARNING | 6 dB above the last week, or above 4 weeks ago, for 6h | Same, before the link suffers | Neighbour with a new bridge |
| Ubiquiti airMAX: One polarization is much weaker than the other | WARNING | 6 dB between the chains for 30m | The total signal hardly moves when one chain is lost | Water in the feed, antenna that turned on its mast |
| Ubiquiti airMAX: Station {#STA.NAME} ({#STA.IP}): Capacity is lower than usual | WARNING | less than 60% of the last week for 12h, in one direction | It also shows a fault of the far end, which its own values hide from this one | Far end with a failing chain or its own noise |
| Ubiquiti airMAX: Station {#STA.NAME} ({#STA.IP}): Radio link is saturated | WARNING | 90% of the air time for 15m | No standard alert reads the air time | Backup that fills the bridge |
| Ubiquiti airMAX: Radio channel keeps changing | WARNING | 3 changes in 24h | Each change cuts the link and nothing told it | Radar near a DFS channel |

**Weather.** A shower or a storm lowers the signal for some minutes. The alerts that compare with the usual level need 6 to 12 hours, so it opens none of them; a test checks it.
Only the standard "Weak wireless signal" may open, if the signal goes under `{$AIRMAX.SIGNAL.WARN}`. Snow that stays on a dish does open "Signal is weaker than usual", on purpose.

## The device

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Ubiquiti airMAX: Device keeps restarting | HIGH | 3 restarts in 24h | Each restart is only an *Information*, closed after 10 minutes | Weak PoE injector, water in the cable |
| Ubiquiti airMAX: No SNMP data although the device answers to ping | AVERAGE | 15m without the uptime, while the ping answers | The standard alert is a *Warning* and says nothing when the availability is unknown | SNMP switched off by an update |
| Ubiquiti airMAX: Contact is lost and comes back again and again | AVERAGE | 4 cuts in 24h, restarts left out | The standard alert needs 3 missed readings in a row, and closes at once | Wet connector |
| Ubiquiti airMAX: Radio values are no longer read | AVERAGE | 15m without one of the two radio walks, while the uptime is read | Every alert about the link is blind and nothing tells it | Walk longer than the SNMP timeout |
| Ubiquiti airMAX: Interface states are no longer read | AVERAGE | 15m without the interface walk, while the uptime is read | Same for the Ethernet link | Same |
| Ubiquiti airMAX: Packets are lost again and again | WARNING | some packets lost in 20 readings within 1h | The standard alert needs 5 bad minutes in a row | Link at its limit |

## The Ethernet link

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Ubiquiti airMAX: Wired link {#IFNAME}: Goes down and up | WARNING | 6 changes in 24h | Each cut closes on its own. On the far end the ping does not see them: it goes through the air | Loose or wet connector |
| Ubiquiti airMAX: Wired link {#IFNAME}: Frames are damaged all the time | WARNING | 100 damaged frames in 1h, at its start and at its end | The standard alert needs more than 2 per second during 5 minutes | Water in the cable, weeks before the cut |
| Ubiquiti airMAX: Wired link {#IFNAME}: Traffic counters are no longer read | WARNING | 15m without them, while the rest is read | Traffic and errors are blind and nothing tells it | Device too busy for one walk per second |

## Both ends of a bridge

Zabbix reaches the far end **through** the bridge. When the link is cut, the near end sees no station and the far end no longer answers: two alerts for one cause.
To receive one, on the host of the **far** end:

1. Set `{$AIRMAX.PING.WINDOW}` to `4m`. "Unavailable by ICMP ping" then opens after "Wireless link down" of the near end, which needs 2 minutes; with the default it would open first.
2. Open the trigger "Unavailable by ICMP ping" of the host, tab *Dependencies*, *Add host trigger*: choose "Wireless link down" **and** "Unavailable by ICMP ping" of the near end.
3. Set `{$AIRMAX.LINK.CONTROL}` to `0`. The near end alone then tells the drops, the loss of signal, the capacity, the saturation and the repeated cuts.

Give the same dependency to the ping alerts of the other devices of the far building. Three things to know:

- The noise and the chains stay watched on both ends, because each one measures its own. An antenna that turned lowers a chain on both: that makes two alerts.
- With step 3, a signal that is weak on the far end only is told by "Capacity is lower than usual" of the near end. Leave the macro at `1` if you prefer two alerts to a less precise one.
- A far end that keeps restarting opens "Device keeps restarting" on its host and, from the 4th time, "Link keeps dropping" on the near one. Zabbix has no dependency for a discovered alert on another host. The first one gives the cause.

## Changed behaviour

| Object | Change | Why |
|---|---|---|
| "Link down" | Needs 3 minutes. *High* on an Ethernet port, *Information* on the others. Also opens when the interface leaves the table | On the far end, the device answers through the radio while the building behind it is cut off. On the radio interfaces, "Wireless link down" already tells it |
| "Ethernet speed degraded" | Opens when the link runs below `{$AIRMAX.IF.SPEED.MIN}` Mbit/s for 5 minutes, and stays open as long as it does. Wired interfaces only | The standard version compares a value with the one before: the alert closes when the same slow speed is stored again, at most 6 hours later, and a cable that is bad from the first day is never told |
| "Unavailable by ICMP ping" | The delay is a macro, by default the same 3 readings | See [both ends](#both-ends-of-a-bridge) |
| "Weak wireless signal", "Device has been restarted", "No SNMP data collection" | Wait for the more precise alert | One cause raises one alert |
| State and speed of the interfaces | Stored at each reading, not only when they change | An alert can then check that several readings agree, instead of opening on an old value |
| SNR and memory utilization | Computed from the SNMP walk itself | As calculated items they are unsupported until the first values, and the SNR goes on with old values when the walk stops |
| A value that is missing from an answer | Left out. In the standard version the item becomes unsupported | Zabbix does not evaluate an alert that reads an unsupported item |
| A station or an interface that disappears | Keeps its items for 7 days | Zabbix disabled them at once, with their alerts |

The three alerts whose expression changed count as different ones when a host moves between the versions: see step 5 of the [guide](../README.md#move-from-one-version-to-the-other).

## Not verified on a real device

Every value that an added alert reads was seen in the answer of a real device, but at rest. Nobody has watched these ones move:

| Object | Consequence |
|---|---|
| State of `eth0` when the cable is unplugged | The alerts cover "down", "lower layer down" and an interface that leaves the table. If airOS says something else, "Link down" does not open |
| `ifInErrors` of the Ethernet port | A driver may leave it at zero: "Frames are damaged all the time" then never opens |
| Air time under load | Read as tenths of a percent, as in the standard version. If the unit is different, "Radio link is saturated" opens too late or never |
| Values of a chain that is dead | Expected far below the other one. A firmware that leaves it out of the table shows only a lower capacity |
| Station table while the link is down | The alerts work whether the station leaves the table or stays in it |

## What this template cannot see

- **Temperature** of the device: airOS does not give it by SNMP.
- The spectrum: airView shows it, SNMP does not. The noise is one number for the whole channel.
- An alignment that was never good: the alerts compare with the usual level, so check the signal against the calculator of the manufacturer on the first day.
- A slow loss of signal during the first 4 weeks is compared with the previous week only.
- The uptime counter goes back to zero after 497 days: "Device has been restarted" then opens once.
