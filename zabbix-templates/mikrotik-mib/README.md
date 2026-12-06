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
