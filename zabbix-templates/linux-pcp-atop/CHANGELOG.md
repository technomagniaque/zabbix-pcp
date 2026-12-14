# Changelog

## 1.0.0 - 2026-12-14

- Initial release under `zabbix-templates/linux-pcp-atop/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Implements atop-style telemetry (`pcp-atop` metric scope) over `zabbix-agent2-plugin-pcp` (`0` forks/s): CPU total & per-core, load averages, memory/swap, PSI pressure, physical/NVMe disks and LVM/DM volumes, network interfaces, process states + top 5 CPU/RAM consumers, and RPC/NFS activity.
