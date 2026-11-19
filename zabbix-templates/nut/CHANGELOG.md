# Changelog

All notable changes to `NUT UPS by Zabbix agent` are documented in this file.

## [7.0-1] - 2026-11-19

### Added
- Generic Zabbix 7.0+ template (`template_nut_ups_zabbix_agent.yaml`, compatible 7.0 / 7.4 / 8.0) generated deterministically by `tools/generate_template.py`.
- Companion daemon `files/zabbix-nut-exporter` (Python 3 stdlib, persistent TCP 3493 connections, atomic `/run` JSON output, zero fork per poll via `vfs.file.contents`), systemd sandboxed unit, and idempotent installer with `--check` and `--rollback`.
- Server and device LLD (`nut.server.discovery`, `nut.device.discovery`) with per-variable overrides (`{#NUT.VARS}`): creates battery items only for devices publishing battery variables, and PSU triggers for `device.type = psu`.
- Extended IPMI/PDU NUT driver coverage: PSU redundancy, fan redundancy, Dell OEM cumulative energy / peak power / BMC power thresholds, chassis fault flags, IPMI SEL usage & overflow, plus conditional LLD rules for per-PSU (`experimental.psu.n.*`), fans (`experimental.fan.n.*`), and analog SDR sensors (`experimental.ipmi.sensor.*`).
- Full static + end-to-end validator (`tools/validate_template.py`), official Zabbix import pipeline check (`tools/zabbix_import_check.php`), GitHub Actions CI, English & French READMEs.
