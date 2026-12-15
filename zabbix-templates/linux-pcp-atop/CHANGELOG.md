# Changelog

## 1.1.0 - 2026-12-14

- Added active-checks variant `template_linux_pcp_atop_agent2_active.yaml` (visible name `Linux atop-style Performance by PCP and Zabbix agent 2 (active)`, technical `template` `Linux atop-style Performance by PCP and Zabbix agent 2 active`).
- Updated `tools/generate_template.py` with `--active` and `--all` flags: switches master `pcp.fetch[*]` items and `pcp.discovery[*]` LLD rules to `ZABBIX_ACTIVE`, keeps dependent items/prototypes unchanged, and generates distinct deterministic UUIDv4s.
- Updated `tools/validate_template.py` and `tools/run_checks.sh` to validate both passive and active variants.

## 1.0.0 - 2026-12-14

- Initial release under `zabbix-templates/linux-pcp-atop/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Implements atop-style telemetry (`pcp-atop` metric scope) over `zabbix-agent2-plugin-pcp` (`0` forks/s): CPU total & per-core, load averages, memory/swap, PSI pressure, physical/NVMe disks and LVM/DM volumes, network interfaces, process states + top 5 CPU/RAM consumers, and RPC/NFS activity.
