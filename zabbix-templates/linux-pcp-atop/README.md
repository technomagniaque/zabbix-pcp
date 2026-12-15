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
