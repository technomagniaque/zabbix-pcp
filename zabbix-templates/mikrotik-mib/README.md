# MikroTik RouterOS by SNMP (MIKROTIK-MIB)

Generic, self-contained Zabbix template (**7.0 / 7.4 / 8.0**) exploiting the full **MIKROTIK-MIB** (`1.3.6.1.4.1.14988`) alongside `IF-MIB` (64-bit `ifXTable`), `HOST-RESOURCES-MIB`, `SNMPv2-MIB`, and ICMP ping.

- **Author**: `technomagniaque`
- **License**: MIT
- **Export format**: Zabbix `7.0` (verified on Zabbix `8.0.0`)

## Highlights

- **SNMP bulk walks + dependent items & LLD**: only 4 SNMP bulk walks (`fast`, `system`, `services`, `ifstats`) with `history: 0` on raw masters.
- **Zero unsupported items on any MikroTik model**: absent hardware features (SFP/SFP+, PoE-Out, Wi-Fi Wave2, VRRP, Netwatch, LTE, IP pools, queues) simply return empty LLD arrays and create no dead items.
- **Full `MIKROTIK-MIB` coverage**:
  - `mtxrSystem` & `mtxrLicense`: display name, board name, serial, RouterOS version, build time, license level/ID, RouterBOOT current vs upgrade firmware (with upgrade-available trigger).
  - `mtxrHealth` & `mtxrGaugeTable` (`.3.100`): dynamic discovery of all RouterOS 7 temperature, fan, voltage, current, power and status sensors with automatic unit scaling (`dV`/`dA`/`dW` × `0.1`).
  - `mtxrCT` (`.22`): Connection Tracking active entries (Total / IPv4 / IPv6) at fast cadence.
  - `mtxrDHCP` (`.6`) & `mtxrIpPoolTable` (`.23`): active DHCP leases + per-pool utilization %.
  - `mtxrPOETable` (`.15`): PoE-Out status, voltage, current, power + overload/short-circuit triggers.
  - `mtxrOpticalTable` (`.19`): SFP/SFP+ RX/TX power (dBm), temperature, supply voltage, vendor/serial, RX-LOS & TX-Fault triggers.
  - `mtxrWifi` (`.21`): Wave2 / 802.11ax interfaces (SSID, channel), registered clients (signal, TX/RX rate), CAPsMAN & CAP mode.
  - `mtxrVrrpTable` (`.25`), `mtxrNetwatchTable` (`.26`), `mtxrNeighborTable` (`.11`), `mtxrPartitionTable` (`.17`), `mtxrQueueSimpleTable` (`.2.1`), `mtxrLTEModemTable` (`.16.1`), `mtxrInterfaceStatsTable` (`.14.1`), `mtxrIPSec` (`.20`), `mtxrHotspot` (`.5`).
  - `IF-MIB` 64-bit (`ifXTable`): traffic bps, packets pps, errors, discards, link status, speed, traffic graph prototypes.
  - `HOST-RESOURCES-MIB`: per-core CPU utilization, RAM & flash storage utilization.

## Zabbix Template Guidelines Compliance

| Guideline | Status | Notes |
| --- | --- | --- |
| Deterministic UUIDv4 | OK | Generated via `tools/generate_template.py`, checked by `tools/validate_template.py` |
| Master SNMP bulk `walk[]` + dependent items | OK | `history: 0` on raw masters, `DISCARD_VALUE` on optional OIDs |
| All intervals, thresholds & LLD filters in macros | OK | 29 documented `{$MIKROTIK.*}` macros |
| Trigger dependencies | OK | ICMP → SNMP → uptime |
| Standard tags (`class`, `target`, `component`) | OK | Applied on template and items |
| No lab-specific data | OK | Checked by `tools/validate_template.py` |
| Fast interval default (`1s`) | Justified | Follows lab rule (`1s` fast / `30s` slow; ~135 ms walk on hAP ax3); adjustable via `{$MIKROTIK.INTERVAL.FAST}` |

## Validation

```bash
bash tools/run_checks.sh --static-only   # or without --static-only: real Zabbix 7.0/7.4/8.0 import check (php-cli)
python3 tools/generate_template.py --check
python3 tools/validate_template.py
MIKROTIK_MIB=/path/to/MIKROTIK-MIB.mib python3 -m unittest tools/test_mib_oids.py
```

## Additional macros

Template macros not documented elsewhere in this file:

| Macro | Default | Description |
| --- | --- | --- |
| `{$MIKROTIK.CPU.UTIL.WARN}` | `90` | CPU core utilization warning threshold (%). |
| `{$MIKROTIK.CT.WARN}` | `50000` | Connection tracking active entries warning threshold. |
| `{$MIKROTIK.HISTORY.FAST}` | `60d` | History retention for fast-changing metrics. |
| `{$MIKROTIK.HISTORY.SLOW}` | `60d` | History retention for slow-changing metrics. |
| `{$MIKROTIK.ICMP.LOSS.WARN}` | `20` | ICMP packet loss warning threshold (%). |
| `{$MIKROTIK.ICMP.RESP.WARN}` | `0.15` | ICMP response time warning threshold (s). |
| `{$MIKROTIK.IF.ERRORS.WARN}` | `2` | Interface error rate warning threshold (errors/s). |
| `{$MIKROTIK.IF.NAME.MATCHES}` | `^.*$` | Regex of interface names to discover. |
| `{$MIKROTIK.IF.NAME.NOT_MATCHES}` | `^(lo\|dummy[0-9]*)$` | Regex of interface names to exclude from discovery. |
| `{$MIKROTIK.IF.UTIL.WARN}` | `90` | Interface bandwidth utilization warning threshold (%). |
| `{$MIKROTIK.IFCONTROL}` | `1` | Set to 0 (with interface context) to suppress link-down triggers on non-critical ports. |
| `{$MIKROTIK.INTERVAL.ICMP}` | `30s` | ICMP ping / loss / latency polling interval. |
| `{$MIKROTIK.INTERVAL.IFSTATS}` | `30s` | SNMP bulk walk interval for hardware interface error counters (mtxrInterfaceStatsTable). |
| `{$MIKROTIK.INTERVAL.SLOW}` | `30s` | Slow SNMP bulk walk interval (system, health sensors, PoE, SFP, Wi-Fi, IP pools, VRRP, Netwatch, queues, memory/storage). |
| `{$MIKROTIK.IPPOOL.UTIL.WARN}` | `85` | DHCP IP pool utilization warning threshold (%). |
| `{$MIKROTIK.LLD.HEARTBEAT}` | `1h` | Heartbeat for LLD unchanged-data discarding. |
| `{$MIKROTIK.MEM.UTIL.CRIT}` | `95` | Memory utilization critical threshold (%). |
| `{$MIKROTIK.MEM.UTIL.WARN}` | `85` | Memory utilization warning threshold (%). |
| `{$MIKROTIK.SFP.RX.LOW}` | `-20` | SFP/SFP+ low optical RX power warning threshold (dBm). |
| `{$MIKROTIK.SFP.TEMP.WARN}` | `65` | SFP/SFP+ module temperature warning threshold (°C). |
| `{$MIKROTIK.SNMP.TIMEOUT}` | `5m` | SNMP unavailability trigger window. |
| `{$MIKROTIK.STORAGE.MATCHES}` | `^.*$` | Regex of storage descriptions to discover. |
| `{$MIKROTIK.STORAGE.NOT_MATCHES}` | `^$` | Regex of storage descriptions to exclude. |
| `{$MIKROTIK.STORAGE.UTIL.CRIT}` | `95` | Flash/disk utilization critical threshold (%). |
| `{$MIKROTIK.STORAGE.UTIL.WARN}` | `85` | Flash/disk utilization warning threshold (%). |
| `{$MIKROTIK.TEMP.CRIT}` | `85` | Temperature sensor critical threshold (°C). |
| `{$MIKROTIK.TEMP.WARN}` | `70` | Temperature sensor warning threshold (°C). |
| `{$MIKROTIK.TRENDS}` | `1095d` | Trends retention period. |

