# Changelog

## 7.0-1 (2026-11-19)

- Initial public release (Zabbix 7.0 / 7.4 / 8.0 compatible).
- Generic `linux.pcp.*` derived metrics replacing host-specific prefixes.
- Trapper LLD rules for NUMA nodes, NVMe SMART drives and jbd2 journals via `files/pcp-lld-publisher`.
- JavaScript hex-to-int preprocessing for NVMe SMART `critical_warning`.
- Macro-controlled history (`60d`) and trends (`1095d`) retention.
