# Changelog

## 1.1.1 - 2026-12-24

- Corrected in both variants: an unreadable value made the item *not supported* (`pcp.atop.cpu.util.total`, `pcp.atop.mem.available.pct`, `pcp.atop.proc.top_cpu` and `pcp.atop.proc.top_mem`; for example a PCP answer without the metric).
  The template asked Zabbix to discard it with `error_handler` on a JavaScript step, but Zabbix ignores that without a word. The script now
  returns a marker that a second step discards.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version.

## 1.1.0 - 2026-12-14

- Added active-checks variant `template_linux_pcp_atop_agent2_active.yaml` (visible name `Linux atop-style Performance by PCP and Zabbix agent 2 (active)`, technical `template` `Linux atop-style Performance by PCP and Zabbix agent 2 active`).
- Updated `tools/generate_template.py` with `--active` and `--all` flags: switches master `pcp.fetch[*]` items and `pcp.discovery[*]` LLD rules to `ZABBIX_ACTIVE`, keeps dependent items/prototypes unchanged, and generates distinct deterministic UUIDv4s.
- Updated `tools/validate_template.py` and `tools/run_checks.sh` to validate both passive and active variants.

## 1.0.0 - 2026-12-14

- Initial release under `zabbix-templates/linux-pcp-atop/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Implements atop-style telemetry (`pcp-atop` metric scope) over `zabbix-agent2-plugin-pcp` (`0` forks/s): CPU total & per-core, load averages, memory/swap, PSI pressure, physical/NVMe disks and LVM/DM volumes, network interfaces, process states + top 5 CPU/RAM consumers, and RPC/NFS activity.
