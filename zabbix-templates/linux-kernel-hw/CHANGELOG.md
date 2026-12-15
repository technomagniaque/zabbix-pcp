# Changelog

## 7.0-2 (2026-12-14)

- Added active-checks variant `template_linux_kernel_hw_zabbix_agent_active.yaml` (visible name `Linux Kernel and Hardware Telemetry by Zabbix agent (active)`, technical `template` `Linux Kernel and Hardware Telemetry by Zabbix agent active` per Zabbix `ZBX_PREG_INTERNAL_NAMES`).
- Updated `tools/generate_template.py` with `--active` and `--all` flags: converts master items (`linux.telemetry[fast]`, `linux.telemetry[slow]`) and `linux.telemetry[temp.discovery]` LLD rule to `ZABBIX_ACTIVE`, keeps dependent items/prototypes unchanged, and generates distinct deterministic UUIDv4s.
- Updated `tools/validate_template.py` and `tools/run_checks.sh` to validate both passive and active variants (and ensure zero UUID overlap between variants).

## 7.0-1 (2026-11-19)

- Initial public release (Zabbix 7.0 / 7.4 / 8.0 compatible).
- Preserves the lightweight POSIX `sh` + `awk` collector (`files/linux-telemetry.sh`) with no extra background daemon required.
- Two `UserParameter` master items (`linux.telemetry[fast]` at `1s` and `linux.telemetry[slow]` at `30s`) with `nodata` availability triggers.
- 21 dependent items covering VM paging/swap, TCP/UDP SNMP counters, softnet queue stats, kernel entropy, allocated file handles, CPU scaling frequency, systemd units, and CPU/NVMe hwmon temperatures (`DISCARD_VALUE` on optional hwmon fields, `DISCARD_UNCHANGED_HEARTBEAT` on slow items).
- Macro-driven intervals, retention (`60d` history, `1095d` trends), heartbeats, and alert thresholds (`{$LKH.*}`), plus 3 overview graphs and a template dashboard.
