# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/linux-pcp/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 13 | the same; four of them wait for a more precise added alert |
| Added alerts | — | 27 |
| Added items | — | none |
| Changes on the monitored host | — | none |
| Suits | a host watched among others, few alerts wanted | a hypervisor or server that others depend on |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

The thresholds were **not compared with the history of a real host**. They are macros: adjust them after a few days.

## Collector

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| PCP slow telemetry (30s) stopped arriving (nothing for {$PCP.NODATA.SLOW}) | WARNING | 5m | The standard version only watches the state of this service, not its data | Service active but stuck: SMART and memory are no longer watched |
| PCP fast telemetry has holes (<{$PCP.FAST.VALUES.MIN}% of the values for 15m) | AVERAGE | 94%, three times 5m in a row, closes at 96% | Most values still arrive, so "stopped arriving" never fires | Seen in production with another PCP template: about 14% of the time in 30 days, without any alert |
| PCP counters are frozen (no context switch for 5m) | AVERAGE | 0 for 5m | The service runs and values arrive, but they never change | `linux` module of pmcd that is stuck |
| PCP collector services keep restarting (>={$PCP.RESTARTS.MAX} times in 1h) | AVERAGE | 3 in 1h, closes after 30m without any | Each stop is short, and its alert closes at once | Service that restarts in a loop |

## Memory

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| Memory: Processes are killed again and again (>={$PCP.OOM.MAX} in 1h) | HIGH | 3 in 1h | The standard alert closes 30 seconds after each kill | Service killed, restarted and killed again |
| Memory: Files in memory take too much space (>{$PCP.SHMEM.MAX}% of the RAM for 10m) | AVERAGE | 50% of the RAM for 10m, closes under 45% | This memory cannot be freed, and it belongs to no process | A compilation in `/tmp` filled the memory of a hypervisor, and the kernel killed a virtual machine (seen in production) |
| Memory: The kernel hardly finds memory to free (<{$PCP.RECLAIM.MIN}% of the pages scanned for 10m) | AVERAGE | 30% of more than 1000 pages/s for 10m | Tells that memory runs out, before a process is killed | Memory leak, too many virtual machines |
| Memory: The kernel holds too much memory (>{$PCP.SLAB.UNRECLAIMABLE.MAX}% of the RAM for 1h) | WARNING | 25% of the RAM for 1h, closes under 20% | No standard alert reads this value | Leak in a kernel module |
| Memory: Page tables use too much memory (>{$PCP.PAGETABLES.MAX}% of the RAM for 30m) | WARNING | 10% of the RAM for 30m, closes under 8% | Same | Database without huge pages and with many connections |
| Memory: Writes do not reach the disk (>{$PCP.WRITEBACK.MAX} waiting for 10m) | WARNING | never under 1 MB for 10m | Same | Disk or network share that hangs |
| Memory: A lot of data is not on disk yet (>{$PCP.DIRTY.MAX}% of the RAM for 15m) | WARNING | never under 15% of the RAM for 15m, closes under 12%. The kernel starts to write at 10% and blocks the programs at 20% by default | Same | Disk slower than the program that writes; data lost at the next power cut |
| Zswap: The compressed pool is full (>{$PCP.ZSWAP.LIMIT.MAX} times/s for 10m) | WARNING | 0.1/s for 10m | Same | Host that starts to use its swap disk |
| Zswap: Pages cannot be stored (>{$PCP.ZSWAP.REJECT.MAX}/s for 10m) | WARNING | 1/s for 10m | Same | No swap device, or swap full |

## TCP and processes

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| TCP: Connections are refused in bursts (>{$PCP.TCP.LISTENDROPS.BURST.MAX} in 10m) | WARNING | 30 in 10m | The standard alert needs refusals every second for 1m | Web server or database refusing clients at peak times |
| TCP: Almost all connections were lost (<{$PCP.TCP.ESTABLISHED.MIN}% of the hour before) | AVERAGE | under 10% of the hour before, if it was over 50 | No standard alert reads this value | Service stopped, firewall change, link down |
| TCP: A program does not close its connections (>{$PCP.TCP.CLOSE_WAIT.MAX} in CLOSE_WAIT for 30m) | WARNING | never under 100 for 30m | Same | Service stuck, soon without file descriptors |
| TCP: Local ports may run out (>{$PCP.TCP.TIME_WAIT.MAX} in TIME_WAIT for 10m) | WARNING | never under 20000 for 10m | Same | Program without persistent connections |
| Kernel: Too many processes are created (>{$PCP.FORKS.MAX}/s for 10m) | WARNING | 300/s for 10m, closes under 240 | Same | Script in a loop, service that crashes at once |

## ext4 journals

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| Journal {#PCP.JBD2}: The file system is no longer there (no value for {$PCP.JBD2.NODATA:"{#PCP.JBD2}"}) | AVERAGE | 10m, value within the last day | The items kept their last values | Storage unmounted or disk lost while programs write in the empty folder |
| Journal {#PCP.JBD2}: A program forces writes all the time (>{$PCP.JBD2.COMMITS.MAX:"{#PCP.JBD2}"} transactions/s for 1h) | WARNING | 100/s for 1h, closes under 80 | No standard alert reads this value | Database or log that wears out an SSD |

## NVMe

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| NVMe {#PCP.NVME}: The drive no longer accepts writes | DISASTER | bit 3 of `critical_warning` | The standard alert is the same for a warm drive and for this one | Drive that became read-only |
| NVMe {#PCP.NVME}: Media errors are increasing (new ones within {$PCP.NVME.EVENT.WINDOW}) | HIGH | 1 new error in 1 day | The standard alert opens once at the first error, then never says that it gets worse | Drive that is failing |
| NVMe {#PCP.NVME}: The rated endurance is exceeded (>={$PCP.NVME.WEAR.MAX.CRIT}%) | HIGH | 100% | Only one level in the standard version, at 90% | Drive worn out |
| NVMe {#PCP.NVME}: The drive no longer gives any value (for {$PCP.NVME.NODATA}) | AVERAGE | 15m, value within the last day | The items kept their last values | Dead drive, or lost by the bus |
| NVMe {#PCP.NVME}: Spare blocks are being used up (>={$PCP.NVME.SPARE.DROP.MAX} points in {$PCP.NVME.SPARE.WINDOW}) | WARNING | 3 points in 7 days, from the trends | The standard alert waits for 15% left | Drive whose memory blocks fail |
| NVMe {#PCP.NVME}: The drive wears out too fast (>={$PCP.NVME.WEAR.SPEED.MAX} points in {$PCP.NVME.WEAR.WINDOW}) | WARNING | 2 points in 7 days, from the trends | Tells about it a year before the end instead of a few weeks | Database or swap that writes all the time |
| NVMe {#PCP.NVME}: Power was lost without warning (within {$PCP.NVME.EVENT.WINDOW}) | WARNING | 1 in 1 day | No standard alert reads this value | Host crash, power cut, drive that disconnects |

## Changed behaviour

The expressions of the standard alerts are unchanged. Four of them stay silent while the added alert about the same cause is open:

- "Kernel OOM kill detected", while processes are killed again and again;
- "NVMe SMART critical warning", while the drive no longer accepts writes;
- "NVMe SMART media integrity errors", while the errors are increasing. It opens afterwards and stays open, as in the standard version;
- "NVMe wear", once the rated endurance is exceeded.

## Cost of the long windows

Zabbix keeps the values read by a trigger in its value cache. Per item, with the default intervals:

| Alerts | Window | Values in the cache |
|---|---|---|
| NVMe spare blocks and wear speed | 7 days | none: hourly trends, 168 rows read from the database at most once an hour |
| New media errors, unsafe shutdowns | 1 day, every 30s | about 2900 for each drive and item |
| Connections lost, transactions of each journal | 1h, every second | about 3600 to 4200 |
| Data not written, connections not closed, holes in the data | 15 to 30m, every second | about 900 to 1800 |
| Restarts, out of memory kills, kernel memory | 1h, every 30s | about 120 |

## Not covered

| Subject | Where |
|---|---|
| Tasks blocked on storage, softnet `time_squeeze`, tasks stalled on memory (PSI), memory of each NUMA node, swap, critical temperature of NVMe drives, TCP retransmissions, ECC | [`linux-kernel-hw`](../linux-kernel-hw/). Same values, or better ones, so no alert is repeated here |
| Direct memory reclaims (`allocstall`) | Same: the memory stall alerts of `linux-kernel-hw` measure their effect |
| File system that became read-only or is full, load, failed systemd units | *Linux by Zabbix agent*, delivered with Zabbix |
| Average run time of the ext4 transactions | No alert: this is an average since the mount, close to the commit interval (5 seconds), and it hides a slow disk |
| Load of each NUMA node | No alert: the template does not know the number of processors of a node |
