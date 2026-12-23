# Linux atop-style Performance by PCP and Zabbix agent 2

Production-ready Zabbix template (**7.0 / 7.4 / 8.0**) providing `pcp-atop`-equivalent Linux telemetry over the persistent Go Zabbix Agent 2 plugin (`zabbix-agent2-plugin-pcp`, `0` forks/s).

- Author: technomagniaque (`MIT` license)
- Export format: `7.0` (`template_linux_pcp_atop_agent2.yaml` passive checks, `template_linux_pcp_atop_agent2_active.yaml` active checks)
- Version française : [README.fr.md](README.fr.md)

## Coverage

- **1s fast profile** (`files/atop-fast.metrics`):
  - **CPU & load**: derived `kernel.cpu.util.{user,nice,sys,idle,wait,intr,steal}`, `kernel.all.intr`, load 1m/5m/15m, plus per-core LLD (`pcp.discovery[kernel.percpu.cpu.user]`).
  - **Memory & swap**: total/used/free/cached/buffers/available/committed_AS/commitLimit, VM `pgpgin`/`pgpgout`, swap length/free/pagesin/pagesout.
  - **PSI pressure**: `cpu.some`, `memory.some`/`full`, `io.some`/`full` (10s & 60s averages when supported by kernel).
  - **Block disks & LVM/DM**: physical/NVMe LLD (`pcp.discovery[disk.dev.read]`) and device-mapper LLD (`pcp.discovery[disk.dm.read]`, empty with 0 errors when absent) covering IOPS, B/s, `await`/`r_await`/`w_await`, `%util`, queue length, inflight I/Os.
  - **Network interfaces**: LLD (`pcp.discovery[network.interface.in.bytes]`) covering RX/TX bps, pps, errors/s, drops/s, UP/running flags.
  - **Processes & RPC/NFS**: `proc.nprocs` and `proc.runq.*` states (`R`, `D`, `S`, `T`, `I`, `Z`), `rpc.client.*` / `rpc.server.*`, and optional `nfsclient` mount throughput LLD.
- **30s slow profile** (`files/atop-slow.metrics`): hardware counts (`ncpu`, `ndisk`, `ninterface`), uptime, NIC link speed, and **Top 5 CPU / Top 5 RAM process consumers** parsed in Zabbix JS from `proc.hog.cpu` / `proc.hog.mem` without extra LLD items or forks.

## Relationship with `linux-workstation-pcp`

This template uses distinct Zabbix item keys (`pcp.atop.*`) and separate PCP profiles (`atop-fast`, `atop-slow`), so both templates can be linked on the same host without key conflicts. To avoid collecting `workstation` metrics twice, `linux-pcp-atop` excludes `kernel.all.pswitch`, `kernel.all.sysfork`, `mem.util.dirty/writeback/slab/anonpages/shmem`, `network.tcpconn.*`, `zswap.*`, `smart.*`, and `pmcd.agent.status`. Note that `kernel.all.load`, `mem.physmem` (also in `workstation-slow`), and optional `nfsclient.bytes.{read,write}.server` overlap if both templates are linked together; maintainers can either keep `linux-pcp-atop` standalone or remove `nfsclient` from one template.

## Validation

```bash
python3 -B tools/generate_template.py --all --check
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

Use `template_linux_pcp_atop_agent2_active.yaml` (`Linux atop-style Performance by PCP and Zabbix agent 2 (active)`) for hosts behind NAT/VPN where port `10050/tcp` is unreachable from Zabbix server (requires `ServerActive=` and `Hostname=` in `zabbix_agent2.conf`).

## Macros

Complete list of the template macros (default value and description as in the export). All of them can be overridden per host or per template.

| Macro | Default | Description |
| --- | --- | --- |
| `{$ATOP.CPU.WARN}` | `90` | Warning threshold (%) for total CPU utilization over 3m. |
| `{$ATOP.DISK.AWAIT.WARN}` | `40` | Warning threshold (ms) for disk average await latency over 3m. |
| `{$ATOP.DISK.FILTER.MATCHES}` | `.*` | Regex of physical block devices to discover. |
| `{$ATOP.DISK.FILTER.NOT_MATCHES}` | `^(loop\|ram\|zram\|sr)[0-9]*$` | Regex of pseudo block devices to exclude. |
| `{$ATOP.DISK.UTIL.WARN}` | `90` | Warning threshold (%) for disk busy utilization over 3m. |
| `{$ATOP.FAST.INTERVAL}` | `1s` | Polling interval for fast atop-style telemetry. |
| `{$ATOP.HISTORY.FAST}` | `60d` | History retention for fast (1s) metrics. |
| `{$ATOP.HISTORY.SLOW}` | `60d` | History retention for slow (30s) metrics. |
| `{$ATOP.IOWAIT.WARN}` | `25` | Warning threshold (%) for CPU I/O wait over 3m. |
| `{$ATOP.LLD.HEARTBEAT}` | `1h` | Discard-unchanged heartbeat for static hardware inventory. |
| `{$ATOP.LLD.INTERVAL}` | `1m` | Low-level discovery interval for CPUs, disks, NICs, and mounts. |
| `{$ATOP.LLD.LIFETIME}` | `7d` | Retention period for lost discovered resources. |
| `{$ATOP.LOAD.PER_CPU.WARN}` | `1.5` | Warning load1 / logical CPU multiplier over 5m. |
| `{$ATOP.MEM.AVAIL.PCT.CRIT}` | `10` | Critical threshold (%) for minimum available physical memory. |
| `{$ATOP.NET.DROPS.WARN}` | `10` | Warning threshold (pkt/s) for NIC RX/TX drops. |
| `{$ATOP.NET.FILTER.MATCHES}` | `.*` | Regex of network interfaces to discover. |
| `{$ATOP.NET.FILTER.NOT_MATCHES}` | `^lo$` | Regex of network interfaces to exclude. |
| `{$ATOP.PROC.BLOCKED.WARN}` | `8` | Warning threshold for uninterruptible D-state processes. |
| `{$ATOP.PROC.ZOMBIE.WARN}` | `20` | Info threshold for zombie (defunct) processes. |
| `{$ATOP.PSI.CPU.WARN}` | `25` | Warning threshold (%) for PSI cpu.some.avg10. |
| `{$ATOP.PSI.IO.CRIT}` | `25` | Critical threshold (%) for PSI io.full.avg10. |
| `{$ATOP.PSI.MEM.CRIT}` | `10` | Critical threshold (%) for PSI memory.full.avg10. |
| `{$ATOP.SLOW.INTERVAL}` | `30s` | Polling interval for slow inventory and top consumers. |
| `{$ATOP.SWAP.OUT.WARN}` | `50` | Warning threshold (pages/s) for swap page-out activity. |
| `{$ATOP.TRENDS}` | `1095d` | Trends retention period (3 years). |

