# Changelog

## 7.0-1 (2026-12-23)

- First extended alerts version, generated from the standard version 7.0-1: same items and keys, 34 added alerts.
- 12 added items and 3 discovery rules (NUMA nodes, ECC memory controllers, PCIe root ports), read with native agent keys.
- `files/linux-telemetry.sh` also reports automatic service restarts, every hwmon sensor, and answers `temp.discovery`.
- The two "No ... telemetry data" alerts read an item that keeps its history, so Zabbix 8.0 can evaluate them.
- A discovered sensor that disappears stays enabled until its deletion (7 days), so that the alert on a lost NVMe drive can sound.
- Swap, MCE, THR and TRM items: no longer unsupported on a host without swap or without these interrupt lines. Zabbix ignores `error_handler` on a JavaScript step, so a second step discards the value.
