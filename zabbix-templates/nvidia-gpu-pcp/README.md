# NVIDIA GPU by PCP nvidia-smi PMDA and Zabbix agent 2

Production-ready Zabbix template (**7.0 / 7.4 / 8.0**) for monitoring any NVIDIA GPU through the persistent Python `nvidiasmi` PCP PMDA and the native Go Zabbix Agent 2 PCP plugin (`zabbix-agent2-plugin-pcp`).

- Author: technomagniaque (`MIT` license)
- Export format: `7.0` (`template_nvidia_gpu_pcp_agent2.yaml` passive checks, `template_nvidia_gpu_pcp_agent2_active.yaml` active checks)
- Version française : [README.fr.md](README.fr.md)

## Why `nvidiasmi` PMDA instead of official NVML plugins?

| Aspect | Official *Nvidia by Zabbix agent 2* | PCP built-in `nvidia` PMDA | **`nvidiasmi` Python PMDA + `pcp` plugin** |
| --- | --- | --- | --- |
| Compilation | Go plugin + NVML headers/CGo | C DSO + NVML headers | **None (pure Python + `nvidia-smi`)** |
| Process model | Persistent Agent 2 plugin | Persistent PMDA | **1 persistent `nvidia-smi --loop-ms=1000` (0 forks/s)** |
| Driver compatibility | Coupled to NVML API version | Limited basic fields | **Probes `--help-query-gpu` at startup; omits `[N/A]` cleanly** |
| Covered metrics | NVML subset | Basic load/temp/mem/power | **Temps (GPU+mem), clocks+max, power limits, PCIe gen/width, throttle reasons, ECC, compute procs** |

## Features

- **1s fast profile** (`nvidiasmi-fast.metrics`): collector health, GPU/memory/encoder/decoder utilization, VRAM used/free/total and computed %, GPU/memory/tlimit temperatures, fan speed, power draw, graphics/SM/memory/video clocks, P-state, PCIe link gen/width, and clock throttling reason flags.
- **30s slow profile** (`nvidiasmi-slow.metrics`): driver version, VBIOS, PCI bus ID, power limits (`effective_limit` falls back to `enforced.power.limit` on laptop GPUs), max clocks, PCIe max capabilities, ECC mode and corrected/uncorrected volatile/aggregate counters, persistence mode, and active compute process count.
- **Per-GPU LLD**: discovers index, immutable UUID, and model name from the fast snapshot (`0` extra polls, empty cleanly when no GPU is present).
- **Triggers**: `pmcd` down, collector down/stale/restarted, GPU disappeared, core/memory temperature warning & critical, HW/SW thermal throttling, HW power brake/slowdown, sustained SW power cap (INFO), VRAM warning & critical, and ECC uncorrected (`DISASTER`) / corrected burst.
- **3-tier retention**: `60d` history (`{$NVGPU.HISTORY.FAST}`, `{$NVGPU.HISTORY.SLOW}`) and `1095d` trends (`{$NVGPU.TRENDS}`).

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$NVGPU.FAST.INTERVAL}` | `1s` | Polling interval for fast GPU metrics |
| `{$NVGPU.SLOW.INTERVAL}` | `30s` | Polling interval for slow GPU metrics |
| `{$NVGPU.LLD.HEARTBEAT}` | `1h` | Heartbeat for GPU discovery and static metadata |
| `{$NVGPU.LLD.LIFETIME}` | `7d` | Retention for lost discovered GPUs |
| `{$NVGPU.HISTORY.FAST}` | `60d` | History retention for fast (1s) metrics |
| `{$NVGPU.HISTORY.SLOW}` | `60d` | History retention for slow (30s) metrics |
| `{$NVGPU.TRENDS}` | `1095d` | Trends retention period |
| `{$NVGPU.NODATA.TIME}` | `30s` | Window before alerting on stalled collector or missing GPU |
| `{$NVGPU.COLLECTOR.MAX_AGE}` | `15` | Maximum sample age (seconds) |
| `{$NVGPU.TEMP.WARN}` / `{$NVGPU.TEMP.CRIT}` | `80` / `90` | Core temperature thresholds (°C) |
| `{$NVGPU.MEM_TEMP.WARN}` / `{$NVGPU.MEM_TEMP.CRIT}` | `90` / `100` | Memory temperature thresholds (°C) |
| `{$NVGPU.VRAM.WARN}` / `{$NVGPU.VRAM.CRIT}` | `90` / `98` | VRAM usage thresholds (%) |
| `{$NVGPU.ECC.CORR.WARN}` | `5` | Corrected volatile ECC error burst threshold |

## Deployment & Validation

1. Install `pcp-pmdas/nvidiasmi` into `/var/lib/pcp/pmdas/nvidiasmi/` and run `./Install`.
2. Copy `files/nvidiasmi-fast.metrics` and `files/nvidiasmi-slow.metrics` to `/etc/zabbix/pcp-profiles/`.
3. Ensure `zabbix-agent2-plugin-pcp` is configured and import `template_nvidia_gpu_pcp_agent2.yaml` (passive checks) or `template_nvidia_gpu_pcp_agent2_active.yaml` (active checks, for hosts behind NAT/VPN where port `10050/tcp` is unreachable from Zabbix server; requires `ServerActive=` and `Hostname=` in `zabbix_agent2.conf`).

```bash
python3 -B tools/generate_template.py --all --check
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```
