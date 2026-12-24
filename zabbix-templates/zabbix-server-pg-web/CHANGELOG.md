# Changelog

## 7.0-2 (2026-12-24)

- Corrected: "No data from collector" never fired. `nodata()` read the raw document, which keeps no history, and Zabbix 8.0 cannot evaluate it. It now reads `zbxpg.exporter.seq`.
- Corrected: an unreadable value made the item *not supported* (`zbxpg.pg.cache.hit_ratio`; for example PostgreSQL that cannot be reached).
  The template asked Zabbix to discard it with `error_handler` on a JavaScript step, but Zabbix ignores that without a word. The script now
  returns a marker that a second step discards.
- Corrected: "Collector sequence stalled" fired at every start of the server and after every cut, because the first value received is
  both the minimum and the maximum. The sequence must now also equal its value of 30 seconds ago.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version.

## 7.0-1 (2026-11-19)

- Initial public release (Zabbix 7.0 / 7.4 / 8.0 compatible).
- Persistent Python exporter (`files/zabbix-server-extra-exporter`) with 0 forks/s for PostgreSQL counters and `/proc/net/tcp*`, and 30s slow polling for DB size, TimescaleDB chunks and systemd units.
- LLD rules for systemd services (with `REGEXP` severity override for critical units) and TCP port groups.
- Macro-driven history (`60d`) and trends (`1095d`) retention.
