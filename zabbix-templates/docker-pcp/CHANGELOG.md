# Changelog

## 7.0-3 - 2026-12-25

- Corrected: "Container is paused" and "Container restarted or restarting" (by its state) never fired, and the numbers of paused and restarting containers stayed at 0. The PMDA answers `2` and `4`, not `1`; the items now store `1`.
- New: an alert when Docker stops. The PMDA then repeats its last values for ever, so nothing showed it. New item `pcp.docker.stats.fresh` and macro `{$DOCKER.FROZEN.TIME}` (`5m`).
- Corrected: seven items became unsupported while pmcd or the PMDA did not work. They now store nothing.
- Corrected: the state of "docker PMDA collector stalled or Docker daemon unreachable" was unknown on a host without any data.
- Changed: `{$DOCKER.LLD.LIFETIME}` is `1d` instead of `7d`. Disabled items still use the configuration cache of the server, 38 to 50 KiB for each removed container (measured), and only their deletion gives it back. **The history of a removed container is deleted with its items**: to keep it longer, set the macro on the host before the import, because the import replaces the macros of the template.
- Item keys and UUIDs are unchanged: the history of the existing containers is kept when the template is imported over the previous version.

## 7.0-2 - 2026-12-24

- Corrected: `docker.cpu_stats.host_pct[{#PCP.INST}]` stored `0` every second for a removed container. It now stores nothing when the CPU metrics are absent.
- Corrected: the items of a removed container stayed enabled for 7 days, which can fill the configuration cache of a server whose hosts start many short-lived containers. They are now disabled at once (`enabled_lifetime_type: DISABLE_IMMEDIATELY`) and still deleted, with their history, after `{$DOCKER.LLD.LIFETIME}` (`7d`, unchanged).
- New macro `{$DOCKER.NAME.NOT_MATCHES}` (default `^$`: ignores nothing) to ignore containers by name. The discovery now reads the names in the fast document instead of a separate request: `{$DOCKER.LLD.INTERVAL}` is gone, and `docker.name` must stay in `docker-fast.metrics`.
- "Container metrics disappeared" no longer fires for a removed container, since its items are disabled.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version.

## 1.1.0 - 2026-12-14

- Added active-checks variant `template_docker_pcp_agent2_active.yaml` (visible name `Docker containers by PCP docker PMDA and Zabbix agent 2 (active)`, technical `template` `Docker containers by PCP docker PMDA and Zabbix agent 2 active`).
- Updated `tools/generate_template.py` with `--active` and `--all` flags: switches master `pcp.fetch[docker-*]` items and `pcp.discovery[docker.name]` LLD rule to `ZABBIX_ACTIVE`, keeps dependent items/prototypes unchanged, and generates distinct deterministic UUIDv4s.
- Updated `tools/validate_template.py` and `tools/run_checks.sh` to validate both passive and active variants.

## 1.0.1 - 2026-12-14

- **JS preprocessing (no exceptions on stopped/missing/unlimited containers)**:
  - `docker.cpu_stats.host_pct[{#PCP.INST}]`: returns `0` when `docker.running` is `0` or when CPU metrics (`total_usage`, `system_cpu_usage`) are absent or non-positive instead of throwing `'CPU rate absent'`.
  - `docker.memory_stats.usage.pct[{#PCP.INST}]`: returns `0` when `docker.running` is `0`; returns `''` (discarded cleanly by `MATCHES_REGEX` + `DISCARD_VALUE` without item error) when memory metrics are absent, `limit <= 0`, or `limit > 2^62` (unlimited cgroup memory).
  - Removed unsupported `error_handler: DISCARD_VALUE` from `JAVASCRIPT` steps (ignored by Zabbix import validator).
- **Documentation & tests**:
  - Documented cgroup v2 behavior (Docker 29.10.2 / API 1.57): `memory_stats.stats.rss` and `memory_stats.stats.cache` always report `0` on cgroup v2 and must not be used for calculations or triggers.
  - Added stopped container, missing metrics, cgroup v2 (`rss=0`, `cache=0`), `limit=0`, and `limit > 2^62` test cases to `tools/validate_template.py` (executed by `tools/run_checks.sh`).

## 1.0.0 - 2026-12-14

- Initial release under `zabbix-templates/docker-pcp/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Monitors Docker daemon and containers via the upstream PCP `docker` PMDA (`/usr/lib/pcp/pmdas/docker`) and `zabbix-agent2-plugin-pcp` (`0` forks/s, Zabbix Agent 2 never accesses `/var/run/docker.sock`).
- Profiles `files/docker-fast.metrics` (`1s`) and `files/docker-slow.metrics` (`30s`), container discovery via `pcp.discovery[docker.name]`, CPU/memory derived percentages, host container summary counts, and triggers for PMDA absent, stalled collector, stopped/restarted/paused/missing containers, memory near limit, OOM allocation failures (`failcnt`), and high CPU usage.
