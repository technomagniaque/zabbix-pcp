# Docker containers by PCP docker PMDA and Zabbix agent 2

Production-ready Zabbix template (**7.0 / 7.4 / 8.0**) for monitoring Docker Engine and containers through the upstream PCP `docker` PMDA (`/usr/lib/pcp/pmdas/docker`) and the native Go Zabbix Agent 2 PCP plugin (`zabbix-agent2-plugin-pcp`).

- Author: technomagniaque (`MIT` license)
- Export format: `7.0` (`template_docker_pcp_agent2.yaml` passive checks, `template_docker_pcp_agent2_active.yaml` active checks)
- Version française : [README.fr.md](README.fr.md)

## Why PCP `docker` PMDA instead of direct Zabbix Agent 2 Docker socket access?

| Aspect | Official *Docker by Zabbix agent 2* | **PCP `docker` PMDA + `zabbix-agent2-plugin-pcp`** |
| --- | --- | --- |
| Docker socket access | `zabbix` user must access `/var/run/docker.sock` (root-equivalent privilege) | **Zabbix Agent 2 never touches `/var/run/docker.sock`** (reads only local `pmcd`) |
| Collection architecture | Dedicated Agent 2 Go plugin polling Docker API | **Upstream PCP `docker` PMDA (`0` Agent 2 forks/s) via shared `libpcp` bridge** |
| Metric batching | Separate item polls per container/endpoint | **2 atomic `pcp.fetch` calls (`1s` fast + `30s` slow)**, which also feed the discovery |
| Stopped containers & cgroup v2 | Requires custom handling | **Returns `0` when stopped; unlimited (`limit = 0` or `> 2^62`) / missing memory discarded cleanly (0 errors)** |

## Features

- **1s fast profile** (`files/docker-fast.metrics`): `pmcd.agent.status:raw`, `docker.control.timing`, container state (`name`, `pid`, `running`, `paused`, `restarting`), CPU usage rates (`total_usage:rate`, `usage_in_kernelmode:rate`, `usage_in_usermode:rate`, `system_cpu_usage:rate`, CFS throttling counters), memory (`usage`, `limit`, `max_usage`, `failcnt`, `rss`, `cache`, `swap`), and page-fault / paging rates.
- **30s slow profile** (`files/docker-slow.metrics`): Docker engine metadata (`version`, `api_version`, `os`, `kernel`, `go`, `commit`, `arch`) and detailed memory stats (`active_anon`, `inactive_anon`, `active_file`, `inactive_file`, `mapped_file`, `unevictable`, `dirty`, `writeback`, `hierarchical_memory_limit`).
- **Host summary items**: `pcp.docker.containers.{total,running,stopped,paused,restarting}` computed in JS with zero extra polls.
- **Container LLD**: reads `docker.name` of the fast profile and gives `{#PCP.INST}`, `{#CONTAINER.NAME}` and the 12-char `{#CONTAINER.SHORT_ID}`.
- **Short-lived containers**: the items of a removed container are disabled at once, then deleted with their history after `{$DOCKER.LLD.LIFETIME}`. On a host that starts many containers (builds, tests), set `{$DOCKER.NAME.NOT_MATCHES}` to ignore them by name, for example `^(build-|[a-z]+_[a-z]+[0-9]?$)`: the second part matches the names that Docker makes up. Without it, each of them adds 33 items to the server until they are deleted.
- **Triggers**: `pmcd` unreachable, Agent 2 plugin stalled (`nodata`), `docker` PMDA absent/inactive (`pmcd.agent.status['docker'] != 0` or missing), `docker` PMDA / Docker daemon stalled, Docker stopped (the PMDA then repeats its last values: no counter moves for `{$DOCKER.FROZEN.TIME}`), container stopped/paused/disappeared, container restarted or restarting (restarting state, or distinct non-zero PIDs via `countunique`), memory near limit (`>80%` / `>90%`), `memory_stats.failcnt` increase, and high host CPU share.
- **Upstream PCP `pmdadocker` & cgroup v2 notes**: `pmda_docker.so` exposes `cpu_stats` and `memory_stats` cumulative fields with `PM_SEM_INSTANT` semantics, so `:rate` suffixes in `docker-fast.metrics` let `zabbix-agent2-plugin-pcp` compute per-second rates cleanly. `docker.memory_stats.stats.dirty` reports KiB (`* 1024` to bytes). On **cgroup v2** (tested on Docker `29.10.2`, API `1.57`), `memory_stats.usage`, `memory_stats.limit`, and `cpu_stats.cpu_usage.total_usage` update normally for running containers, whereas `memory_stats.stats.rss` and `memory_stats.stats.cache` **always report `0`** — do not use `rss` or `cache` in calculations or triggers (retained only for cgroup v1 compatibility). For stopped containers (`docker.running = 0`), `pmdadocker` reports `0` or omits metrics: JS preprocessing returns `0` without throwing exceptions; for running containers without a memory limit (`limit = 0` or `limit > 2^62`) or with absent memory metrics, `docker.memory_stats.usage.pct` discards the sample cleanly (`MATCHES_REGEX` + `DISCARD_VALUE`) with zero item errors.
- **Limits of the PMDA** (PCP 6.3.8 to 7.2.4): it keeps only 32 bits of the numbers of Docker. The CPU time of a container starts again from 0 every 4.3 seconds of use, so the CPU values are too low or wrong; memory values are wrong above 4 GiB, so the memory alerts can be false for a container without a limit or with a limit above 4 GiB. CPU throttling is always 0 (misspelled field). It gives 2 for a paused container and 4 for a restarting one; the template turns both into 1.

## Zabbix Guidelines Compliance

| Directive | Status |
| --- | --- |
| Export version `7.0`, valid 7.0 / 7.4 / 8.0 | **OK** (`tools/run_checks.sh`) |
| Deterministic RFC 4122 UUIDv4 & generator | **OK** (`tools/generate_template.py --check`) |
| Master + dependent items (`0` forks/s) | **OK** (`pcp.fetch[docker-fast]`, `pcp.fetch[docker-slow]`) |
| Complete macros, descriptions, `opdata`, tags | **OK** (`tools/validate_template.py`) |
| Zero lab-specific data | **OK** (verified by `grep` in `run_checks.sh`) |
| 3-tier retention (`60d` history, `1095d` trends) | **OK** (`{$DOCKER.HISTORY.*}`, `{$DOCKER.TRENDS}`) |

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$DOCKER.FAST.INTERVAL}` | `1s` | Polling interval for fast (`1s`) Docker metrics |
| `{$DOCKER.SLOW.INTERVAL}` | `30s` | Polling interval for slow (`30s`) daemon & memory stats |
| `{$DOCKER.LLD.HEARTBEAT}` | `1h` | Heartbeat for discovery and static daemon/name metadata |
| `{$DOCKER.LLD.LIFETIME}` | `1d` | Time before the items of a removed container are deleted with their history. They are disabled at once, but use 38 to 50 KiB of the configuration cache of the server for each removed container until then (measured) |
| `{$DOCKER.NAME.NOT_MATCHES}` | `^$` | Container names to ignore. The default ignores nothing; never leave it empty, an empty regex matches every name |
| `{$DOCKER.HISTORY.FAST}` / `{$DOCKER.HISTORY.SLOW}` | `60d` | History retention |
| `{$DOCKER.TRENDS}` | `1095d` | Trends retention period |
| `{$DOCKER.NODATA.TIME}` / `{$DOCKER.SLOW.NODATA.TIME}` | `30s` / `90s` | Stalled collector / PMDA absent detection windows |
| `{$DOCKER.FROZEN.TIME}` | `5m` | Time without any moving counter before Docker is said not to answer. Raise it above 100 containers |
| `{$DOCKER.STOPPED.TIME}` | `30s` | Grace duration before stopped/paused alert |
| `{$DOCKER.RESTART.WINDOW}` | `5m` | Window for detecting container restarts |
| `{$DOCKER.MEM.WARN}` / `{$DOCKER.MEM.CRIT}` | `80` / `90` | Container memory usage thresholds (% of cgroup limit) |
| `{$DOCKER.CPU.WARN}` | `90` | Container host CPU share warning threshold (%) |
| `{$DOCKER.CONTAINER.FILTER.MATCHES}` / `NOT_MATCHES` | `.*` / `^$` | Regex filters on `{#PCP.INST}` |

## Deployment & Validation

1. Install the PCP `docker` PMDA as daemon (`pipe`): `cd /var/lib/pcp/pmdas/docker && sudo ./Install </dev/null`.
2. Copy `files/docker-fast.metrics` and `files/docker-slow.metrics` into `/etc/zabbix/pcp-profiles/`.
3. Ensure `zabbix-agent2-plugin-pcp` is configured and import `template_docker_pcp_agent2.yaml` (passive checks) or `template_docker_pcp_agent2_active.yaml` (active checks, for hosts behind NAT/VPN where port `10050/tcp` is unreachable from Zabbix server; requires `ServerActive=` and `Hostname=` in `zabbix_agent2.conf`).

```bash
python3 -B tools/generate_template.py --all --check
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

## Additional macros

Template macros not documented elsewhere in this file:

| Macro | Default | Description |
| --- | --- | --- |
| `{$DOCKER.CONTAINER.FILTER.NOT_MATCHES}` | `^$` | Regex of container instance IDs to exclude. |

