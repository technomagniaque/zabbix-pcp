# Changelog

## 7.0-1 (2026-11-19)

- Initial public release (Zabbix 7.0 / 7.4 / 8.0 compatible).
- Persistent Python exporter (`files/zabbix-server-extra-exporter`) with 0 forks/s for PostgreSQL counters and `/proc/net/tcp*`, and 30s slow polling for DB size, TimescaleDB chunks and systemd units.
- LLD rules for systemd services (with `REGEXP` severity override for critical units) and TCP port groups.
- Macro-driven history (`60d`) and trends (`1095d`) retention.
