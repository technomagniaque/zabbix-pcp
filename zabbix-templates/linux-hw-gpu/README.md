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

## Validation

```bash
bash tools/run_checks.sh
```

## License

MIT — see [`LICENSE`](LICENSE).
