# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/xikestor-sks8300/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 11 | the same; "Link down" becomes an *Information*, and 5 stay silent when a more precise alert applies |
| Added alerts | — | 24 |
| Added items | — | 3, computed from data that is already collected: ports with a link, size of the saved configuration, size of the firmware image. No request added |
| To configure | nothing | tell which ports matter: see the [README](README.md#tell-it-which-ports-matter) |
| Suits | a switch watched among others, few alerts wanted | the 10G switch that servers, storage or the uplink depend on |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

No threshold comes from the long history of a real switch: they come from a few real readings (processor 11 to 27%, memory 44%), from the standard version and
from usual values. Adapt them with the macros after some normal days.

## Availability and restarts

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| XikeStor SKS8300: Device keeps restarting | HIGH | 3 restarts in 24h, one of them within 6h | Each restart is only an *Information*, closed after 10 minutes | Failing power adapter, overheating |
| XikeStor SKS8300: No SNMP data although the device answers to ping | AVERAGE | 15m without the uptime, while the ping answers | The standard alert is a *Warning* and says nothing when the availability is unknown | SNMP lost after a restart |
| XikeStor SKS8300: CPU, memory and flash are no longer read | AVERAGE | 15m without the private walk, while the uptime is read | These values have no public description: a new firmware can move them, and nothing told it | Firmware update |
| XikeStor SKS8300: Port states are no longer read | AVERAGE | 15m without the interface walk, while the uptime is read | Every link alert is blind and nothing tells it | Walk longer than the SNMP timeout |
| XikeStor SKS8300: Contact is lost and comes back again and again | WARNING | 4 cuts in 24h without a restart, one of them within 6h | The standard alert needs 3 lost pings in a row; shorter cuts are never told | Failing module on the way to the switch |
| XikeStor SKS8300: Packets are lost again and again | WARNING | some packets lost in 15 minutes out of 1h | The standard alert needs 5 bad minutes in a row | Dirty fiber, bad cable |

## Processor, memory and files

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| XikeStor SKS8300: Memory is exhausted | HIGH | 97% for 10m | One level only in the standard version, at 90% | Switch that hangs |
| XikeStor SKS8300: CPU is saturated | AVERAGE | 97% (5-minute average) all the time for 30m | The same *Warning* for 5 busy minutes and for a processor that is stuck | Loop, spanning tree that no longer works |
| XikeStor SKS8300: Saved configuration has disappeared | AVERAGE | no startup.cfg for 15m, present within 7 days | Nothing told that a restart would bring back the factory settings | File deleted by mistake, interrupted save |
| XikeStor SKS8300: Firmware image has disappeared | AVERAGE | no .img file for 15m, present within 7 days | Nothing told that the switch may not start again | Interrupted firmware update |
| XikeStor SKS8300: Configuration was lost at the restart | AVERAGE | name, location or contact different, read less than 2h after a restart | Nothing told that the switch forgot its VLANs | Changes never saved, return to the factory settings |
| XikeStor SKS8300: CPU utilization is far above the last 7 days | WARNING | 25 points above the average, for 1h | This switch usually runs near 15%: it can rise to 85% without a word | Start of a loop, scan of the network |
| XikeStor SKS8300: Memory utilization is far above the last 7 days | WARNING | 15 points above the average, for 1h | The memory hardly moves (44%): a jump is a sign long before 90% | Flood of addresses, faulty function |
| XikeStor SKS8300: Memory utilization grows week after week | WARNING | 8 points above the same day 4 weeks ago | A slow leak is invisible until the switch hangs | Memory leak of the firmware |
| XikeStor SKS8300: Saved configuration has changed | INFO | new size of startup.cfg, closes after 1h | Explains a change, or shows one that nobody made | Change made by someone else |
| XikeStor SKS8300: Name, location or contact has changed | INFO | new value, closes within 12h | Same | Another device at the same address |
| XikeStor SKS8300: Chassis {#ENT.NAME}: Device has been replaced | INFO | new serial number, closes within 12h | Same | Replacement without the configuration |

## Links

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| XikeStor SKS8300: Interface {#IFNAME}({#IFALIAS}): Important port is down | HIGH | 2m, port enabled, ports that you declare | The standard alert is the same for a computer and for the uplink | Server, storage or uplink cut off, dead module |
| XikeStor SKS8300: Interface {#IFNAME}({#IFALIAS}): Important port has been disabled | AVERAGE | disabled in the configuration, ports that you declare | Nothing told it, and a disabled port has no other alert | Mistake in the settings of the ports |
| XikeStor SKS8300: Interface {#IFNAME}({#IFALIAS}): Important port is unstable | AVERAGE | 6 changes of state in 24h, one of them within 6h, ports that you declare | Each cut closes on its own | Module or fiber about to fail |
| XikeStor SKS8300: Several ports lost their link at the same time | AVERAGE | 3 ports and half of the active ones, within 10m | One alert per port hides a shared cause | Power cut in one rack, dead group of ports |
| XikeStor SKS8300: Interface {#IFNAME}({#IFALIAS}): Link keeps going down and up | WARNING | 8 changes of state in 1h | Same as "unstable", for any port | Badly seated module |
| XikeStor SKS8300: Interface {#IFNAME}({#IFALIAS}): Link is slower than expected | WARNING | for 15m, below the best speed of 7 days (ports that you declare) or below a speed that you set | A slow link still looks up | 10 Gbit/s link that falls to 1 Gbit/s |
| XikeStor SKS8300: Interface {#IFNAME}({#IFALIAS}): Port has been disabled | INFO | enabled before, disabled now, closes within 1h | Explains a port that no longer works | Mistake in the settings of the ports |

## Changed behaviour

| Object | Change | Why |
|---|---|---|
| "Link down" | *Information* instead of *Average* | It opens for any port, so every computer that is switched off in the evening opened an *Average* alert. The ports that you declare have a *High* one instead |
| A value that is missing from an answer | Left out. In the standard version the item becomes unsupported | Zabbix does not evaluate an alert that reads an unsupported item |
| Memory utilization | Computed from the walk, no longer from the last two values | It was unsupported before the first values, and kept the old value when the walk stopped |
| "In half-duplex mode" | Needs 5 minutes of link and half duplex, instead of the last values | A port without link answers "half duplex". When the link came back, its state was stored just before its duplex, and the alert opened for a second at each return of a link |
| State, administrative state, speed and duplex of a port | Stored at each reading instead of every 6 hours | An alert can count several readings, and does not depend on which value comes first |
| "Device has been restarted", "No SNMP data collection", "High CPU utilization", "High memory utilization", "Link down" | Wait for the more precise alert | One cause raises one alert |

## With RMON by SNMP on the same switch

Link both: [`rmon`](../rmon/) reads the traffic and the frames, this template reads the switch. What to leave to whom:

| Subject | Leave it to | How to avoid two alerts for one cause |
|---|---|---|
| Traffic, saturated link, broadcast storm | `rmon` | nothing to do: this template has no such alert |
| Module or fiber that weakens | `rmon` first: damaged frames (CRC) come before the cuts. Then this template: unstable or slower link | nothing to do: two different steps of the same failure |
| Processor, memory, restart, configuration, speed | this template | nothing to do: `rmon` has no such alert |
| Port that must never go down | this template, with `{$SKS8300.IF.CRITICAL}` | do **not** declare the same port in `{$RMON.IF.CRITICAL}`, or a cut link opens two *High* alerts. Declare it there only if you also want to know that a link is up but carries nothing |
| SNMP no longer answers | this template | "No statistics data" of `rmon` (*Warning*) opens too. Notify on *Average* and above, or disable it on the host |

Zabbix has no dependency between the alerts of two templates that are not always linked together, so these double alerts cannot be hidden automatically.

## Not verified on a real switch

Every value that this version reads was seen on a real switch, but only while it worked well. Never seen: the flash listing without `startup.cfg` or without a
firmware image, a memory that fills up, and the state of a port whose module is removed (any state other than "up" counts as down).

## What this template cannot see

- **Temperature.** The firmware gives none by SNMP, and its command line answers "This model does not support temperature reading!". Watch the room with another sensor.
  The signs left are restarts and unstable links.
- **Optical modules.** No temperature, no optical power, no module type was found in SNMP. A signal that weakens shows in the damaged frames of `rmon`, then in
  "Important port is unstable".
- **Fans and power supply**: not given either.
- A cut shorter than one minute, most of the time: the state of the ports is read every minute.
- The uptime counter goes back to zero after 497 days: "Device has been restarted" then opens once.
