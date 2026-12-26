# XikeStor SKS8300 by SNMP — Zabbix template

Zabbix template for the **XikeStor SKS8300-8X** family of 8 × SFP+ 10G managed switches (and its
rebadged twins, see *Supported devices*). It monitors availability, system and chassis inventory,
**CPU, memory and flash usage** (private OIDs of the UNIPOE firmware, no public MIB exists) and the
**link state, admin state, speed and duplex** of every port.

It is a **complement of the "RMON by SNMP" template**, not a replacement: it collects **no traffic,
packet or error counter**. Link both templates to the switch.

- Author: technomagniaque
- License: MIT
- Template version: `7.0-2` (export format 7.0)
- Version française : [README.fr.md](README.fr.md)

## Use it together with "RMON by SNMP"

This firmware implements the RMON-MIB statistics group (`etherStatsTable`). The generic
**RMON by SNMP** template (version 7.0-2 or later) already turns it into per-port traffic, packet,
broadcast/multicast and frame-error rates, with storm and anomaly triggers. This template therefore
does not repeat any of that and only adds what RMON cannot see.

1. Import both `template_rmon_snmp.yaml` and `template_xikestor_sks8300_snmp.yaml`.
2. Link **both** templates to the switch host (one SNMP interface). This template does not link
   RMON by SNMP itself, so you can keep or update each one independently.
3. With both templates, the switch is polled by three SNMP walks per minute (interface states,
   UNIPOE scalars, and `etherStatsTable` at the RMON pace), see *SNMP load*.

| Data | RMON by SNMP | XikeStor SKS8300 by SNMP |
| --- | :---: | :---: |
| Traffic (bit/s), packets, broadcast, multicast per port | **yes** | no |
| CRC/alignment errors, undersize, oversize, fragments, jabbers, collisions, drop events | **yes** | no |
| Frame size distribution, storm and anomaly triggers | **yes** | no |
| ICMP availability, loss, latency; SNMP agent availability | no | **yes** |
| Uptime and restart detection, sysName / sysDescr / sysContact / sysLocation | no | **yes** |
| Chassis inventory (ENTITY-MIB: model, serial, boot ROM, software version, upgrade notice) | no | **yes** |
| CPU utilization (5 s, 30 s, 1 min, 5 min averages) | no | **yes** |
| Memory total / used / utilization | no | **yes** |
| Flash file system size / used / free / utilization | no | **yes** |
| Per-port operational and admin status, speed, duplex; *Link down* and *half-duplex* triggers | no | **yes** |
| Temperature, fans, power supply, PoE | no | no (not exposed by the firmware) |

## Supported devices

The same hardware and firmware are sold under several brands. All are rebadged from the Hicomdata
model and run the OEM firmware of **Guangdong UNIPOE IoT Technology Co., Ltd.**
(IANA private enterprise number **52208**):

| Brand | Model |
| --- | --- |
| XikeStor | **SKS8300-8X** |
| ONTi | ONT-S508CL-8S |
| JT-COM | JT-FG6700-8TFM |
| Hicomdata | HK-ES3058-8P-L |

Hardware (OpenWrt device page `xikestor/sks8300-8x`): Realtek **RTL9303** SoC (1 core, 800 MHz),
512 MB RAM, 32 MB flash, 8 × SFP+ 10G and a console port.

SNMP identity: `sysObjectID` = `1.3.6.1.4.1.52208.1.1.1.1024`, `sysDescr` and `sysName` = `Switch`
(until you change the host name). Built and checked against firmware `V300SP10250312`
(2025-03-12, boot ROM `V2.00`). Other firmware versions of the same family are expected to work;
please report the ones that do not, with an SNMP walk of `1.3.6.1.4.1.52208`.

## Requirements

| | |
| --- | --- |
| Zabbix | **7.0 or newer** (the export imports in 7.0, 7.4 and 8.0). `walk[]` items and the *SNMP walk* preprocessing steps exist since 6.4. |
| Device | SNMP v1/v2c/v3 enabled on the switch. |
| Host | An **SNMP interface**. Community or SNMPv3 credentials are set on the interface (usually `{$SNMP_COMMUNITY}` at host or global level; the template does not define it, so no credential ships with it). Prefer SNMPv3 `authPriv`, never `public`. ICMP items need `fping` on the Zabbix server or proxy. |

Check that the switch answers before linking:

```bash
snmpget  -v2c -c "$COMMUNITY" -On <switch> 1.3.6.1.2.1.1.2.0           # sysObjectID: .1.3.6.1.4.1.52208.1.1.1.1024
snmpwalk -v2c -c "$COMMUNITY" -On <switch> 1.3.6.1.4.1.52208.100.1.11  # UNIPOE scalars: CPU, memory, flash
```

## Setup

1. *Data collection → Templates → Import*, choose `template_xikestor_sks8300_snmp.yaml`
   (and `template_rmon_snmp.yaml` if it is not imported yet).
2. Link **XikeStor SKS8300 by SNMP** and **RMON by SNMP** to the switch host.
3. Optional: mute *Link down* on ports that are allowed to go down with
   `{$SKS8300.IFCONTROL:"Ethernet1/0/8"}` = `0`.

## How it works

- **One walk per data group.** `sks8300.if.walk` walks the IF-MIB names and states and
  EtherLike-MIB duplex every `{$SKS8300.INTERVAL.SLOW}` (1 min); `sks8300.unipoe.walk` walks the
  private UNIPOE subtree `1.3.6.1.4.1.52208.100.1.11` (about 17 scalars) every
  `{$SKS8300.INTERVAL.PERF}` (1 min); `sks8300.entity.walk` walks ENTITY-MIB every
  `{$SKS8300.INTERVAL.INVENTORY}` (1 h). Every metric is a dependent item of these walks.
- **Interfaces.** Discovery keeps `ifType` 6 (`Ethernet1/0/1` … `Ethernet1/0/8`); the `Vlan1`
  interface (type 136) is ignored. Speed comes from `ifHighSpeed` (10000 Mbit/s on a 10G link,
  0 when there is no link).
- **CPU.** The firmware computes busy percentages over 5 s, 30 s, 1 min and 5 min; the template
  stores them as is. The trigger uses the 1-minute value held for 5 minutes.
- **Memory.** Total and used memory are read in bytes; *Memory utilization* is computed from
  the same walk (`used × 100 / total`), has no value when the walk fails, and gives the same percentage as the CLI.
- **Flash.** The firmware exposes the output of its flash directory listing as one multi-line
  string, for example `Size:30.0M  Used:14.9M  Available:15.1M  Use:50%`. Regular-expression
  preprocessing extracts the percentage and the three sizes (printed in M with one decimal,
  converted to bytes, 1 M = 1 048 576 bytes).
- **Inventory.** System name, description, contact and location fill the host inventory. Chassis
  model, serial number, boot ROM (`entPhysicalFirmwareRev`), software version
  (`entPhysicalSoftwareRev`, the firmware build date, for example `250312`) are discovered from
  ENTITY-MIB; a change of software version raises an INFO event.

### SNMP load

The management CPU is a single 800 MHz core that already shows short peaks around 40 % busy. The
defaults are deliberately conservative: two small walks per minute (about 63 and 17 values), one
`get` of the uptime per minute, and the inventory once per hour. Do not set
`{$SKS8300.INTERVAL.PERF}` or `{$SKS8300.INTERVAL.SLOW}` below 30 s. The heaviest poller on this
switch is RMON by SNMP: keep its `{$RMON.INTERVAL.FAST}` at the default 5 s or above (one walk of
`etherStatsTable` for 8 ports); watch *CPU utilization* after linking it.

## How the private OIDs were identified

The vendor does not publish a MIB for enterprise 52208. The subtree
`1.3.6.1.4.1.52208.100.1.11` was walked three times, each time right after reading the matching
CLI output (CPU, memory, flash), and the values were paired:

| OID (`1.3.6.1.4.1.52208.100.1.11.`…) | Meaning | Used | Evidence |
| --- | --- | :---: | --- |
| `.1.0` | Chip string, reads `RTL8390` (the real SoC is an RTL9303) | yes (info) | constant string |
| `.2.0` … `.5.0` | CPU **idle** % over 5 s, 30 s, 5 min, since boot | no (redundant) | equal to the CLI idle figures |
| `.6.0` | Total memory, bytes (536870912) | yes | CLI "total 512 MB" |
| `.7.0` | Used memory, bytes | yes | equals total − CLI "free" bytes (usage 43.67 %) |
| `.8.0`, `.9.0` | Unknown (constant 30 and 0) | **no** | no CLI counterpart |
| `.10.0` (= `.13.0`) | CPU **busy** % over 5 s | yes | 100 − CLI 5 s idle, three captures |
| `.12.0` | Flash directory listing (multi-line text) | yes | same text as the CLI |
| `.14.0`, `.15.0`, `.16.0`, `.17.0` | CPU busy % over 30 s, 1 min, 5 min, since boot | yes (not `.17`) | 100 − CLI idle (30 s, 5 min, since boot) |

The busy and idle columns are consistent in all three captures (for example 59 + 41, 21 + 79,
17 + 83, 11 + 89), which confirms the mapping. The 1-minute value has no idle counterpart in the
CLI; it lies between the 30 s and 5 min values in every capture. `tests/test_preprocessing.py`
replays the template preprocessing on these captures.

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$SKS8300.CPU.UTIL.CRIT}` | `90` | CPU utilization threshold (%), 1-minute average, held for 5 minutes. |
| `{$SKS8300.FLASH.UTIL.WARN}` | `90` | Flash utilization threshold (%). A firmware upgrade needs free flash space. |
| `{$SKS8300.HISTORY}` | `7d` | History storage period of the items. |
| `{$SKS8300.ICMP.LOSS.WARN}` | `20` | Warning threshold of the ICMP loss, in %. |
| `{$SKS8300.ICMP.RESPONSE.TIME.WARN}` | `0.15` | Warning threshold of the ICMP response time, in seconds. |
| `{$SKS8300.IF.NAME.MATCHES}` | `^.*$` | Interface names to discover. |
| `{$SKS8300.IF.NAME.NOT_MATCHES}` | `^$` | Interface names to ignore. |
| `{$SKS8300.IF.TYPE.MATCHES}` | `^6$` | ifType values to discover (6 = ethernetCsmacd). |
| `{$SKS8300.IFCONTROL}` | `1` | Link down trigger switch: 1 = enabled, 0 = disabled. Use it with the interface context. |
| `{$SKS8300.INTERVAL.INVENTORY}` | `1h` | Polling interval of inventory data (system strings, ENTITY-MIB). |
| `{$SKS8300.INTERVAL.PERF}` | `1m` | Polling interval of the private UNIPOE walk (CPU, memory, flash). The management CPU is a single 800 MHz core: avoid going below 30s. |
| `{$SKS8300.INTERVAL.SLOW}` | `1m` | Polling interval of state data (interface states, uptime, availability). |
| `{$SKS8300.LLD.HEARTBEAT}` | `1h` | Discovery data is processed only when it changes, or at least once per this period. |
| `{$SKS8300.MEMORY.UTIL.MAX}` | `90` | Memory utilization threshold (%), held for 5 minutes. |
| `{$SKS8300.SNMP.TIMEOUT}` | `5m` | Window of the 'No SNMP data collection' trigger. |
| `{$SKS8300.TRENDS}` | `365d` | Trend storage period of the numeric items. |

(Generated by `python3 tools/generate_template.py --macros-md`.)

## Items

| Name | Key | Interval / source |
| --- | --- | --- |
| ICMP ping, ICMP loss, ICMP response time | `icmpping`, `icmppingloss`, `icmppingsec` | `{$SKS8300.INTERVAL.SLOW}` |
| SNMP agent availability | `zabbix[host,snmp,available]` | `{$SKS8300.INTERVAL.SLOW}` |
| System uptime | `sks8300.system.uptime` | `{$SKS8300.INTERVAL.SLOW}` |
| System name, description, object ID, contact, location | `sks8300.system.*` | `{$SKS8300.INTERVAL.INVENTORY}` |
| Get UNIPOE system data (master) | `sks8300.unipoe.walk` | `{$SKS8300.INTERVAL.PERF}` |
| CPU utilization (5 s, 30 s, 1 min, 5 min average) | `sks8300.cpu.util[5s\|30s\|1m\|5m]` | UNIPOE walk |
| Total memory, Used memory | `sks8300.memory.total`, `sks8300.memory.used` | UNIPOE walk |
| Memory utilization (used × 100 / total) | `sks8300.memory.util` | UNIPOE walk |
| Flash total size, used space, free space, utilization | `sks8300.flash.total\|used\|free\|util` | UNIPOE walk |
| Switch chip (reported by the firmware) | `sks8300.chip.name` | UNIPOE walk |
| Get ENTITY-MIB data (master) | `sks8300.entity.walk` | `{$SKS8300.INTERVAL.INVENTORY}` |
| Get interface state data (master) | `sks8300.if.walk` | `{$SKS8300.INTERVAL.SLOW}` |

## Discovery rules

| Name | Key | Item prototypes |
| --- | --- | --- |
| Chassis discovery (ENTITY-MIB), class chassis(3) | `sks8300.chassis.discovery` | Model, Serial number, Hardware revision, Boot / firmware revision, Software version |
| Network interfaces discovery, `ifType` 6 | `sks8300.if.discovery` | Operational status, Admin status, Speed, Duplex status |

## Triggers

| Name | Severity | Expression (summary) |
| --- | --- | --- |
| Unavailable by ICMP ping | High | 3 failed pings in a row |
| High ICMP ping loss | Warning | loss > `{$SKS8300.ICMP.LOSS.WARN}` % for 5 min (depends on the previous one) |
| High ICMP ping response time | Warning | average > `{$SKS8300.ICMP.RESPONSE.TIME.WARN}` s for 5 min |
| No SNMP data collection | Warning | SNMP agent unavailable for `{$SKS8300.SNMP.TIMEOUT}` (depends on ICMP) |
| Device has been restarted | Info | uptime < 10 min |
| High CPU utilization | Warning | 1-min CPU > `{$SKS8300.CPU.UTIL.CRIT}` % for 5 min |
| High memory utilization | Average | memory > `{$SKS8300.MEMORY.UTIL.MAX}` % for 5 min |
| High flash utilization | Warning | flash > `{$SKS8300.FLASH.UTIL.WARN}` % |
| Chassis {#ENT.NAME}: Software version has changed | Info | new firmware build (manual close) |
| Interface {#IFNAME}: Link down | Average | the port went down (fires on the change, so unused ports stay quiet); muted with `{$SKS8300.IFCONTROL:"<port>"}` = 0 |
| Interface {#IFNAME}: In half-duplex mode | Warning | half duplex for 5 min while the link is up all that time. Needs `{$SKS8300.INTERVAL.SLOW}` at 90 s or less. Closed by hand, it opens again at the next reading: disable it on the host if half duplex is normal there |

Every trigger name starts with `XikeStor SKS8300: `. The availability triggers keep the usual Zabbix
wording (*Unavailable by ICMP ping*, *No SNMP data collection*) so that maps and actions written for
the official templates match them.

## Graphs

*CPU utilization* (4 averages), *Memory usage* (total, used), *Flash usage* (total, used).

## Known limitations

- **No environment data.** The firmware has no HOST-RESOURCES-MIB, ENTITY-SENSOR-MIB, UCD-SNMP-MIB
  or POWER-ETHERNET-MIB, the CLI states "This model does not support temperature reading!", and
  nothing about fans or power supplies appears in SNMP. Temperature, fans, power and PoE are
  therefore not monitored.
- **Duplex of ports without link.** `dot3StatsDuplexStatus` reads `halfDuplex` on ports without
  link (and `unknown` on `Vlan1`). The *Duplex status* item shows it as is; the half-duplex trigger
  only fires after 5 minutes with a link.
- **Half duplex on SFP+ ports.** Fiber, DAC and 10G links are always full duplex: only a copper module at 10 or 100 Mbit/s could
  negotiate half duplex. The alert stays for that case; it was never seen for real on this switch.
- **What is not covered by an alert**: a link that is slower than before (10 Gbit/s down to 1 Gbit/s), and one SNMP walk that stops
  while the switch still answers. The [extended alerts version](https://github.com/technomagniaque/zabbix-pcp/tree/feat/more-alerts/zabbix-templates-more-alerts/xikestor-sks8300)
  has alerts for both. Nothing about the optical modules (type, temperature, optical power) was found in SNMP.
- **Flash sizes** are parsed from text with a 0.1 M resolution. If a firmware prints another unit
  (K or G), the size items become *not supported* (the utilization item still works).
- The chip string `RTL8390` is what the firmware reports; the hardware is an RTL9303.
- ENTITY-MIB fields are generic on this firmware (model name `Switch`, hardware revision `N/A`).

## Validation

```bash
bash tools/run_checks.sh --static-only          # generator up to date, static checks, unit tests
bash tools/run_checks.sh --versions "7.0 7.4 8.0"  # + real Zabbix import pipeline (needs php-cli)
```

`tools/validate_template.py` also enforces the complement rule: the template must not poll any
IF-MIB traffic counter, RMON-MIB or HC-RMON-MIB object, nor the two unknown private scalars.
The YAML file is generated: edit `tools/generate_template.py` (device part) or
`tools/switch_common.py` (part shared with other switch templates), then run the generator.

## License

MIT — see [`LICENSE`](LICENSE).

## Changelog

See [`CHANGELOG.md`](CHANGELOG.md).
