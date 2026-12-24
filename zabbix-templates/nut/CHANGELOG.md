# Changelog

All notable changes to `NUT UPS by Zabbix agent` are documented in this file.

## [7.0-2] - 2026-12-24

### Fixed
- An unreadable value made the item *not supported* (`nut.exporter.devices`, `nut.exporter.servers`, `nut.ups.alarm`, `nut.ups.power_source`, `nut.ups.realpower`, `nut.server.response_time` and `nut.experimental.sel.percent_used`; for example a UPS or a NUT server that stops answering).
  The template asked Zabbix to discard it with `error_handler` on a JavaScript step, but Zabbix ignores that without a word. The script now
  returns a marker that a second step discards.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version.

## [7.0-1] - 2026-11-19

### Added
- Generic Zabbix 7.0+ template (`template_nut_ups_zabbix_agent.yaml`, compatible 7.0 / 7.4 / 8.0) generated deterministically by `tools/generate_template.py`.
- Companion daemon `files/zabbix-nut-exporter` (Python 3 stdlib, persistent TCP 3493 connections, atomic `/run` JSON output, zero fork per poll via `vfs.file.contents`), systemd sandboxed unit, and idempotent installer with `--check` and `--rollback`.
- Server and device LLD (`nut.server.discovery`, `nut.device.discovery`) with per-variable overrides (`{#NUT.VARS}`): creates battery items only for devices publishing battery variables, and PSU triggers for `device.type = psu`.
- Extended IPMI/PDU NUT driver coverage: PSU redundancy, fan redundancy, Dell OEM cumulative energy / peak power / BMC power thresholds, chassis fault flags, IPMI SEL usage & overflow, plus conditional LLD rules for per-PSU (`experimental.psu.n.*`), fans (`experimental.fan.n.*`), and analog SDR sensors (`experimental.ipmi.sensor.*`).
- Full static + end-to-end validator (`tools/validate_template.py`), official Zabbix import pipeline check (`tools/zabbix_import_check.php`), GitHub Actions CI, English & French READMEs.
