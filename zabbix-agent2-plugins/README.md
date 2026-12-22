# Native Go External Plugins for Zabbix Agent 2 (8.0)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Persistent native Go external plugins for **Zabbix Agent 2** (`8.0+`, plugin protocol `6.4.0`), built with the official Zabbix Go SDK (`golang.zabbix.com/sdk`). Designed for zero-fork 1-second telemetry on Linux hosts without installing compilers or `-dev` packages on production servers.

## 1. `zabbix-agent2-plugin-linux-telemetry` (`linux-telemetry/`)

- **Build**: Pure static Go (`CGO_ENABLED=0`, ~4.5 MB, zero dynamic library dependencies).
- **Exposed keys**:
  - `linux.telemetry[fast|slow]` — Linux kernel (`/proc/vmstat`, `/proc/net/snmp`, `/proc/net/softnet_stat`, `/sys/devices/system/cpu/cpufreq`), systemd unit counts, and optional `hwmon` CPU/NVMe max temperatures (omitted from JSON when no hardware sensor is present). Compatible with `Linux Kernel and Hardware Telemetry by Zabbix agent`.
  - `nas.telemetry[fast|slow]` — ZFS ARC/L2ARC/pool I/O stats, RDMA link state, NFS-RDMA/SMB/WebUI connections, and service status configured via `/etc/default/zabbix-telemetry`. Compatible with `Linux ZFS Storage and File Services by Zabbix agent`.
- **CLI self-test**:
  ```bash
  zabbix-agent2-plugin-linux-telemetry --test linux.fast
  zabbix-agent2-plugin-linux-telemetry --test linux.slow
  ```

## 2. `zabbix-agent2-plugin-pcp` (`pcp/`)

- **Build**: Go + CGo dynamically linked against `libpcp.so.3` (~4.5 MB), persistent local Unix socket (`local:`) connection to `pmcd` with thread affinity (`runtime.LockOSThread()`).
- **Universal (any current or future PCP PMDA without recompilation)**:
  - `pcp.fetch[<profile_or_metrics_or_prefix.>]` — Single atomic `pmFetchHighRes()` call, automatic per-second rate conversion for `PM_SEM_COUNTER` metrics (`:raw` suffix for raw counter values), hot-reload of `/etc/zabbix/pcp-profiles/*.metrics`, and automatic PMNS cache invalidation on `PMCD_ADD_AGENT` / `PMCD_NAMES_CHANGE`.
  - `pcp.get[<metric>,<instance>,<mode>]` — Single-metric query.
  - `pcp.discovery[<metric_or_prefix.>]` — Zabbix LLD returning `[{#PCP.INST}, {#PCP.INST_ID}, {#PCP.METRIC}]`.
  - `pcp.pmda.list` — Zabbix LLD returning all active PMDAs `[{#PMDA.NAME}, {#PMDA.STATUS}]`.
- **Compatible templates**: `Linux ZFS and Storage PCP Telemetry by Zabbix agent 2`, `Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2`.

### PCP plugin: behaviour and configuration

| Option (`Plugins.PCP.*`) | Default | Meaning |
|---|---|---|
| `Host` | `local:` | PCP host specification passed to `pmNewContext` (`local:` = Unix socket) |
| `DerivedPath` | *(empty)* | Extra derived-metrics file; `/etc/pcp/derived` is loaded by libpcp itself |
| `ProfilesDir` | `/etc/zabbix/pcp-profiles` | Directory of `<name>.metrics` profiles (re-read when mtime or size changes, no restart) |
| `Timeout` | `5` (1-30 s) | Longest wait for one answer. When `pmcd` is frozen, `pcp.fetch` returns `pmcd_ok=0` and the other keys return an error after this delay. Restart the agent after changing it |

- **Profiles**: one metric per line, `#` starts a comment, optional `:raw` / `:rate` suffix, a trailing `.` expands a whole PMNS subtree. A profile name is limited to `[A-Za-z0-9_-]`.
- **Reconnection**: one persistent `pmcd` context. If `pmcd` is restarted or the socket breaks, the plugin reconnects and retries once within the same call; instance caches and rate baselines are reset. While `pmcd` is unreachable, `pcp.fetch` returns `{"pmcd_ok":0,"pmcd_error":"..."}` (valid JSON, no metrics) and `pcp.get` / `pcp.discovery` return an error.
- **Missing values**: a metric or instance that `pmcd` does not report is simply absent from the JSON, never replaced by a made-up value. Counter rates are `0` only for a first sample without baseline, a zero time step, or a counter reset.
- **Concurrency**: all calls are serialised on a single libpcp context, which is pinned to one OS thread.
- **CLI self-test** (no Zabbix needed): `zabbix-agent2-plugin-pcp --test fetch:kernel.all.load`, `--test get:kernel.all.load,1 minute`, `--test discovery:disk.dev.read`, `--test pmdas`.

## Build and Test

Build only in a build container (Debian 13 image with Go `>= 1.22` and `libpcp3-dev`), never on a production host.

```bash
go -C linux-telemetry test -v ./...
go -C pcp vet ./... && go -C pcp test -race ./...   # needs libpcp3-dev (CGo)
RUN_TESTS=1 ./build.sh                               # vet + tests + build
```

`pcp/pure.go` holds everything that does not need libpcp (profile parsing, parameter checks, rates, JSON); it is covered by `pcp/pure_test.go`.

Compiled binaries are placed in `bin/` (git-ignored). Deploy only the binaries and `.conf` files to `/usr/local/libexec/zabbix-agent2-plugins/` and `/etc/zabbix/zabbix_agent2.d/plugins.d/`.
