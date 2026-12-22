# Changelog

## Unreleased
- Fix: the `vendor` block is now produced by `tools/generate_template.py` (it had only been added to the YAML, so a regeneration would have dropped it). The YAML content is unchanged.

## 1.0.0 - 2026-11-19

- Initial public release using native Go Zabbix Agent 2 plugin (`zabbix-agent2-plugin-pcp`, generic libpcp bridge supporting any present and future PMDA).
- Master items `pcp.fetch[zfs-fast]` (1s) and `pcp.fetch[zfs-slow]` (30s) with 51 dependent items and 4 LLD rules (NUMA nodes, ZFS pools, SATA/SAS SMART disks, and active PCP PMDAs).
- Standardized `60d` history and `1095d` trends macros.
