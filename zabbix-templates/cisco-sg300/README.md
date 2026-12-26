# Cisco SG300 by SNMP — Zabbix template

Zabbix template for **Cisco Small Business SG300 / Sx300 switches** (CISCOSB MIBs): availability,
system and inventory, CPU, fans, power supplies, PoE (budget and per port), link state, speed and
duplex — **everything except traffic and errors**, which come from the companion template
**RMON by SNMP**.

- Author: technomagniaque — <https://github.com/technomagniaque/zabbix-template-cisco-sg300>
- License: MIT
- Template version: `7.0-2` (export format 7.0)
- Version française : [README.fr.md](https://github.com/technomagniaque/zabbix-template-cisco-sg300/blob/main/README.fr.md)

## A complement of "RMON by SNMP" — link both templates

This template is designed to be used **together with
[RMON by SNMP](https://github.com/technomagniaque/zabbix-template-rmon)** on the same host:

> **Link both templates to the switch: RMON by SNMP for traffic and errors, Cisco SG300 by SNMP for
> the rest.**

- It does **not** link RMON by SNMP (no linked template) and does **not** include any of its data:
  no traffic, packet, broadcast/multicast, error, drop, collision or frame-size counter. The static
  checks reject any such OID (IF-MIB octet/packet/error counters, RMON-MIB, EtherLike error counters).
- It does not replace RMON by SNMP either: without RMON you get no traffic graphs and no error or
  storm alerts.
- It **replaces "Cisco IOS by SNMP"**, the official template usually picked for Cisco devices, which
  does not fit these switches: SG300 / Sx300 run the Cisco Small Business firmware (CISCOSB-MIB,
  inherited from Radlan), not Cisco IOS. On an SG300-10P, "Cisco IOS by SNMP" leaves 32 items and 5
  discovery rules in "No Such Object" (CISCO-PROCESS-MIB, CISCO-MEMORY-POOL-MIB,
  CISCO-ENVMON-MIB… are not implemented). Unlink it before linking this template.

### Who covers what

| Data | RMON by SNMP | Cisco SG300 by SNMP |
| --- | :---: | :---: |
| Traffic (bit/s), packets, broadcast / multicast per port | **yes** | — |
| Frame errors (CRC, runts, fragments, jabbers, oversize), collisions, drops, frame sizes | **yes** | — |
| Broadcast / multicast storms, anomalies compared to previous weeks | **yes** | — |
| ICMP / SNMP availability, latency, loss | — | **yes** |
| System name, description, contact, location, uptime, restart | — | **yes** |
| Inventory: model, serial number, hardware, boot and software versions (ENTITY-MIB) | — | **yes** |
| CPU utilization (1 s, 1 min, 5 min) | — | **yes** |
| Fan and power supply states | — | **yes** |
| PoE: budget, consumption, PSE status; per port status, class, power, voltage, current | — | **yes** |
| Link state, admin state, speed, duplex per port, link down / half duplex alerts | — | **yes** |

The two templates use different key namespaces (`rmon.*`, `sg300.*`) and macro namespaces
(`{$RMON.*}`, `{$SG300.*}`), so they never collide.

## Requirements

| | |
| --- | --- |
| Zabbix | **7.0 or newer** (the import is checked against the import code of 7.0, 7.4 and 8.0). `walk[]` items and the *SNMP walk* preprocessing steps exist since 6.4. |
| Device | Cisco Small Business **SG300 / SF300 / SG300X** (Sx300 family, firmware 1.x, `sysObjectID` under `1.3.6.1.4.1.9.6.1.83`). Developed and measured on an **SG300-10P, firmware 1.4.11.5**. Other CISCOSB switches of the same generation (SG200 with SNMP, SG500, SF302) implement the same MIBs and should work, but are not tested. |
| Host | An **SNMP interface**. Credentials are set on the interface (usually `{$SNMP_COMMUNITY}` at host or global level; the template defines none). Prefer SNMPv3 `authPriv`, never `public`. The switch must accept SNMP from the Zabbix server or proxy (*Security → Mgmt Access* and *SNMP → Communities / Users* in the web interface). |

Check that the switch answers before linking:

```bash
snmpget  -v2c -c "$COMMUNITY" -On <switch> 1.3.6.1.4.1.9.6.1.101.1.9.0   # rlCpuUtilDuringLast5Minutes
snmpwalk -v2c -c "$COMMUNITY" -On <switch> 1.3.6.1.2.1.105.1.3.1.1      # pethMainPseTable (PoE models)
```

## Setup

1. *Data collection → Templates → Import*, choose `template_cisco_sg300_snmp.yaml`.
2. On the switch host: unlink **Cisco IOS by SNMP** if it is linked, then link **Cisco SG300 by SNMP**
   **and** **RMON by SNMP**.
3. On models without PoE, the PoE discovery rules find nothing. You can disable the items *Get PoE data* and
   *Get PoE port measurements* to save two requests per minute (the second one may show as "not supported").
4. Adjust macros if needed (see *Macros*), for example `{$SG300.IF.TYPE.MATCHES}` to include LAGs.

## How it works

- **One SNMP request per group of data.** Each group is a `walk[]` master item (no history); every
  value is a dependent item (*SNMP walk value*):

  | Master item | Key | OIDs walked | Interval |
  | --- | --- | --- | --- |
  | Get CPU data | `sg300.cpu.get` | `rlCpuUtilEnable`, `rlCpuUtilDuringLastSecond/LastMinute/Last5Minutes` | 1m |
  | Get environment data | `sg300.env.get` | `rlEnvPhysicalDescription` (fan and power supply tables in one subtree) | 1m |
  | Get PoE data | `sg300.poe.get` | `pethPsePortTable` (admin, detection, class), `pethMainPseTable`, `ifName` | 1m |
  | Get PoE port measurements | `sg300.poe.port.get` | `rlPethPsePortOutputVoltage/Current/Power` | 1m |
  | Get interface state data | `sg300.if.walk` | `ifName`, `ifAlias`, `ifType`, `ifAdminStatus`, `ifOperStatus`, `ifHighSpeed`, `dot3StatsDuplexStatus` | 1m |
  | Get ENTITY-MIB data (inventory) | `sg300.entity.walk` | `entPhysicalTable` descriptive columns | 1h |

  The system strings use `get[]` every hour, the uptime every minute. The SG300 answers in about
  6 ms per OID: the whole template costs a handful of small requests per minute. There is no 1 s
  polling: the management CPU of these switches is weak (see *CPU utilization*).
- **Rarely changing values** (states, classes, inventory) use *Discard unchanged with heartbeat*, and
  discovery data is processed only when it changes (at least every `{$SG300.LLD.HEARTBEAT}`). The duplex is
  stored at each reading: the half duplex alert counts several of them.
- **CPU utilization**: the MIB returns the dummy value 101 when the measurement is disabled; an *In
  range 0–100* step discards it, and the item *CPU utilization measurement* raises an INFO problem
  (enable it with the CLI command `service cpu-utilization`).
- **Fans and power supplies** come from one walk of `rlEnvPhysicalDescription`. Slots reported as
  notPresent(5) are skipped by the discovery filters: a fanless model (SG300-10P) discovers no fan,
  and a model without the power supply table (SG300-10P again) discovers no power supply, without
  any unsupported item.
- **PoE ports are named after the interface.** On these switches the index of `pethPsePortTable` is
  `group.port` where *port* is the `ifIndex`; a JavaScript step of the discovery joins it with
  `ifName` (`1.49` → `gi1`). A port without match is named `PoE <group>/<port>`.
- **PoE budget usage** = `pethMainPseConsumptionPower / pethMainPsePower × 100`, computed by a
  JavaScript step (0 when the nominal power is 0).
- **Interfaces**: Ethernet ports only by default (`ifType` 6). LAGs (`Po1`–`Po8`, `ifType` 161) are
  left out because unused LAGs are always down; set `{$SG300.IF.TYPE.MATCHES}` = `^(6|161)$` to
  include them. The *Link down* trigger fires on the **change** to down, so unused ports never alarm.

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$SG300.CPU.UTIL.CRIT}` | `90` | CPU utilization threshold, in %, of the 5-minute average (rlCpuUtilDuringLast5Minutes). SG300 switches commonly idle at 70-85 %: keep it high. |
| `{$SG300.CPU.UTIL.WINDOW}` | `15m` | The 5-minute CPU average must stay above the threshold for this whole period to raise a problem, and below it for the same period to recover. |
| `{$SG300.FAN.STATE.NOT_MATCHES}` | `^5$` | Fan states (RlEnvMonState) left out of the discovery. 5 = notPresent: fanless models report every fan slot as notPresent. |
| `{$SG300.HISTORY}` | `7d` | History storage period of the items. |
| `{$SG300.ICMP.LOSS.WARN}` | `20` | Warning threshold of the ICMP loss, in %. |
| `{$SG300.ICMP.RESPONSE.TIME.WARN}` | `0.15` | Warning threshold of the ICMP response time, in seconds. |
| `{$SG300.IF.NAME.MATCHES}` | `^.*$` | Interface names to discover. |
| `{$SG300.IF.NAME.NOT_MATCHES}` | `^$` | Interface names to ignore. |
| `{$SG300.IF.TYPE.MATCHES}` | `^6$` | ifType values to discover (6 = ethernetCsmacd). |
| `{$SG300.IFCONTROL}` | `1` | Link down trigger switch: 1 = enabled, 0 = disabled. Use it with the interface context. |
| `{$SG300.INTERVAL.INVENTORY}` | `1h` | Polling interval of inventory data (system strings, ENTITY-MIB). |
| `{$SG300.INTERVAL.SLOW}` | `1m` | Polling interval of state data (interfaces, environment, PoE, availability). |
| `{$SG300.LLD.HEARTBEAT}` | `1h` | Discovery data is processed only when it changes, or at least once per this period. |
| `{$SG300.POE.CONTROL}` | `1` | 'Stopped delivering power' trigger switch: 1 = enabled, 0 = disabled. Use it with the interface name as context to mute a port. |
| `{$SG300.POE.IFNAME.MATCHES}` | `^.*$` | PoE ports to discover (regular expression on the interface name). |
| `{$SG300.POE.IFNAME.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | PoE ports to ignore (regular expression on the interface name). |
| `{$SG300.POE.UTIL.WARN}` | `90` | PoE budget usage threshold, in % of the PSE nominal power (pethMainPsePower). |
| `{$SG300.PSU.STATE.NOT_MATCHES}` | `^5$` | Power supply states (RlEnvMonState) left out of the discovery. 5 = notPresent (empty redundant slot). Set CHANGE_IF_NEEDED to monitor empty slots too. |
| `{$SG300.SNMP.TIMEOUT}` | `5m` | Window of the 'No SNMP data collection' trigger. |
| `{$SG300.TRENDS}` | `365d` | Trend storage period of the numeric items. |

Context macros: `{$SG300.IFCONTROL:"gi5"}` = `0` mutes the link down trigger of `gi5`,
`{$SG300.POE.CONTROL:"gi3"}` = `0` mutes the PoE trigger of `gi3`.

## Items

| Item | Key | Source |
| --- | --- | --- |
| ICMP ping, ICMP loss, ICMP response time | `icmpping`, `icmppingloss`, `icmppingsec` | simple checks |
| SNMP agent availability | `zabbix[host,snmp,available]` | internal |
| System name / description / contact / location / object ID | `sg300.system.name` … `sg300.system.objectid` | SNMPv2-MIB, hourly, host inventory fields |
| System uptime | `sg300.system.uptime` | SNMPv2-MIB `sysUpTime` |
| CPU utilization (1 second / 1 minute / 5 minutes average) | `sg300.cpu.util[rlCpuUtilDuringLastSecond]` … `[rlCpuUtilDuringLast5Minutes]` | CISCOSB-rndMng, % |
| CPU utilization measurement | `sg300.cpu.measurement[rlCpuUtilEnable]` | CISCOSB-rndMng, true/false |
| Master items | `sg300.cpu.get`, `sg300.env.get`, `sg300.poe.get`, `sg300.poe.port.get`, `sg300.if.walk`, `sg300.entity.walk` | see *How it works* |

### Discovery rules

| Discovery | Prototypes (key) | Source |
| --- | --- | --- |
| ENTITY-MIB chassis discovery (`entPhysicalClass` = chassis) | Model, Serial number, Hardware revision, Boot / firmware revision, Software version (`sg300.chassis.*[{#SNMPINDEX}]`) | ENTITY-MIB |
| Network interfaces discovery | Operational status, Admin status, Speed (bit/s), Duplex status (`sg300.if.status/admin/speed/duplex[{#IFNAME}]`) | IF-MIB, EtherLike-MIB |
| Fan discovery | State (`sg300.fan.status[{#SNMPINDEX}]`) | CISCOSB-HWENVIROMENT `rlEnvMonFanState` |
| Power supply discovery | State, Source (`sg300.psu.status/source[{#SNMPINDEX}]`) | CISCOSB-HWENVIROMENT `rlEnvMonSupplyState/Source` |
| PoE PSE discovery | Nominal power (W), Consumed power (W), Usage threshold (%), Operational status, Power budget usage (%) (`sg300.poe.pse.*[{#SNMPINDEX}]`) | POWER-ETHERNET-MIB `pethMainPseTable` |
| PoE port discovery | PoE enabled, PoE detection status, PoE power class, PoE output power (W), voltage (V), current (A) (`sg300.poe.port.*[{#IFNAME}]`) | POWER-ETHERNET-MIB `pethPsePortTable`, CISCOSB-POE-MIB `rlPethPsePortTable` |

Graphs: *CPU utilization* (three averages) and, per PSE, *PoE PSE N: Power* (consumed vs nominal).

## Triggers

All names start with `Cisco SG300:`. The availability trigger names keep the usual Zabbix wording
(*Unavailable by ICMP ping*, *No SNMP data collection*) so that maps and actions written for the
official templates find them.

| Trigger | Severity | Condition (default) | Depends on |
| --- | --- | --- | --- |
| Unavailable by ICMP ping | High | 3 consecutive pings lost | — |
| High ICMP ping loss | Warning | loss > 20 % for 5 min | Unavailable by ICMP ping |
| High ICMP ping response time | Warning | average > 0.15 s for 5 min | High ICMP ping loss |
| No SNMP data collection | Warning | SNMP agent unavailable for 5 min | Unavailable by ICMP ping |
| Device has been restarted | Info | uptime < 10 min (manual close) | — |
| High CPU utilization | Warning | 5-min average > 90 % during 15 min; recovers after 15 min ≤ 90 % | — |
| CPU utilization measurement is disabled | Info | `rlCpuUtilEnable` = false | — |
| Chassis *N*: Software version has changed | Info | new software version (manual close) | — |
| Interface *X*: Link down | Average | link went down (change), `{$SG300.IFCONTROL}` = 1 | — |
| Interface *X*: In half-duplex mode | Warning | half duplex for 5 min while the link is up all that time. Closed by hand, it opens again at the next reading: disable it on the host for an old half-duplex device | — |
| Fan / Power supply *X*: State is critical | Average | state critical(3) or shutdown(4) | — |
| Fan / Power supply *X*: State is warning | Warning | state warning(2) or notFunctioning(6) | — |
| PoE PSE *N*: PSE is faulty | Average | `pethMainPseOperStatus` = faulty(3) | — |
| PoE PSE *N*: PSE is off | Warning | `pethMainPseOperStatus` = off(2) | — |
| PoE PSE *N*: High power budget usage | Warning | usage > 90 % for 5 min; recovers after 5 min ≤ 90 % | — |
| Interface *X*: PoE fault | Warning | detection status fault(4) | — |
| Interface *X*: PoE stopped delivering power | Warning | the port left deliveringPower(3) for another state than disabled(1) (manual close) | PoE fault |

### CPU utilization: SG300 switches run high

The management CPU of the SG300 is weak and busy: on the SG300-10P used to build this template the
5-minute average stays around **80 %** with no monitoring at all, and between 80 and 99 % while it
is polled. A threshold below the idle level would keep a problem open forever, so the default is
90 % sustained for 15 minutes, with the same 15 minutes below the threshold to recover. Before
blaming the switch, check the polling intervals of every template linked to it: one walk of
`etherStatsTable` takes ~2.4 s on this model, which is why RMON by SNMP 7.0-2 polls every 5 s and
not every second. Raise `{$SG300.CPU.UTIL.CRIT}` (for example 95) if your switch idles higher.

## What is not covered, and why

| Not covered | Why |
| --- | --- |
| Traffic, packets, errors, discards, storms | Collected by **RMON by SNMP** (see above). |
| Temperature | The SG300-10P exposes no reliable sensor. `rlPhdUnitEnvParamTable` (CISCOSB-Physicaldescription-MIB) does not match the published MIB on firmware 1.4.11.5 (column 11 returns a TimeTicks value where the MIB places the uptime in column 14, other columns return 0 or 2), so it is not used. |
| Memory utilization | No memory object of the CISCOSB MIBs could be checked against a real device; nothing is collected rather than a guess. |
| Fans / power supplies on the SG300-10P | The model is fanless (all fan slots notPresent) and has no power supply table: both discoveries are empty by design. |
| Fan or power supply that is removed | Zabbix disables its items at once, and its alerts with them. The [extended alerts version](https://github.com/technomagniaque/zabbix-pcp/tree/feat/more-alerts/zabbix-templates-more-alerts/cisco-sg300) has an alert for it. |
| Stacking (SG500) | Supported in principle (one chassis, PSE and fan row per unit), not tested. |
| `pethPsePortDetectionStatus` = otherFault(6) | SG300 firmwares report otherFault for most ports without a powered device: alarming it would raise a problem on almost every port. Only fault(4) and the loss of deliveringPower are alarmed. |
| `sysUpTime` beyond 497 days | `sysUpTime` is a 32-bit TimeTicks counter: it wraps after 497 days and *Device has been restarted* then fires once (close it manually). |

## Compliance with the Zabbix template guidelines

Checked against <https://www.zabbix.com/documentation/guidelines/en/template_guidelines> and the
community-template requirements.

| Guideline | Status |
| --- | --- |
| Name "X by Y", group `Templates/Network devices`, tags `class: network`, `target: cisco`, `target: sg300` | OK |
| Description with usage, author, source URL, license, version; `vendor` name/version | OK |
| Macros uppercase with namespace (`{$SG300.…}`), description on every macro, context macros on prototype triggers | OK |
| No credential shipped | OK — SNMP credentials stay on the host interface |
| Master items "Get …" without history, dependent items, numeric OIDs, MIB object in every description | OK |
| Base units (`%`, `W`, `V`, `A`, `bps`, `s`, `uptime`), value maps named `MIB::object` | OK |
| `component` tag on every item, `scope` tag on every trigger | OK |
| *Discard unchanged with heartbeat* on rarely changing values and on discovery data | OK |
| LLD names end with "discovery", keys with `.discovery`, filters with user macros, lifetime 7d | OK |
| Trigger names prefixed and short, `opdata` on every trigger, thresholds in macros, hysteresis, dependencies | OK |
| Manual close only for special cases | OK — restart, software change, PoE stopped delivering power (one-shot events) |
| History/trends: keep defaults | **Deviation**: `{$SG300.HISTORY}` = 7d (states change rarely, one dependent item per value); trends 365d. Both are macros |
| LLD update interval 1h | **Deviation**: the rules are dependent on 1-minute masters that also feed the state items; *Discard unchanged with heartbeat* `{$SG300.LLD.HEARTBEAT}` (1h) keeps LLD processing as rare as a 1h rule |
| Master keys `.get` | **Deviation** for `sg300.if.walk` and `sg300.entity.walk`, which come from a module shared with another template of the same author |

## Validation

`tools/run_checks.sh` checks that the YAML is exactly what `tools/generate_template.py` produces
(deterministic UUIDs: edit the generator, never the YAML), runs `tools/validate_template.py`
(UUIDs, references, dependencies, user and LLD macros, OIDs — CISCOSB OIDs resolved against the MIB
files in `mibs-sources/` — and a ban on traffic/error counters), runs `tools/test_preprocessing.py`
(the JavaScript steps in Node.js or Duktape, and every discovery and *SNMP walk value* step simulated
on sample walks of an SG300-10P), searches the published files for private addresses and MAC
addresses (plus your own deny list with `--deny-file`), then sends the template through the
**actual import code of Zabbix 7.0, 7.4 and 8.0** (`tools/zabbix_import_check.php`, with php-cli or
the `php:8.3-cli` container: `--php-docker`). `--static-only` skips the import step.

## References

- CISCOSB-rndMng, CISCOSB-HWENVIROMENT, CISCOSB-POE-MIB (copies in `mibs-sources/`, from LibreNMS)
- RFC 3621 — Power Ethernet MIB (POWER-ETHERNET-MIB)
- RFC 2863 — IF-MIB; RFC 3635 — EtherLike-MIB; RFC 6933 — ENTITY-MIB
- RMON by SNMP — <https://github.com/technomagniaque/zabbix-template-rmon>

## Changelog

See [CHANGELOG.md](https://github.com/technomagniaque/zabbix-template-cisco-sg300/blob/main/CHANGELOG.md).
