# Changelog

## 7.0-1 (2026-11-19)

- Initial public release (Zabbix 7.0 / 7.4 / 8.0 compatible).
- Preserves the lightweight POSIX `sh` + `awk` collector (`files/linux-telemetry.sh`) with no extra background daemon required.
- Two `UserParameter` master items (`linux.telemetry[fast]` at `1s` and `linux.telemetry[slow]` at `30s`) with `nodata` availability triggers.
- 21 dependent items covering VM paging/swap, TCP/UDP SNMP counters, softnet queue stats, kernel entropy, allocated file handles, CPU scaling frequency, systemd units, and CPU/NVMe hwmon temperatures (`DISCARD_VALUE` on optional hwmon fields, `DISCARD_UNCHANGED_HEARTBEAT` on slow items).
- Macro-driven intervals, retention (`60d` history, `1095d` trends), heartbeats, and alert thresholds (`{$LKH.*}`), plus 3 overview graphs and a template dashboard.
