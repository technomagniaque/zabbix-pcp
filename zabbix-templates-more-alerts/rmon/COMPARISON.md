# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/rmon/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 21 | the same; 5 are corrected because they could not open, and 12 stay silent when a more precise alert applies |
| Added alerts | — | 16 |
| Added items | — | 4 for the whole device: its uptime (one small SNMP request per minute), and 3 values computed by the Zabbix server |
| To configure | nothing | tell which ports always carry traffic: see the [README](README.md#tell-it-which-ports-matter) |
| Suits | a switch watched among others, few alerts wanted | the switch that everything depends on |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

No threshold comes from a measurement on a real switch: they come from the standards, from the thresholds of the standard version and from usual values.
Adapt them with the macros after some normal days.

## The whole device

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| RMON: Broadcast storm on several ports | HIGH | 2 ports above 1000 pps for 90s | One alert per port does not say "loop", and below 5000 pps each is only a *Warning* | Two ports joined by a cable |
| RMON: Statistics have stopped although the device answers | AVERAGE | no walk for 10m, device uptime read during that time | The standard alert is a *Warning* that also covers a device switched off | Walk longer than the SNMP timeout, SNMP view changed |
| RMON: All etherStats entries have disappeared | AVERAGE | 0 entry for 10m, some within 24h | The standard alert is an *Information*, the same for a device that never had any | Restart without a saved RMON configuration |
| RMON: No packet is counted on any port | AVERAGE | 0 packet for 4m on all ports, some within 24h | Every other alert is blind and nothing tells it | Frozen counters, uplink lost |
| RMON: Frame errors on several ports | AVERAGE | 3 ports above 0.01/s for 10m | One alert per port hides a shared cause | Failing power supply or board, cables near a power line |
| RMON: Fewer etherStats entries than before | WARNING | fewer than within 24h, for 15m | The items of a lost port are just disabled, without a word | Member of a stack or line card lost |
| RMON: Statistics arrive with holes | WARNING | more than 40% of the minutes without data, in each third of the last hour | The standard alert needs 5 minutes without any data | Small switch asked too often |

## One port

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| RMON [{#IFNAME}]: Important port carries nothing | HIGH | 0 packet for 5m, ports that you declare | No standard alert reads a rate that is too low | Server, access point or uplink cut off |
| RMON [{#IFNAME}]: Duplex mismatch | AVERAGE | collisions above 0.1/s together with CRC errors or fragments above 0.01/s, for 5m | Two or three *Warnings* that you had to put together yourself | One side automatic, the other one forced |
| RMON [{#IFNAME}]: Many damaged frames | AVERAGE | 0.1% of the packets, and 0.1/s at least, for 15m | A number per second does not say how much is lost: one error per second is nothing on a busy link, and a lot on a quiet one | Damaged cable, dirty connector |
| RMON [{#IFNAME}]: Link is saturated | WARNING | 90% of the speed for 15m, preamble and gap included | The standard version only tells it when broadcasts fill the link | Backup or download that fills the link |
| RMON [{#IFNAME}]: Frame errors come back every hour | WARNING | 6 errors per hour, in each of the last 3 hours | The standard alert needs 3 errors within 5 minutes | Cable or module about to fail |
| RMON [{#IFNAME}]: Broadcast rate is higher than all the last 7 days | WARNING | 10m average above the highest reading of the week, and 100 pps | The standard thresholds start at 1000 pps, its comparison cannot open (see below) | Failing network card, start of a loop |
| RMON [{#IFNAME}]: Important port carries far less traffic than usual | WARNING | last hour and last 15m below 10% of the same hour of the last two weeks, ports that you declare | No standard alert reads a rate that is too low | Service or backup that no longer runs, traffic on another link |
| RMON [{#IFNAME}]: Flood of small frames | WARNING | 80% of 64 octet frames, and 100000 pps, for 5m | No standard alert reads the frame sizes | Attack, infected device |
| RMON [{#IFNAME}]: Counters wrap between two readings | INFO | 32-bit counters that go around in less than one interval at full speed | A busy link looks idle, and nothing tells it | 10 Gbit/s port of a device without 64-bit counters |

## Changed alerts

The five alerts "Abnormal traffic / packet rate / broadcast rate / multicast rate / frame error rate compared to previous weeks" **cannot open in the
standard version**. `baselinedev()` includes the abnormal hour in its own standard deviation, so its result never exceeds the square root of the number
of weeks: 2 with 4 weeks, and the threshold is 3. Measured on Zabbix 8.0, with a last hour 1000 times above the others:

| Previous weeks | 1 | 2 | 3 | 4 | 9 | 12 |
|---|---|---|---|---|---|---|
| Result of `baselinedev()` | 1.00 | 1.41 | 1.73 | 2.00 | 3.00 | 3.46 |

As long as the previous week is missing, they are also in the unknown state on a busy port. The corrected ones:

- compare the last full hour, and the last 15 minutes, with the **highest** of the same hours of the last 4 weeks, and open above 3 times that value
  (`{$RMON.ANOMALY.RATIO}`). A rise already seen once at that hour, such as a weekly backup, does not open them;
- stay closed as long as one of these 4 hours has no data: new port, new host, device stopped at that hour;
- close at 80% of the threshold, or by hand;
- keep their severity, *Information* or *Warning*, and their minimum rates (`{$RMON.ANOMALY.BITS.MIN}` and the others, with the port as context).

**What opens them without any failure**: a large download or copy, a first or monthly backup, a new device. They say "look what started", not "something is
broken". Set `{$RMON.ANOMALY.CONTROL}` to `0` for a port where this is common, or raise its minimum rate.

After a move from one version to the other, the five previous ones stay on the host in double: see step 5 of the [guide](../README.md#move-from-one-version-to-the-other).

| Alert | Other change | Why |
|---|---|---|
| Abnormal traffic, abnormal packet rate | Wait for "Link is saturated"; the packet rate also waits for "Flood of small frames" and for the traffic | One cause raises one alert |
| Abnormal broadcast rate | Waits for "Broadcast rate is higher than all the last 7 days" | Same |

## With another template on the same device

RMON counts the frames of a port, IF-MIB counts the traffic and knows the state of the link. A host often has both. What to leave to whom:

| Subject | Leave it to | How to avoid two alerts for one cause |
|---|---|---|
| Link down, unstable, slower than before; device unreachable or restarted; processor, temperature, power | the interface or vendor template, for example [`mikrotik-mib`](../mikrotik-mib/) | nothing to do: this template has no such alert |
| Important port that carries nothing | the interface template, if it has an alert about important ports | declare the port in **one** of them only: `{$RMON.IF.CRITICAL}` is off by default |
| Saturated link | either | with both, set `{$RMON.UTIL.WARN}` to `1000` |
| Damaged frames | this template, which tells the kind of error. The `ifInErrors` counter of IF-MIB also goes up | with `mikrotik-mib`, set `{$MIKROTIK.IF.ERRCONTROL}` to `0` |
| Broadcast storm | this template, which compares the ports | with `mikrotik-mib`, set `{$MIKROTIK.IF.BROADCAST.CRIT}` to `1000000000` |

Zabbix has no dependency between the alerts of two templates that are not always linked together, so these double alerts cannot be hidden automatically.

## Good to know

- A loop that also fills a link opens the *Disaster* alert of that port and the *High* alert of the device: the first one tells the damage, the second one the cause.
- An alert of a port that opened **before** the alert of the device stays open next to it: a dependency only holds back the alerts that come later.
- The number of ports in a storm uses the thresholds without context. A port where 1000 broadcasts per second are normal always counts for one: then raise `{$RMON.STORM.PORTS.MIN}`.

## Not covered

- An etherStats entry that becomes invalid leaves the discovery at the same moment: Zabbix then disables its items and its alert, in both versions.
  If the device removes the entry, "Fewer etherStats entries than before" tells it.
- Drops, storms of the other RMON groups, and what each station sends: these groups are rarely implemented and are not read.
