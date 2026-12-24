# Linux Kernel and Hardware Telemetry by Zabbix agent, extended alerts

Zabbix template (export `7.0`) that watches the Linux kernel, systemd and the hardware, and tells you when something goes wrong.
It is the [standard template](../../zabbix-templates/linux-kernel-hw/) with the same items and keys and **34 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## What it warns about

- **Memory**: processes killed by the kernel, NUMA node full, memory stalls, full swap, continuous swapping.
- **Storage and kernel**: tasks blocked or hung on a disk or network file system, kernel oops, lockup or warning.
- **Services**: several units failed together, restart loops, units that went missing.
- **Hardware**: machine checks, ECC memory, PCIe errors, NVMe drive that disappears, heat.
- **Network**: connection tracking table, TCP retransmissions, lost UDP datagrams, packet processing out of time.
- **Collection**: missing or irregular data.

## Requirements

- Zabbix server 7.0 or later, Zabbix agent or agent 2 (6.0 or later) on a Linux host.
- Added items use the native keys `vfs.file.contents`, `vfs.file.regexp` and `vfs.dir.get`. They read `/proc` and `/sys` as the agent's
  own user; nothing runs as root. If the agent uses `AllowKey` / `DenyKey`, allow them.
- A host without the hardware or the kernel feature (no swap, no ECC, no NUMA, no PSI, no connection tracking) simply has no value.

## Installation

```bash
sudo install -m 0755 -o root -g root files/linux-telemetry.sh /usr/local/bin/linux-telemetry.sh
# Zabbix agent 2 (for the first generation agent, use /etc/zabbix/zabbix_agentd.d/ and restart zabbix-agent)
sudo install -m 0644 -o root -g root files/20-linux-telemetry.conf /etc/zabbix/zabbix_agent2.d/20-linux-telemetry.conf
sudo systemctl restart zabbix-agent2
zabbix_agent2 -t 'linux.telemetry[slow]'
```

Then import **one** of these files and link the template to the host:

| File | Use |
|---|---|
| `template_linux_kernel_hw_zabbix_agent.yaml` | Passive checks: the server connects to the agent on port 10050 |
| `template_linux_kernel_hw_zabbix_agent_active.yaml` | Active checks: the agent connects to the server (`ServerActive=` and `Hostname=` required) |

A collector of the standard version, or the Go plugin, still works: only the restart loop alerts then stay silent, and an
*Information* alert says so.

## In a container

A container (LXC, Docker) shows the memory kills, NUMA nodes and hardware counters of **its host**. Use this version on the host and the
standard version in the container; otherwise the same problem raises an alert on both.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$LKH.INTERVAL.HW}` | `1m` | Polling interval for hardware error counters (MCE, EDAC, PCIe AER, thermal events). |
| `{$LKH.EVENT.WINDOW}` | `1h` | How long an alert on an error counter stays open after the last increase. |
| `{$LKH.NODATA.NATIVE}` | `10m` | Window without data from the native /proc and /sys items before raising a WARNING trigger. |
| `{$LKH.GAPS.MIN.COUNT}` | `150` | Minimum number of fast samples expected in 5m (300 at a 1s interval). Lower it if {$LKH.INTERVAL.FAST} is longer. |
| `{$LKH.SWAP.USED.MAX}` | `80` | Average threshold (%) for used swap space over 10m. |
| `{$LKH.SWAP.THRASH.MIN}` | `500` | Average threshold (pages/s) that both swap-in and swap-out must exceed over 10m. |
| `{$LKH.PSI.MEM.MAX.AVG}` | `10` | Average threshold (% of time) during which all tasks were stalled on memory (PSI full avg300). |
| `{$LKH.PSI.MEM.MAX.HIGH}` | `40` | High threshold (% of time) during which all tasks were stalled on memory (PSI full avg300). |
| `{$LKH.NUMA.AVAIL.MIN.WARN}` | `2` | Warning threshold (%) for allocatable memory of a NUMA node over 10m. Accepts the node number as context. |
| `{$LKH.NUMA.AVAIL.MIN.HIGH}` | `1` | High threshold (%) for allocatable memory of a NUMA node over 2m. Accepts the node number as context. |
| `{$LKH.TASKS.BLOCKED.MAX}` | `10` | Average threshold for tasks permanently blocked in uninterruptible I/O wait over 10m. |
| `{$LKH.THROTTLE.MAX.WARN}` | `1000` | Warning threshold for CPU thermal event interrupts in 10m. |
| `{$LKH.CE.MAX.WARN}` | `10` | Warning threshold for corrected memory or machine check errors within {$LKH.EVENT.WINDOW}. |
| `{$LKH.AER.COR.MAX.WARN}` | `100` | Warning threshold for corrected PCIe errors of a root port within {$LKH.EVENT.WINDOW}. Accepts the port address as context. |
| `{$LKH.SENSOR.TEMP.MAX}` | `90` | Average threshold (°C) for sensors other than CPU and NVMe over 10m. Accepts the sensor ID as context. |
| `{$LKH.SENSOR.TEMP.MAX:regex:"^(spd5118|jc42)_"}` | `85` | Average threshold (°C) for memory module sensors, whose usual operating limit is 85°C. |
| `{$LKH.NVME.NODATA}` | `10m` | Window without a reading of a discovered NVMe sensor before raising an AVERAGE trigger. |
| `{$LKH.RESTARTS.NODATA}` | `1h` | Window without the restart counter before reporting that the collector is too old (INFO). |
| `{$LKH.RETRANS.MAX.WARN}` | `5` | Warning threshold (% of sent segments) for TCP retransmissions over 15m. |
| `{$LKH.RETRANS.MIN.SEGS}` | `50` | Minimum sent segments/s for the TCP retransmission ratio to be meaningful. |
| `{$LKH.UDP.RCVBUF.MAX.WARN}` | `10` | Warning threshold (errors/s) for UDP receive buffer overflows over 10m. |
| `{$LKH.SOFTNET.SQUEEZE.MAX.WARN}` | `10` | Warning threshold (/s) for softnet time squeeze events over 10m. |
| `{$LKH.CONNTRACK.MAX.WARN}` | `75` | Warning threshold (%) for the connection tracking table over 5m. |
| `{$LKH.CONNTRACK.MAX.HIGH}` | `90` | High threshold (%) for the connection tracking table over 2m. |
| `{$LKH.ENTROPY.MIN.WARN}` | `100` | Warning threshold (bits) for available kernel entropy over 5m. |
| `{$LKH.UNITS.FAILED.MAX}` | `5` | High threshold for the number of failed systemd units over 5m. |
| `{$LKH.UNITS.DROP.MAX}` | `10` | Warning threshold (%) for the drop of active systemd units over 30m, compared with the previous day. |
| `{$LKH.RESTARTS.MAX.AVG}` | `5` | Average threshold for automatic service restarts in 15m. |
| `{$LKH.RESTARTS.MAX.HIGH}` | `60` | High threshold for automatic service restarts in 1h. |

Keep every `{$LKH.*NODATA*}` window at least twice as long as `{$LKH.HEARTBEAT}`: unchanged values are only stored once per
heartbeat, so a shorter window raises false "no data" alerts.

To change a threshold for one object only, add its name as context, for example `{$LKH.NUMA.AVAIL.MIN.WARN:"0"}` for a node that a
large virtual machine fills on purpose, or `{$LKH.SENSOR.TEMP.MAX:"amdgpu_0_junction"}` for a GPU that runs hot.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers).

## License

MIT — see [`LICENSE`](LICENSE).
