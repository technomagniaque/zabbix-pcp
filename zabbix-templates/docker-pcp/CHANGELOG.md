# Changelog

## 1.0.0 - 2026-12-14

- Initial release under `zabbix-templates/docker-pcp/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Monitors Docker daemon and containers via the upstream PCP `docker` PMDA (`/usr/lib/pcp/pmdas/docker`) and `zabbix-agent2-plugin-pcp` (`0` forks/s, Zabbix Agent 2 never accesses `/var/run/docker.sock`).
- Profiles `files/docker-fast.metrics` (`1s`) and `files/docker-slow.metrics` (`30s`), container discovery via `pcp.discovery[docker.name]`, CPU/memory derived percentages, host container summary counts, and triggers for PMDA absent, stalled collector, stopped/restarted/paused/missing containers, memory near limit, OOM allocation failures (`failcnt`), and high CPU usage.
