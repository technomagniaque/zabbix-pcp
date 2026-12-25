# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/tplink-eap225-outdoor/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 11 | the same; "Link down" becomes an *Information*, "Ethernet speed degraded" is corrected, and 2 stay silent when a more precise alert applies |
| Added alerts | — | 16 |
| Added items | — | the number of Wi-Fi interfaces in service (no request to the access point), and the time of the last change of the Ethernet link (one small walk per minute) |
| To configure | nothing | two cases only: see the [README](README.md#two-settings-to-check) |
| Suits | an access point watched among others, few alerts wanted | the access point that everybody uses, or one outdoors, where water reaches the cable first |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

No threshold comes from the history of a real access point: they are usual values. Adapt them with the macros after some normal days.

## The access point

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| TP-Link EAP225: Device keeps restarting | HIGH | 3 restarts in 24h | Each restart is only an *Information*, closed after 10 minutes | Weak PoE injector, water in the cable, overheating |
| TP-Link EAP225: No SNMP data although the device answers to ping | AVERAGE | 15m without the uptime, while the ping answers | The standard alert is a *Warning* and says nothing when the availability is unknown | Return to the factory settings: SNMP is lost, and the Wi-Fi networks too |
| TP-Link EAP225: Contact is lost and comes back again and again | AVERAGE | 4 cuts in 24h, restarts left out | The standard alert needs 3 missed readings in a row, and closes at once | Wet connector: the link drops for some seconds |
| TP-Link EAP225: Interface states are no longer read | AVERAGE | 15m without the interface walk, while the uptime is read | Every alert about a radio or the cable is blind and nothing tells it | Walk longer than the SNMP timeout |
| TP-Link EAP225: Packets are lost again and again | WARNING | some packets lost in 20 readings within 1h | The standard alert needs 5 bad minutes in a row | Damaged cable |

## Wi-Fi

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| TP-Link EAP225: Wi-Fi is off, no radio is in service | HIGH | no Wi-Fi interface up for 5m, some within 7 days | The ping still answers: nothing said that nobody can connect | Radios disabled, driver that crashed |
| TP-Link EAP225: A radio or a wireless network has stopped | AVERAGE | fewer Wi-Fi interfaces than within 7 days, for 15m | Zabbix disabled the items of an interface that leaves the table, without a word | 5 GHz band dead |
| TP-Link EAP225: Radios stop and start again and again | WARNING | 6 changes in 1h | Each stop closes on its own | Radar near a 5 GHz channel, weak power supply |
| TP-Link EAP225: All the clients left at the same time | WARNING | at least 5 clients for 30m, then none within about 10m | No standard alert reads the number of clients | Radio that hangs while it says that it is up, password server down |
| TP-Link EAP225: No client, unlike the last 3 weeks at this hour | WARNING | none for 1h, at least 1 all the time at this hour of the last 3 weeks | Same, for a home or a small site. An empty night is normal and never opens it | Same |
| TP-Link EAP225: Too many clients | WARNING | more than 50 for 15m | Same | Slow Wi-Fi for everybody |

## The Ethernet link

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| TP-Link EAP225: Wired link {#IFNAME}: Frames are damaged all the time | WARNING | 100 damaged frames in 1h, at its start and at its end | The standard alert needs more than 2 per second during 5 minutes | Water in the cable, weeks before the cut |
| TP-Link EAP225: Wired link {#IFNAME}: Flood of broadcast frames | WARNING | 1000 per second for 5m | The access point repeats them on the air at the lowest speed | Loop on a switch: Wi-Fi unusable |
| TP-Link EAP225: Wired link {#IFNAME}: Link is saturated | WARNING | 90% of the speed for 15m | No standard alert reads the traffic | Link at 100 Mbit/s that slows down everybody |
| TP-Link EAP225: Wired link {#IFNAME}: Traffic counters are no longer read | WARNING | 15m without them, while the rest is read | Traffic and errors are blind and nothing tells it | Access point too busy for one walk per second |
| TP-Link EAP225: Wired link goes down and up | INFO | 6 changes in 24h, restarts left out | A cut of one second is not seen by the ping. *Information* because the value was [not verified](#not-verified-on-a-real-access-point) | Loose or wet connector |

## Changed behaviour

| Object | Change | Why |
|---|---|---|
| "Ethernet speed degraded" | Opens when the link runs below `{$EAP225.IF.SPEED.MIN}` Mbit/s for 5 minutes, and stays open as long as it does. Wired interfaces only | The standard version compares a value with the one before: the alert closes when the same slow speed is stored again, at most 12 hours later, and a cable that is bad from the first day is never told |
| "Link down" | *Information* instead of *Average* | One radio that stops takes down two interfaces, hence two alerts for one cause. The alerts about the radios replace it |
| An interface that leaves the table | Counts as "notPresent", and its items stay for 7 days | Zabbix disabled them at once: nobody could see which one is missing |
| A value that is missing from an answer | Left out. In the standard version the item becomes unsupported | Zabbix does not evaluate an alert that reads an unsupported item |
| "Device has been restarted", "No SNMP data collection" | Wait for the more precise alert | One cause raises one alert |

The corrected "Ethernet speed degraded" counts as a different alert when a host moves between the versions: see step 5 of the [guide](../README.md#move-from-one-version-to-the-other).

## Not verified on a real access point

| Object | Consequence |
|---|---|
| `ifLastChange` | The firmware has this column, but nobody has watched it move. If it does not, "Wired link goes down and up" never opens |
| What the interface table shows when a radio is switched off | The alerts cover both cases: interface down, or gone from the table. A firmware that keeps the interface up shows nothing: only the alerts about the clients remain |
| `ifInNUcastPkts` and `ifInErrors` of the Ethernet port | The firmware answers, but a driver may leave them at zero. Their alerts then never open |

## What this template cannot see

- **Processor, memory and temperature**: the firmware does not give them by SNMP.
- The channel, the noise and the signal of the clients: same. A Wi-Fi that is slow because of the neighbours stays invisible.
- The clients of each band or network: only the total is known.
- The uptime counter goes back to zero after 497 days: "Device has been restarted" then opens once.
