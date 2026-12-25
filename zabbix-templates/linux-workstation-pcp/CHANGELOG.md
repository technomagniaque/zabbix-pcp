# Changelog

## 1.1.1 - 2026-12-24 (vendor version 7.0-1)

- Fixed: "pmcd unreachable by Agent 2 plugin" (*High*) fired on the first reading after a start of the computer, when the agent was ready before
  pmcd. It now needs 2 minutes without pmcd and at least one minute of readings, so a real failure is
  reported after about 2 minutes instead of 30 seconds, or after 1 minute if pmcd has not answered since the start.
- Fixed: the NFS items "Read RTT" and "Write RTT" were shown in `ms`, like a response time. They are the milliseconds waited per second by all the
  requests together: they are now named "Read / Write time waited by all requests", in `ms/s`. The values themselves are unchanged.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version. A dashboard or a script that
  looks for these two items **by name** must be updated.

## 1.1.0 - 2026-12-14

- Added active-checks variant `template_linux_workstation_pcp_agent2_active.yaml` (visible name `Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2 (active)`, technical `template` `Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2 active`).
- Updated `tools/generate_template.py` with `--active` and `--all` flags: switches master `pcp.fetch[*]` items and `pcp.discovery[*]` / `pcp.pmda.list` LLD rules to `ZABBIX_ACTIVE`, keeps dependent items/prototypes unchanged, and generates distinct deterministic UUIDv4s.
- Updated `tools/validate_template.py` and `tools/run_checks.sh` to validate both passive and active variants.

## 1.0.0 - 2026-11-21

- Initial standalone publication under `zabbix-templates/linux-workstation-pcp/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Standardized descriptions on all items, prototypes, LLD rules, macros, and triggers (`opdata` + `scope` tags), deterministic generator `--check`, static validator, and CI workflow.
