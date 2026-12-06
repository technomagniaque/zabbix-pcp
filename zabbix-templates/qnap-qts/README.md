# QNAP QTS by SNMP (QTS-MIB)

Generic, self-contained Zabbix template (**7.0 / 7.4 / 8.0**) exploiting the full **QTS-MIB (`NAS.mib`, `1.3.6.1.4.1.55062`)**, **QNAP Storage/System MIB (`1.3.6.1.4.1.24681`)**, `HOST-RESOURCES-MIB`, `IF-MIB` (64-bit `ifXTable`), `SNMPv2-MIB`, and ICMP ping.

- **Author**: `technomagniaque`
- **License**: MIT
- **Export format**: Zabbix `7.0` (verified on Zabbix `8.0.0`)

## Highlights

- **3 SNMP bulk walks + dependent items & LLD** (`fast`, `slow`, `smart` with `history: 0` on raw masters): minimal load on ARM/x86 QNAP SNMP agents and **zero unsupported items** for absent hardware features (redundant PSUs, iSCSI LUNs, multiple enclosures/volumes).
- **Real-world QTS fixes validated against QTS 5.2**:
  - Volume capacity/free counters (`55062.1.10.9.1.{3,4}`) are reported in **KiB** → multiplied by `1024` for true bytes.
  - Volume state text (`.5`, `"Ready"`). Column `.6` is `volumeSSDCache` (0/1), exposed as `SSD cache enabled` (QTS-MIB has no numeric volume status).
  - RAID level (`.7`, `"Single"`/`"RAID1"`…) and status (`.4`, `"Ready"`) typed as `CHAR`.
  - Synthetic `BOOT`/`USB` enclosures filtered via `{$QNAP.ENCLOSURE.NOT_MATCHES}`; dummy desktop PSU entries filtered automatically.
- **Full `QTS-MIB` coverage**:
  - Enclosures (model, serial, temperature with WARN/CRIT triggers).
  - CPU global + per-core utilization; RAM total, available & utilization % (`HOST-RESOURCES-MIB`).
  - Fans (name, RPM, alarm status) & redundant PSUs (status, fan, temperature).
  - Physical disks (vendor, model, serial, type, capacity, temperature, SMART state, hot spare).
  - **Detailed SMART attributes** (`diskSMARTInfoTable`, `55062.1.10.3`): raw value (`Counter64`), normalized value, and per-attribute status (`"Good"`, HIGH trigger on abnormal status).
  - Disk performance (`diskPerformanceTable`): IOPS & latency per block device/volume.
  - RAID groups, Storage Pools (free % + WARN/CRIT), Volumes (free % + WARN/CRIT, state text, SSD cache), iSCSI LUNs, and installed QPKG applications (`applicationsTable`: version, display permission).
  - `IF-MIB` 64-bit network interfaces with traffic graphs and link-down triggers.

## Zabbix Template Guidelines Compliance

| Guideline | Status | Notes |
| --- | --- | --- |
| Deterministic UUIDv4 | OK | Generated via `tools/generate_template.py`, checked by `tools/validate_template.py` |
| Master SNMP bulk `walk[]` + dependent items | OK | `history: 0` on raw masters, `DISCARD_VALUE` on optional OIDs |
| All intervals, thresholds & LLD filters in macros | OK | 27 documented `{$QNAP.*}` macros |
| Trigger dependencies | OK | ICMP → SNMP → uptime |
| Standard tags (`class`, `target`, `component`) | OK | Applied on template and items |
| No lab-specific data | OK | Checked by `tools/validate_template.py` |
| Fast interval default (`10s`) / SMART (`5m`) | Justified | ARM QNAP SNMP agent takes ~3.0 s per fast walk (benchmarked live); `10s` prevents SNMP timeouts while staying tunable to `1s` on x86 QNAP models via `{$QNAP.INTERVAL.FAST}` |

## Validation

```bash
bash tools/run_checks.sh --static-only   # or without --static-only: real Zabbix 7.0/7.4/8.0 import check (php-cli)
python3 tools/generate_template.py --check
python3 tools/validate_template.py
QNAP_MIB=/path/to/NAS.mib python3 -m unittest tools/test_template.py
```
