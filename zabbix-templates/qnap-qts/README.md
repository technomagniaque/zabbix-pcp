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

## Additional macros

Template macros not documented elsewhere in this file:

| Macro | Default | Description |
| --- | --- | --- |
| `{$QNAP.APP.NAME.MATCHES}` | `^.*$` | Regex of QPKG applications to discover (set to '^$' to disable QPKG discovery). |
| `{$QNAP.CPU.UTIL.WARN}` | `90` | CPU utilization warning threshold (%). |
| `{$QNAP.ENC.TEMP.CRIT}` | `70` | Enclosure temperature critical threshold (°C). |
| `{$QNAP.ENC.TEMP.WARN}` | `60` | Enclosure temperature warning threshold (°C). |
| `{$QNAP.HDD.TEMP.CRIT}` | `55` | Disk temperature critical threshold (°C). |
| `{$QNAP.HDD.TEMP.WARN}` | `48` | Disk temperature warning threshold (°C). |
| `{$QNAP.HISTORY.FAST}` | `60d` | History retention for fast metrics. |
| `{$QNAP.HISTORY.SLOW}` | `60d` | History retention for slow metrics. |
| `{$QNAP.ICMP.LOSS.WARN}` | `20` | ICMP packet loss warning threshold (%). |
| `{$QNAP.ICMP.RESP.WARN}` | `0.15` | ICMP response time warning threshold (s). |
| `{$QNAP.IF.NAME.MATCHES}` | `^.*$` | Regex of network interfaces to discover. |
| `{$QNAP.IF.NAME.NOT_MATCHES}` | `^(lo\|dummy[0-9]*\|docker[0-9]*\|lxc.*\|veth.*)$` | Regex of network interfaces to exclude. |
| `{$QNAP.IFCONTROL}` | `1` | Set to 0 (with interface context) to suppress link-down alerts on unused ports. |
| `{$QNAP.INTERVAL.ICMP}` | `30s` | ICMP ping / loss / response time interval. |
| `{$QNAP.INTERVAL.SLOW}` | `30s` | Slow SNMP bulk walk interval (enclosures, fans, PSUs, disks, RAID, pools, volumes, LUNs). |
| `{$QNAP.INTERVAL.SMART}` | `5m` | SNMP bulk walk interval for detailed QTS-MIB SMART attribute table and QPKG applications. |
| `{$QNAP.LLD.HEARTBEAT}` | `1h` | Heartbeat for LLD unchanged-data discarding. |
| `{$QNAP.MEM.UTIL.CRIT}` | `95` | Memory utilization critical threshold (%). |
| `{$QNAP.MEM.UTIL.WARN}` | `85` | Memory utilization warning threshold (%). |
| `{$QNAP.POOL.FREE.CRIT}` | `5` | Storage pool critical free space threshold (%). |
| `{$QNAP.POOL.FREE.WARN}` | `15` | Storage pool low free space warning threshold (%). |
| `{$QNAP.SNMP.TIMEOUT}` | `5m` | SNMP unavailability trigger window. |
| `{$QNAP.TRENDS}` | `1095d` | Trends retention period. |
| `{$QNAP.VOLUME.FREE.CRIT}` | `5` | Volume critical free space threshold (%). |
| `{$QNAP.VOLUME.FREE.WARN}` | `15` | Volume low free space warning threshold (%). |

