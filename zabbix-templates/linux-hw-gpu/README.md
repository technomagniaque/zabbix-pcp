# Linux Workstation Hardware and AMD GPU by Zabbix agent

Production Zabbix template (export `7.0`, compatible with Zabbix **7.0**, **7.4** and **8.0**) for monitoring Linux hardware, AMD GPUs (DRM/ROCm/`amdgpu`), per-core CPU frequencies & temperatures, NVMe drives, extra hwmon thermal sensors, physical NIC error counters, RDMA/InfiniBand ports, kernel VM/SNMP stats and systemd/libvirt health — with **0 subprocesses spawned per second**.

## Highlights

- **Zero forks per second**: `files/linux-hw-gpu-exporter` reads sysfs, hwmon and procfs directly in pure Python at `1s` intervals (no `cat`, `awk`, or `ethtool` forks) and writes an atomic JSON file read natively by Zabbix agent / agent 2 via `vfs.file.contents` and `vfs.file.time`.
- **100 % LLD-driven & hardware-agnostic**: automatically discovers AMD GPUs, any number of CPU cores, NVMe drives, extra hwmon thermal sensors (NICs, chipsets), physical NICs and RDMA ports without hardcoding device names.
- **Macro-controlled retention**: `{$LHW.HISTORY.FAST}=60d`, `{$LHW.HISTORY.SLOW}=60d`, `{$LHW.TRENDS}=1095d`.
- **Visible collector health**: file freshness (`fuzzytime`), loop sequence stall (`lhw.exporter.seq`), poll duration (`lhw.exporter.poll_ms`).

## Quick start

```bash
sudo bash files/install.sh
```

Import `template_linux_hw_gpu_zabbix_agent.yaml` in Zabbix and link it to the host. Use `{$LHW.RDMA.FILTER.NOT_MATCHES}` to exclude unplugged RDMA ports if needed.

The service runs as `zabbix`, the usual user of the Zabbix agent, so that `systemctl` answers it. If your agent has another user, change
`User=` in `files/linux-hw-gpu-exporter.service` before the installation: otherwise failed systemd units are never counted.

## Validation

```bash
bash tools/run_checks.sh
```

## Additional macros

Template macros not documented elsewhere in this file:

| Macro | Default | Description |
| --- | --- | --- |
| `{$LHW.COLLECTOR.TIME}` | `2m` | Time without data from the collector while the agent answers. At least 4 times {$LHW.INTERVAL.SLOW}. |
| `{$LHW.CPU.TEMP.MAX.CRIT}` | `92` | High threshold (°C) for CPU package temperature. |
| `{$LHW.CPU.TEMP.MAX.WARN}` | `80` | Warning threshold (°C) for CPU package temperature. |
| `{$LHW.EXPORTER.FILE}` | `/run/linux-hw-gpu-exporter/state.json` | Path to the atomic JSON file written by linux-hw-gpu-exporter. |
| `{$LHW.FILE.MAX_AGE}` | `15` | Maximum age (seconds) of the exporter JSON file before raising a stale-file alert. |
| `{$LHW.GPU.TEMP.MAX.CRIT}` | `98` | High threshold (°C) for AMD GPU junction temperature. |
| `{$LHW.GPU.TEMP.MAX.WARN}` | `85` | Warning threshold (°C) for AMD GPU junction temperature. |
| `{$LHW.HEARTBEAT}` | `1m` | Discard-unchanged heartbeat for slow sensor and state items. |
| `{$LHW.HISTORY.FAST}` | `60d` | History retention period for fast (1s) items. |
| `{$LHW.HISTORY.SLOW}` | `60d` | History retention period for slow (30s) sensor and state items. |
| `{$LHW.INTERVAL.FAST}` | `1s` | Polling interval for fast hardware, GPU, CPU frequency, VM and NIC metrics. |
| `{$LHW.INTERVAL.SLOW}` | `30s` | Polling interval for exporter file freshness checks. |
| `{$LHW.LLD.HEARTBEAT}` | `1h` | Discard-unchanged heartbeat for discovery rules. |
| `{$LHW.NIC.FILTER.MATCHES}` | `.*` | Regex of physical NIC names to include in discovery. |
| `{$LHW.NIC.FILTER.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Regex of physical NIC names to exclude. |
| `{$LHW.NODATA.TIME}` | `30s` | Shortest time without sequence increments before alerting, counted from 1m after the start of the collector. |
| `{$LHW.NVME.TEMP.MAX.CRIT}` | `75` | High threshold (°C) for NVMe composite temperature. |
| `{$LHW.NVME.TEMP.MAX.WARN}` | `65` | Warning threshold (°C) for NVMe composite temperature. |
| `{$LHW.RDMA.FILTER.MATCHES}` | `.*` | Regex of RDMA/InfiniBand device:port names to include. |
| `{$LHW.THERMAL.MAX.CRIT}` | `95` | High threshold (°C) for extra hwmon thermal sensors. |
| `{$LHW.THERMAL.MAX.WARN}` | `85` | Warning threshold (°C) for extra hwmon thermal sensors (NIC/chipset). |
| `{$LHW.TRENDS}` | `1095d` | Trends retention period (default 3 years). |

## License

MIT — see [`LICENSE`](LICENSE).
