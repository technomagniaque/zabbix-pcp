# Linux Kernel and Hardware Telemetry by Zabbix agent

Production Zabbix template (export `7.0`, compatible with Zabbix **7.0**, **7.4** and **8.0**) for monitoring Linux kernel subsystems (VM paging/swap, TCP/UDP SNMP, softnet queues, entropy pool, file handles, CPU scaling frequency), systemd unit health, and CPU/NVMe hwmon temperatures via a lightweight POSIX `sh` + `awk` collector.

## Highlights

- **No extra background daemon**: relies solely on a single POSIX `sh` + `awk` script (`files/linux-telemetry.sh`) invoked through two Zabbix `UserParameter` master items (`linux.telemetry[fast]` and `linux.telemetry[slow]`) — safe for hypervisors, NAS appliances, VMs and containers.
- **Fast / slow split**: `1s` polling for fast-changing kernel counters (`vmstat`, `snmp`, `softnet_stat`, entropy, `file-nr`, `cpufreq`) and `30s` polling with `DISCARD_UNCHANGED_HEARTBEAT` (`{$LKH.HEARTBEAT}=1m`) for systemd unit counts and hwmon temperatures.
- **Graceful optional hardware sensors**: CPU (`coretemp`, `k10temp`, `zenpower`, `acpitz`) and NVMe hwmon items use `JSONPATH` with `error_handler: DISCARD_VALUE` so virtual machines and containers without hardware sensors never generate unsupported items.
- **Clean trigger dependencies**: `nodata` availability triggers on both master items suppress downstream performance and temperature alerts when the agent or collector is unreachable; warning temperature triggers depend on their corresponding critical triggers.
- **Macro-driven configuration**: intervals, history (`60d`), trends (`1095d`), heartbeat (`1m`), `nodata` windows, and alert thresholds are all controlled via `{$LKH.*}` macros.

## Quick start

```bash
sudo install -m 0755 -o root -g root files/linux-telemetry.sh /usr/local/bin/linux-telemetry.sh
# For Zabbix agent 2:
sudo install -m 0644 -o root -g root files/20-linux-telemetry.conf /etc/zabbix/zabbix_agent2.d/20-linux-telemetry.conf
sudo systemctl restart zabbix-agent2
# Or for Zabbix agent (gen 1), copy to /etc/zabbix/zabbix_agentd.d/ and restart zabbix-agent.
```

Verify locally before linking the template:

```bash
zabbix_agent2 -t 'linux.telemetry[fast]'
zabbix_agent2 -t 'linux.telemetry[slow]'
```

Then import `template_linux_kernel_hw_zabbix_agent.yaml` (passive checks) or `template_linux_kernel_hw_zabbix_agent_active.yaml` (active checks, for hosts behind NAT/VPN where port `10050/tcp` is unreachable from Zabbix server; requires `ServerActive=` and `Hostname=` in `zabbix_agent2.conf` / `zabbix_agentd.conf`) in Zabbix (*Data collection -> Templates -> Import*) and link it to your Linux hosts.

## Key Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$LKH.INTERVAL.FAST}` | `1s` | Polling interval for `linux.telemetry[fast]` |
| `{$LKH.INTERVAL.SLOW}` | `30s` | Polling interval for `linux.telemetry[slow]` |
| `{$LKH.HISTORY.FAST}` | `60d` | History retention for fast (1s) items |
| `{$LKH.HISTORY.SLOW}` | `60d` | History retention for slow (30s) items |
| `{$LKH.TRENDS}` | `1095d` | Trends retention period |
| `{$LKH.HEARTBEAT}` | `1m` | Discard-unchanged heartbeat for slow items |
| `{$LKH.NODATA.FAST}` | `30s` | No-data window for fast master item (`HIGH`) |
| `{$LKH.NODATA.SLOW}` | `3m` | No-data window for slow master item (`WARNING`) |
| `{$LKH.CPU.TEMP.MAX.WARN}` | `80` | Warning CPU hwmon temperature threshold (°C, 3m) |
| `{$LKH.CPU.TEMP.MAX.CRIT}` | `92` | High CPU hwmon temperature threshold (°C, 3m) |
| `{$LKH.NVME.TEMP.MAX.WARN}` | `65` | Warning NVMe hwmon temperature threshold (°C, 3m) |
| `{$LKH.NVME.TEMP.MAX.CRIT}` | `75` | High NVMe hwmon temperature threshold (°C, 3m) |
| `{$LKH.SOFTNET.DROPS.MAX.WARN}` | `0` | Warning softnet packet drops threshold (pkt/s, 1m) |

## Validation

```bash
python3 -B tools/generate_template.py --all && bash tools/run_checks.sh --static-only
# With php-cli installed (full Zabbix 7.0 / 7.4 / 8.0 import validation):
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

## License

MIT — see [`LICENSE`](LICENSE).
