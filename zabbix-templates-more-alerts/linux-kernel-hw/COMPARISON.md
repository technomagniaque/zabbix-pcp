# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/linux-kernel-hw/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes | the same, with three [corrections](#changed-alerts-and-rules) |
| Added alerts | — | 34 (25 on the host, 9 on discovered hardware) |
| Added items | — | 12, plus 1 per NUMA node, 2 per ECC controller, 3 per PCIe root port |
| Changes on the monitored host | — | none, except the collector script for the restart loop alerts |
| Suits | hosts already covered by other templates, containers | physical servers, hypervisors, NAS, important virtual machines |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

## Added alerts

The threshold column gives the default value of each macro. "Seen in production" means that a real outage of this kind happened
without an alert on hosts that used the standard version; other alerts cover failures the template can measure but that were not observed.

### Memory

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Memory: A process was killed because memory ran out | HIGH | 1 kill, stays open 1h | A service or a virtual machine is gone | **Seen in production**: the kernel killed a storage virtual machine |
| NUMA node {#NODE}: Almost no memory left (<{$LKH.NUMA.AVAIL.MIN.HIGH:"{#NODE}"}% for 2m) | HIGH | 1% for 2m | A program bound to the node triggers a kill even if other nodes are free | **Seen in production**: same incident, the host still had free cache and swap. A very fast rise can kill before 2m |
| NUMA node {#NODE}: Little memory left (<{$LKH.NUMA.AVAIL.MIN.WARN:"{#NODE}"}% for 10m) | WARNING | 2% for 10m | Time to move a program | Same incident, if the rise is slow. A node filled on purpose by a virtual machine measured 3.5% |
| Memory: The host is stalled waiting for memory (>{$LKH.PSI.MEM.MAX.HIGH}%) | HIGH | 40% of 5m | The host is about to stop answering | Host frozen by memory pressure |
| Memory: Tasks are stalled waiting for memory (>{$LKH.PSI.MEM.MAX.AVG}%) | AVERAGE | 10% of 5m | Services slow down before a kill | Same, earlier |
| Memory: Swap space is almost full (>{$LKH.SWAP.USED.MAX}% for 10m) | AVERAGE | 80% for 10m | The next peak ends with a kill | Slow memory leak |
| Memory: Continuous swapping in both directions (>{$LKH.SWAP.THRASH.MIN} pages/s for 10m) | AVERAGE | 500 pages/s each way for 10m | Active programs no longer fit in memory. Hourly averages measured on six hosts stay below 10 in and 300 out | Host slowed down by swap |

### Storage and kernel

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Kernel: Serious kernel error since boot (oops, lockup or bad memory page) | HIGH | 1 flag | The kernel runs but can no longer be trusted | Driver crash that leaves the host half working |
| Kernel: Many tasks are blocked waiting for storage (>{$LKH.TASKS.BLOCKED.MAX} for 10m) | AVERAGE | 10 tasks for 10m | Disk or network file system that no longer answers | Network storage lost after its server stopped |
| Kernel: A task is hung | AVERAGE | 1 task, stays open 1h | Same cause, seen by the kernel itself | Same |
| Kernel: Kernel warning since boot | WARNING | 1 flag | Often a known driver bug | Driver problem before a crash |
| Kernel: Entropy is low (<{$LKH.ENTROPY.MIN.WARN} bits for 5m) | WARNING | 100 bits for 5m | TLS and SSH may block on kernels older than 5.18 | Slow start of services on an old virtual machine |

### Services

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Systemd: A service has been restarting in a loop (>={$LKH.RESTARTS.MAX.HIGH} times in 1h) | HIGH | 60 in 1h | The service is down although systemd never reports it as failed | **Seen in production**: more than 10,000 restarts of one service; a monitoring server restarting every 11 seconds |
| Systemd: A service keeps restarting (>={$LKH.RESTARTS.MAX.AVG} times in 15m) | AVERAGE | 5 in 15m | Same, after a few minutes | Same |
| Systemd: Many failed units (>={$LKH.UNITS.FAILED.MAX} for 5m) | HIGH | 5 units for 5m | Points to a common cause. The highest number measured in normal use was 2 | Full disk, lost network, broken update |
| Systemd: Units are missing (active units down by more than {$LKH.UNITS.DROP.MAX}%) | WARNING | 10% below the previous day for 30m | An expected service that is stopped is not "failed" | Group of services that did not start after a boot. One missing service is too small to be seen: use the *Systemd by Zabbix agent 2* template for that |

### Hardware

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Hardware: Machine check exception (uncorrected hardware error) | HIGH | 1, stays open 1h | Faulty CPU, memory or bus | Hardware failure |
| ECC {#MC}: Uncorrected memory error | HIGH | 1, stays open 1h | Data may be corrupted | Failing memory module |
| PCIe {#AER.PORT}: Fatal bus error | HIGH | 1, stays open 1h | A disk controller or network card may be gone | Card lost from the bus |
| PCIe {#AER.PORT}: Uncorrected bus error | AVERAGE | 1, stays open 1h | Transfer lost | Card with a poor contact |
| NVMe: {#TEMP.CHIP} {#TEMP.LABEL} no longer answers | AVERAGE | 10m without a reading | The drive may have left the bus | NVMe drive lost while running |
| Temperature: {#TEMP.CHIP} {#TEMP.LABEL} is too hot | AVERAGE | 90°C for 10m, 85°C for memory modules | Only CPU and NVMe had a limit. A network card measured 78°C and memory modules 89°C at peak | Part without airflow |
| ECC {#MC}: Repeated corrected memory errors (>{$LKH.CE.MAX.WARN} in {$LKH.EVENT.WINDOW}) | WARNING | 10 in 1h | Announces a failing module | Same, earlier |
| Hardware: Repeated corrected hardware errors (>{$LKH.CE.MAX.WARN} in {$LKH.EVENT.WINDOW}) | WARNING | 10 in 1h | Same for CPU, cache and bus | Same, earlier |
| PCIe {#AER.PORT}: Repeated corrected bus errors (>{$LKH.AER.COR.MAX.WARN:"{#AER.PORT}"} in {$LKH.EVENT.WINDOW}) | WARNING | 100 in 1h | Poor contact, riser cable | Slow or unstable card |
| CPU: Slowed down by heat (>{$LKH.THROTTLE.MAX.WARN} thermal events in 10m) | WARNING | 1000 in 10m | The CPU protects itself by slowing down | Blocked fan, dust. This threshold is not based on measurements |

### Network

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Network: Connection tracking table is almost full (>{$LKH.CONNTRACK.MAX.HIGH}% for 2m) | HIGH | 90% for 2m | New connections are about to be refused | Host that refuses connections without any other sign |
| Network: Connection tracking table is filling up (>{$LKH.CONNTRACK.MAX.WARN}% for 5m) | WARNING | 75% for 5m | Same, earlier | Same |
| TCP: Too many retransmissions (>{$LKH.RETRANS.MAX.WARN}% of sent segments for 15m) | WARNING | 5% for 15m, above 50 segments/s | Packets are lost. About 1% was measured on the busiest host | Bad cable, saturated link |
| UDP: Datagrams lost, receive buffer too small (>{$LKH.UDP.RCVBUF.MAX.WARN}/s for 10m) | WARNING | 10/s for 10m | A program loses data without knowing it. Short peaks above 500/s were measured and are ignored | Missing sFlow, syslog or DNS data |
| Softnet: Packet processing runs out of time (>{$LKH.SOFTNET.SQUEEZE.MAX.WARN}/s for 10m) | WARNING | 10/s for 10m | Comes before packet drops. Peaks of 16 were measured, averages below 1 | Network card with a single interrupt |

### Collection itself

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Linux kernel telemetry: Fast data arrives with gaps for 10m | WARNING | under half of the samples | Short incidents are missed | Overloaded host or agent |
| Linux kernel telemetry: Native kernel items have no data | WARNING | 10m | The memory and hardware alerts would be blind | Agent that denies `vfs.file.*` |
| Linux kernel telemetry: Restart loops are not monitored (collector too old) | INFO | 1h | States what is not watched | — |

## Changed alerts and rules

| Alert or rule | Change | Why |
|---|---|---|
| Linux kernel telemetry: No fast telemetry data | `nodata()` reads `linux.fs.file_nr_alloc` instead of `linux.telemetry[fast]` | The master item keeps no history, so Zabbix 8.0 reports "item history is disabled" and **the alert never fires**. Seen in production |
| Linux kernel telemetry: No slow telemetry data | `nodata()` reads `linux.systemd.failed_units` instead of `linux.telemetry[slow]` | Same |
| Temperature sensors discovery | A sensor that disappears stays enabled until it is deleted, after 7 days | Zabbix disables a lost object at once by default, which would switch off the alert on a lost NVMe drive when it is needed |
| Systemd: Failed units detected | Depends on "Many failed units" | One failure raises one alert |

When a host moves from the standard version, its two old "No ... telemetry data" alerts stay on it: delete them by hand.

## What this template cannot see

- **Which** service failed or restarts: systemd counters are totals. *Systemd by Zabbix agent 2* gives one alert per service.
- A host that was restarted, or is down: use *Linux by Zabbix agent* and an ICMP check.
- Disk space, SMART, ZFS, file systems mounted read-only: other templates.
- Number of open files against the limit: recent systemd versions set a practically infinite limit, so a ratio means nothing.
- Major page faults: hourly averages above 700/s were measured on a healthy NAS. Memory stalls (PSI) show the real effect instead.
