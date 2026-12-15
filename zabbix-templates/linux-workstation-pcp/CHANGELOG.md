# Changelog

## 1.1.0 - 2026-12-14

- Added active-checks variant `template_linux_workstation_pcp_agent2_active.yaml` (visible name `Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2 (active)`, technical `template` `Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2 active`).
- Updated `tools/generate_template.py` with `--active` and `--all` flags: switches master `pcp.fetch[*]` items and `pcp.discovery[*]` / `pcp.pmda.list` LLD rules to `ZABBIX_ACTIVE`, keeps dependent items/prototypes unchanged, and generates distinct deterministic UUIDv4s.
- Updated `tools/validate_template.py` and `tools/run_checks.sh` to validate both passive and active variants.

## 1.0.0 - 2026-11-21

- Initial standalone publication under `zabbix-templates/linux-workstation-pcp/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Standardized descriptions on all items, prototypes, LLD rules, macros, and triggers (`opdata` + `scope` tags), deterministic generator `--check`, static validator, and CI workflow.
