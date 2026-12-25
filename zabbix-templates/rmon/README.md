# RMON by SNMP — Zabbix template

Generic, vendor-independent Zabbix template for the RMON statistics group:
**RFC 2819 RMON-MIB `etherStatsTable`**, with **RFC 3273 HC-RMON-MIB 64-bit counters** when the
device implements them. It turns the per-port RMON counters of any switch, router or probe into
traffic, packet, broadcast/multicast, frame-error and frame-size rates, and alerts on frame errors,
**broadcast/multicast storms** and **anomalies compared to the previous weeks**.

- Author: technomagniaque — <https://github.com/technomagniaque/zabbix-template-rmon>
- License: MIT
- Template version: `7.0-4` (export format 7.0)
- Version française : [README.fr.md](https://github.com/technomagniaque/zabbix-template-rmon/blob/main/README.fr.md)

## Requirements

| | |
| --- | --- |
| Zabbix | **7.0 or newer** (tested by CI against the import pipeline of 7.0, 7.4 and 8.0). `walk[]` items and the *SNMP walk* preprocessing steps exist since 6.4; `trendavg` since 5.4. |
| Device | SNMP v1/v2c/v3 agent exposing `etherStatsTable` (`1.3.6.1.2.1.16.1.1`). `etherStatsHighCapacityTable` (`1.3.6.1.2.1.16.1.7`) and IF-MIB names (`ifName`, `ifDescr`, `ifAlias`, `ifHighSpeed`) are used when present. |
| Host | An **SNMP interface**. Community or SNMPv3 credentials are set on the interface (usually `{$SNMP_COMMUNITY}` at host or global level; the template does not define it, so no credential ships with it). Prefer SNMPv3 `authPriv`, never `public`. |

Check that the device answers before linking:

```bash
snmpwalk -v2c -c "$COMMUNITY" -On <device> 1.3.6.1.2.1.16.1.1.1.2   # etherStatsDataSource: one line per RMON entry
snmpwalk -v2c -c "$COMMUNITY" -On <device> 1.3.6.1.2.1.16.1.7.1.4   # HC octets: 64-bit counters available
```

Many switches only populate `etherStatsTable` for the ports where RMON statistics are enabled
(for example Cisco IOS: `interface Gi1/0/1` then `rmon collection stats 1 owner zabbix`). An empty
table raises the INFO trigger *etherStatsTable is empty*.

## Setup

1. *Data collection → Templates → Import*, choose `template_rmon_snmp.yaml`.
2. Link **RMON by SNMP** to a host that has an SNMP interface.
3. Adjust `{$RMON.INTERVAL.FAST}` to the size of the device (see *Load warning*), and the thresholds
   with context macros where needed (see *Tuning*).

## How it works

- **Two SNMP requests per device, whatever the number of ports.**
  `rmon.ether.stats.get` walks `etherStatsEntry` and `etherStatsHighCapacityEntry` every
  `{$RMON.INTERVAL.FAST}`; every rate is a dependent item of that walk (*SNMP walk value* +
  *Change per second*). `rmon.ether.control.get` walks the control columns and the IF-MIB names every
  `{$RMON.INTERVAL.SLOW}`.
- **Discovery** maps each `etherStatsIndex` to its interface: `etherStatsDataSource` is `ifIndex.N`
  (RFC 2819), so `{#IFINDEX}` = N and `{#IFNAME}` = `ifName.N` (falls back to `ifDescr.N`, then to
  `etherStats.<index>` when the data source is not an interface). The discovery data is processed
  only when it changes (at least every `{$RMON.LLD.HEARTBEAT}`).
- **64-bit when possible.** For each entry, the discovery script points octets, packets and the six
  frame-size buckets to `etherStatsHighCapacityTable` (Counter64) when the device has it, to the
  32-bit `etherStatsTable` columns otherwise (item *Counter width* tells which). Broadcast, multicast
  and error counters only exist as Counter32 (HC-RMON has no 64-bit version of them).
- **Counter wraps.** *Change per second* discards a sample whose counter went backwards, so a wrap or
  an agent restart costs one sample and never creates a spike. With 32-bit octet counters the polling
  interval must stay below the wrap time `2^32 × 8 / speed`: 34 s at 1 Gbit/s, 3.4 s at 10 Gbit/s.
  At 1 s, 32-bit counters are safe up to ~34 Gbit/s.
- RMON counts **all frames seen on the segment** of the data source. On a switch port most
  implementations count the received direction only, some count both directions: keep that in mind
  when reading traffic values and when tuning `{$RMON.STORM.UTIL.CRIT}`.

### Load warning (`{$RMON.INTERVAL.FAST}` = 5s by default)

The default is 5 s since version 7.0-2 (it was 1 s). Measured on a Cisco SG300-10P: one walk of
`etherStatsTable` (378 values) takes **2.35 s**, so a 1 s interval kept the management CPU at
95-99 % and the data could not be collected faster anyway. At 1 s the template makes **one SNMP
bulk walk of `etherStatsTable` per second**: about 21 varbinds × ports (×2 with HC-RMON) per second handled by
the device CPU, and about 20 values per port per second written to the Zabbix database (48 ports ≈
1 000 values/s). Small or old switches answer SNMP on a weak management CPU and may slow down or
drop requests. For large or weak devices use `10s` to `60s` (with 32-bit counters, stay under the
wrap time above). Set it per host: `{$RMON.INTERVAL.FAST}` = `10s`, or `1s` on a device that answers the walk well
under a second (time it with `snmpbulkwalk` first).

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$RMON.INTERVAL.FAST}` | `5s` | Polling interval of the etherStatsTable walk (all traffic, packet and error rates). 5s keeps short storms visible and 32-bit counter wraps harmless up to ~6.8 Gbit/s, while leaving the management CPU of small switches usable (a 10-port Cisco SG300 needs ~2.4 s per walk). Use 1s only on devices that answer the walk in well under a second, 10s-60s on large or weak devices (see README, 'Load warning'). |
| `{$RMON.INTERVAL.SLOW}` | `30s` | Polling interval of the discovery walk (etherStats control columns + IF-MIB names and speeds). |
| `{$RMON.LLD.HEARTBEAT}` | `1h` | The discovery data is processed only when it changes, or at least once per this period. |
| `{$RMON.HISTORY}` | `7d` | History storage period of the per-interface rate items. |
| `{$RMON.TRENDS}` | `365d` | Trend storage period of the per-interface rate items. Must cover at least 4 weeks for the anomaly triggers. |
| `{$RMON.NODATA.TIMEOUT}` | `5m` | Raise 'no RMON data' when nothing was received for this period. |
| `{$RMON.LLD.FILTER.IFNAME.MATCHES}` | `.*` | Discover only etherStats entries whose interface name matches. |
| `{$RMON.LLD.FILTER.IFNAME.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Ignore etherStats entries whose interface name matches. |
| `{$RMON.LLD.FILTER.STATUS.MATCHES}` | `^1$` | Discover only etherStats entries with this EntryStatus (1 = valid). |
| `{$RMON.ERRORS.WINDOW}` | `5m` | Averaging window of the error-rate triggers. |
| `{$RMON.CRC.WARN}` | `0.01` | CRC/alignment errors per second (window average) for a WARNING. |
| `{$RMON.CRC.HIGH}` | `1` | CRC/alignment errors per second (window average) for a HIGH. |
| `{$RMON.UNDERSIZE.WARN}` | `0.01` | Undersize (runt) frames per second for a WARNING. |
| `{$RMON.OVERSIZE.WARN}` | `1` | Oversize frames per second for an INFO. Jumbo frames and some VLAN/MPLS tags are counted as oversize: raise it with a context macro on such interfaces. |
| `{$RMON.FRAGMENTS.WARN}` | `0.01` | Fragments per second for a WARNING. |
| `{$RMON.JABBERS.WARN}` | `0.01` | Jabbers per second for a WARNING. |
| `{$RMON.COLLISIONS.WARN}` | `0.1` | Collisions per second for a WARNING (duplex mismatch on full duplex links). |
| `{$RMON.DROPS.WARN}` | `0.1` | Probe drop events per second (RMON agent out of resources) for a WARNING. |
| `{$RMON.STORM.WINDOW}` | `1m` | Averaging window of the storm triggers. |
| `{$RMON.STORM.RECOVERY.RATIO}` | `0.8` | Hysteresis: a storm recovers only once the rate falls below threshold x ratio for a whole window. |
| `{$RMON.STORM.PPS.MIN}` | `100` | Percentage-based storm triggers are ignored below this total packet rate (avoids alerts on idle links). |
| `{$RMON.BCAST.PPS.WARN}` | `1000` | Broadcast packets per second for a WARNING storm. |
| `{$RMON.BCAST.PPS.HIGH}` | `5000` | Broadcast packets per second for a HIGH storm. |
| `{$RMON.BCAST.PCT.WARN}` | `20` | Broadcast share of all packets (%) for a WARNING storm. |
| `{$RMON.BCAST.PCT.HIGH}` | `50` | Broadcast share of all packets (%) for a HIGH storm. |
| `{$RMON.MCAST.PPS.WARN}` | `5000` | Multicast packets per second for a WARNING storm. |
| `{$RMON.MCAST.PPS.HIGH}` | `20000` | Multicast packets per second for a HIGH storm. |
| `{$RMON.MCAST.PCT.WARN}` | `50` | Multicast share of all packets (%) for a WARNING storm. Raise it (context macro) on IPTV / audio-over-IP (AES67, Dante) / PTP segments where multicast is the normal traffic. |
| `{$RMON.MCAST.PCT.HIGH}` | `80` | Multicast share of all packets (%) for a HIGH storm. |
| `{$RMON.STORM.SHARE.CRIT}` | `50` | DISASTER storm: broadcast + multicast share of all packets (%) ... |
| `{$RMON.STORM.UTIL.CRIT}` | `90` | ... while the link carries at least this % of its speed (preamble and inter-frame gap included). If the device counts both directions in etherStats (common on full duplex switch ports), up to 200% is possible: adapt it. |
| `{$RMON.ANOMALY.CONTROL}` | `1` | Set to 0, with the interface name as context, to switch off the comparisons with the previous weeks for a port. |
| `{$RMON.ANOMALY.RATIO}` | `3` | A rate is abnormal when it is above this number of times the highest of the same hours of the last 4 weeks. |
| `{$RMON.ANOMALY.BITS.MIN}` | `10000000` | Traffic anomalies are ignored below this hourly average (bits per second). |
| `{$RMON.ANOMALY.PKTS.MIN}` | `1000` | Packet-rate anomalies are ignored below this hourly average (pps). |
| `{$RMON.ANOMALY.BCAST.MIN}` | `50` | Broadcast anomalies are ignored below this hourly average (pps). |
| `{$RMON.ANOMALY.MCAST.MIN}` | `100` | Multicast anomalies are ignored below this hourly average (pps). |
| `{$RMON.ANOMALY.ERRORS.MIN}` | `0.01` | Error anomalies are ignored below this hourly average (errors/s). |

Every threshold is read with the interface name as context, e.g. `{$RMON.MCAST.PCT.WARN:"Ethernet12"}`.

## Items

| Item | Key | Source |
| --- | --- | --- |
| RMON: Get etherStats data (master) | `rmon.ether.stats.get` | `walk[1.3.6.1.2.1.16.1.1.1,1.3.6.1.2.1.16.1.7.1]` every `{$RMON.INTERVAL.FAST}`, no history |
| RMON: Get etherStats control data (master) | `rmon.ether.control.get` | etherStats data source/owner/status, HC octets, ifName/ifDescr/ifAlias/ifHighSpeed/ifSpeed, every `{$RMON.INTERVAL.SLOW}` |
| RMON: etherStats entries | `rmon.ether.entries` | number of entries in the statistics walk (used by `nodata`) |
| RMON [*if*]: Traffic | `rmon.ether.bits.rate[etherStatsOctets.i]` | (HC)Octets × 8, bit/s |
| RMON [*if*]: Packets | `rmon.ether.pkts.rate[etherStatsPkts.i]` | (HC)Pkts, pps |
| RMON [*if*]: Broadcast / Multicast packets | `rmon.ether.bcast.rate[etherStatsBroadcastPkts.i]`, `rmon.ether.mcast.rate[etherStatsMulticastPkts.i]` | Counter32 |
| RMON [*if*]: CRC/alignment errors, Undersize, Oversize, Fragments, Jabbers, Collisions | `rmon.ether.crc.rate[etherStatsCRCAlignErrors.i]` … `rmon.ether.collisions.rate[etherStatsCollisions.i]` | columns 8–13 |
| RMON [*if*]: Probe drop events | `rmon.ether.drops.rate[etherStatsDropEvents.i]` | column 3 |
| RMON [*if*]: Frame errors (total) | `rmon.ether.errors.rate[i]` | CRC + undersize + fragments + jabbers |
| RMON [*if*]: Frames 64 … 1024-1518 octets | `rmon.ether.frames.rate[etherStatsPkts64Octets.i]` … `[etherStatsPkts1024to1518Octets.i]` | (HC) size buckets |
| RMON [*if*]: Entry status, Counter width | `rmon.ether.status[etherStatsStatus.i]`, `rmon.ether.counter.bits[i]` | value maps `RMON-MIB::EntryStatus`, `RMON counter width` |

## Triggers

Severities and dependencies are designed so that **one problem raises one alert**: the lower level
depends on the higher one, everything depends on *No statistics data*.

| Trigger | Severity | Condition (default) | Recovery (hysteresis) | Depends on |
| --- | --- | --- | --- | --- |
| No statistics data | Warning | no walk result for 5 min | data again | — |
| etherStatsTable is empty | Info | 0 entries | entries > 0 | No data |
| **Broadcast/multicast storm is saturating the link** | **Disaster** | (bcast+mcast) > 50 % of packets **and** wire load ≥ 90 % of `ifHighSpeed` (1 min avg) | share < 40 % or load < 72 % | No data |
| Broadcast storm | High | > 5000 pps or > 50 % of packets | below 80 % of both thresholds for 1 min | Disaster storm |
| High broadcast rate | Warning | > 1000 pps or > 20 % of packets | below 80 % of both | Broadcast storm |
| Multicast storm | High | > 20000 pps or > 80 % of packets | below 80 % of both | Disaster storm |
| High multicast rate | Warning | > 5000 pps or > 50 % of packets | below 80 % of both | Multicast storm |
| High CRC/alignment error rate | High | > 1 /s (5 min avg) | no second above for 5 min | No data |
| CRC/alignment errors | Warning | > 0.01 /s (≥ 3 errors in 5 min) | no error for 5 min | High CRC |
| Collisions | Warning | > 0.1 /s | none above for 5 min | No data |
| Fragments | Warning | > 0.01 /s | idem | Collisions |
| Undersize frames (runts) / Jabbers | Warning | > 0.01 /s | idem | No data |
| Oversize frames | Info | > 1 /s | idem | No data |
| RMON probe is dropping packets | Warning | > 0.1 /s | idem | No data |
| etherStats entry is not valid | Info | EntryStatus ≠ valid | valid | No data |
| Abnormal broadcast / multicast rate compared to previous weeks | Warning | see below | below 80 % of the threshold | High broadcast / High multicast rate |
| Abnormal frame error rate compared to previous weeks | Warning | see below | below 80 % of the threshold | CRC, fragments, runts, jabbers |
| Abnormal traffic / packet rate compared to previous weeks | Info | see below | below 80 % of the threshold | Disaster storm |

Percentage conditions are ignored below `{$RMON.STORM.PPS.MIN}` packets/s. The storm saturation
trigger never fires when the interface speed is unknown (no `ifHighSpeed`/`ifSpeed`).

### Anomaly detection (trends)

```
trendavg(item, 1h:now/h) > {$RMON.ANOMALY.RATIO} * max(trendavg of the same hour 1, 2, 3 and 4 weeks ago)
and avg(item, 15m)       > the same value
and both                 > {$RMON.ANOMALY.<X>.MIN}
```

The last full hour, and the last 15 minutes, are compared with **the same hour of the same weekday** of the previous 4 weeks: above 3 times
the highest of them, and above a floor that ignores near-idle links. A rise already seen once at that hour (weekly backup) does not open
them. They recover at 80 % of the threshold. They stay silent as long as one of these 4 hours has no data. Trend functions need
`{$RMON.TRENDS}` > 0 and are cached by the server (`TrendFunctionCacheSize`).

They tell what is unusual, not what is broken: a large copy or a new device opens them too. Set `{$RMON.ANOMALY.CONTROL:"<interface>"}` to
`0` for a port where this is common.

`baselinedev()` is not used: it counts the abnormal hour in its own standard deviation, so with 4 weeks its result never exceeds 2.

## Tuning

- Per interface, with **context macros** on the host: `{$RMON.MCAST.PCT.WARN:"Ethernet7"}` = `95`
  for an audio-over-IP or IPTV port, `{$RMON.OVERSIZE.WARN:"Ethernet1"}` = `100000` for a jumbo
  frame port, `{$RMON.STORM.UTIL.CRIT:"Ethernet1"}` = `180` when the device counts both directions.
- Find realistic values from *Latest data* graphs over a normal week: set the WARNING threshold
  around 3× the usual peak, the HIGH around 10×.
- Exclude ports with `{$RMON.LLD.FILTER.IFNAME.NOT_MATCHES}` (regular expression on `{#IFNAME}`).
- Shorter storm detection: `{$RMON.STORM.WINDOW}` = `30s`; less flapping: lower
  `{$RMON.STORM.RECOVERY.RATIO}` (e.g. `0.5`).

## Testing the alerts

Do this on a lab segment or a dedicated test port, never on a production network, and stop the
generator after a few minutes.

1. **Preprocessing**: in the frontend, open an item prototype → *Test* → *Get value and test* to
   see the raw walk and each preprocessing step.
2. **Thresholds without traffic**: set a context macro to a very low value on one port (for
   example `{$RMON.BCAST.PPS.WARN:"Ethernet5"}` = `0.1`), watch the problem appear, then remove the
   macro and watch the recovery after one window (hysteresis).
3. **Controlled broadcast / multicast** with `mausezahn` (package `netsniff-ng`) from a host plugged
   into the monitored port:

   ```bash
   # ~2000 broadcast frames/s for 2 minutes -> "High broadcast rate" (WARNING)
   sudo timeout 120 mausezahn eth0 -c 0 -d 500usec -a rand -b bcast -p 64
   # ~10000 broadcast frames/s -> "Broadcast storm" (HIGH), the WARNING is suppressed by dependency
   sudo timeout 120 mausezahn eth0 -c 0 -d 100usec -a rand -b bcast -p 64
   # multicast (01:00:5e:7f:00:01 = 239.0.0.1) -> multicast triggers
   sudo timeout 120 mausezahn eth0 -c 0 -d 100usec -a rand -b 01:00:5e:7f:00:01 -p 64
   ```

   The DISASTER trigger needs a near line-rate flood (e.g. a deliberate loop on an isolated test
   switch): do not test it on a shared network.
4. **Errors**: a damaged patch cord or a forced half/full duplex mismatch on a test port produces
   CRC errors, collisions and fragments.

## Compliance with the Zabbix template guidelines

Checked against <https://www.zabbix.com/documentation/guidelines/en/template_guidelines>,
<https://www.zabbix.com/documentation/guidelines/en/thosts/key_principles> and the
community-template requirements (<https://www.zabbix.com/documentation/guidelines/en/thosts/community_templates>).

| Guideline | Status |
| --- | --- |
| Template name "X by Y", group `Templates/Network devices`, one `class` tag (`network`) and a `target` tag (`rmon`) | OK |
| Description with usage, author, source URL, license, version; `vendor` name/version | OK |
| Macros uppercase with namespace (`{$RMON.…}`), threshold suffixes `.WARN/.HIGH/.CRIT/.MIN/.MAX`, a description on every macro, context macros for prototype thresholds | OK |
| No credential shipped; secrets as secret macros | OK — SNMP credentials stay on the host interface |
| Item names prefixed by the resource, discovered entity in square brackets, sentence case, master items "Get …" | OK |
| Keys lowercase `namespace.component.metric`, `.get` for masters, `.rate` for per-second values, MIB object name in the key parameter | OK |
| SNMP: numeric OIDs without leading dot, MIB object name in the description | OK |
| Base units (`bps`, `pps`, `bit`), value maps named `MIB::object` for SNMP values | OK (`RMON counter width` is not a MIB object, so it has a plain name) |
| A description on every item, trigger, discovery rule and macro | OK |
| `component` tag from the official list on every item (`raw` for masters, `network` otherwise) | OK; extra tags `interface` and `rmon` (metric family) |
| Master/dependent items to reduce load; *Discard unchanged with heartbeat* on rarely changing fields | OK (status, counter width, LLD) ; the entries item keeps a 1 min heartbeat so that `nodata()` works |
| History/trends: keep defaults | **Deviation**: `{$RMON.HISTORY}` = 7d instead of 31d, because the rate items store ~4 values/s per port at the default 5 s interval (~20 values/s at 1 s); trends keep 365d. Both are macros. Masters have history 0 |
| Update intervals with suffixes | OK; `{$RMON.INTERVAL.FAST}` = 5s (1s possible on fast devices), documented in *Load warning* |
| LLD: name ends with "discovery", key `.discovery`, filters with user macros, lifetime 7d, heartbeat 1h after JavaScript strips volatile fields | OK |
| LLD update interval 1h | **Deviation**: the rule is dependent; its master also feeds the entry-status items, so it runs every `{$RMON.INTERVAL.SLOW}` (30s); *Discard unchanged with heartbeat* `{$RMON.LLD.HEARTBEAT}` (1h) keeps LLD processing as rare as a 1h rule |
| Trigger names prefixed and short, details in event name, no `{ITEM.LASTVALUE}` in names, `opdata` with values | OK (`opdata` on every trigger except *No statistics data*, which has no value to show) |
| Thresholds in macros, functions that reduce noise, recovery expressions | OK (`avg` for the problem, `max` over the same window for the recovery) |
| Dependencies to avoid duplicate alerts | OK (see the trigger table) |
| `scope` tag on every trigger | OK |
| Problem mode single, OK event closes all problems | OK (defaults) |
| Manual close only for special cases | OK — only the anomaly triggers, which can be closed once explained |
| Severity Disaster avoided in default templates | **Deviation**: one Disaster trigger, the storm that saturates the link, an explicit requirement of this template (a switching loop takes the segment down). Change its severity on the host if your policy forbids Disaster in templates |
| Graph names prefixed | OK |
| Dashboard for Full HD with problems widget and severity palette | OK (honeycomb, problems, 4 graph prototypes) ; no gauge/pie chart: no meaningful single value for a multi-port device |
| Keep it simple, availability first, no project-specific metrics | OK — statistics group only; the rarely implemented RMON groups were removed |
| Community repository: one YAML per version folder, README, MIT license, imports on a fresh install | OK (`tools/build_community_layout.sh`, import pipeline checked for 7.0/7.4/8.0) |

## Validation (CI)

`tools/run_checks.sh` (run by GitHub Actions on every push) checks the YAML, the uniqueness and
format of every UUID, all internal references and macros, the OIDs against RMON-MIB, HC-RMON-MIB
and IF-MIB, runs the JavaScript steps in Duktape (the engine embedded in Zabbix), and sends the
template through the **actual import code of Zabbix 7.0, 7.4 and 8.0** (schema validator, version
converters, trigger expression parsers). The YAML is generated by `tools/generate_template.py`
(deterministic UUIDs): edit the generator, not the YAML.

## References

- RFC 2819 — Remote Network Monitoring Management Information Base (RMON-MIB)
- RFC 3273 — Remote Network Monitoring MIB for High Capacity Networks (HC-RMON-MIB)
- RFC 2863 — The Interfaces Group MIB (IF-MIB)
- Zabbix manual: SNMP agent `walk[]` items, *SNMP walk value* / *SNMP walk to JSON* preprocessing,
  trend functions.

## Changelog

See [CHANGELOG.md](https://github.com/technomagniaque/zabbix-template-rmon/blob/main/CHANGELOG.md).
