# Changelog

## 7.0-1 (2026-12-24)

- First extended alerts version, generated from the standard version 7.0-1: same items and keys, 44 added alerts.
- Internal statistics of the Zabbix server, disk of the database, web interface and certificate: nothing to install (27 alerts).
- `files/zabbix-server-extra-exporter` 1.1.0: PostgreSQL health, TimescaleDB jobs, service restarts, backup jobs (17 alerts). The fields of
  version 1.0.0 are unchanged.
- The "No data from collector" alert reads an item that keeps its history, so Zabbix 8.0 can evaluate it.
- Estimates: those of the caches close as soon as the cache is enlarged, those of the disk within hours after space was freed.
- Buffer cache hit ratio: no longer unsupported while PostgreSQL does not answer. Zabbix ignores `error_handler` on a JavaScript step, so a second step discards the value.
