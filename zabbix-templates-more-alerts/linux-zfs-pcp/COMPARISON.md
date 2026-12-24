# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/linux-zfs-pcp/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 14 | the same; a failed essential module is *High* instead of *Warning* |
| Added alerts | — | 29 |
| Added items | — | 10, plus 1 for each SMART disk, 2 for each disk and 3 for each network interface, every 30s |
| Changes on the monitored host | — | one more profile file, no restart |
| Suits | a server watched among others, few alerts wanted | the storage server that everything depends on |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

"Measured" values come from 30 days of one storage server (4 hard disks in raidz1, PCP 6.3.8, OpenZFS 2.4), and from one day of its PCP archives
for the disks, TCP and memory.

## Collector

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| PCP: Fast data has holes (<{$PCPZFS.FAST.VALUES.MIN}% of the values for 15m) | AVERAGE | 94%, three times 5m in a row. Measured: 100% when healthy, 92% when not | 55 values of 60 still arrive, so "no data received" never fires | Seen in production: about 14% of the time in 30 days, without any alert |
| PCP: Slow collector: no data received | AVERAGE | 3m | The standard version only watches the fast collector | Module that answers after the timeout of Zabbix |
| PCP: Extra collector: no data received | AVERAGE | 3m | Its values would stay on the graphs, unchanged | Same |
| PCP: Fast data is partial (metrics are missing) | AVERAGE | more than 2 metrics fewer than within 24h, for 10m | A lost module leaves its last values on the graphs | Module removed or stuck after an update |
| PCP: Slow data is partial (metrics are missing) | AVERAGE | same | Same | Same |
| PCP: Kernel counters are frozen | AVERAGE | no context switch at all for 5m. Measured: 1855/s on average | Data arrives, but it is always the same | Frozen linux module |
| PCP: pmcd keeps restarting (>={$PCPZFS.RESTARTS.MAX} times in 1h) | AVERAGE | 3 in 1h | Each stop is shorter than the 60s of the standard alert | pmcd that crashes in a loop |
| PCP: Modules of pmcd keep restarting (>={$PCPZFS.RESTARTS.MAX} times in 1h) | AVERAGE | 3 in 1h | The module works again before its state is read | Module that always answers after 5s |
| PCP: pmcd is blocked again and again (>={$PCPZFS.FETCH.SLOW.COUNT} readings over {$PCPZFS.FETCH.SLOW.MS}ms in 10m) | WARNING | 5 readings over 1s in 10m. Measured: 10 to 15 ms normally | Comes before the holes | Seen in production: opened about 14 hours before values were lost |
| PCP: A module of pmcd has been restarted | WARNING | once within 10m, pmcd itself unchanged | Invisible in the standard version | Seen in production: module stopped after the 5s limit of pmcd |
| PCP: pmcd has been restarted | INFO | once within 10m | Explains a hole and counters that start again | Update |
| PCP: Extra profile cannot be read | INFO | 10m | Half of the added alerts need it | File forgotten at the installation |

## Disks and SMART

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| PCP SMART: {#PCP.INST} says that it is failing | HIGH | verdict other than PASSED or OK | The standard version reads the counters, not the verdict | Disk about to fail |
| PCP SMART: {#PCP.INST} is dangerously hot (>{$PCPZFS.SMART.TEMP.MAX.CRIT}°C) | HIGH | 60 °C for 5m. Measured: 38 °C at most | Only one level in the standard version, at 50 °C | Air conditioning or fan stopped |
| PCP SMART: {#PCP.INST} no longer gives any value | AVERAGE | 15m, read within 24h | The items kept their last values | Dead or unplugged disk |
| PCP Disk: {#PCP.INST} is much slower than the others (>{$PCPZFS.DISK.RATIO.MAX:"{#PCP.INST}"} times for 10m) | AVERAGE | 3 times the median of the others and over 20 ms. Measured: 1.8 at most | No standard value for each disk | Failing disk that slows down the whole pool |
| PCP Disk: {#PCP.INST} answers slowly (>{$PCPZFS.DISK.AWAIT.MAX.WARN:"{#PCP.INST}"}ms for 15m) | WARNING | 100 ms for 15m. Measured: 7 ms on average, 15 at most, without a scrub | Same | Saturated pool, failing controller |

## Memory, tasks and cache

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| PCP: Memory is almost exhausted (<{$PCPZFS.MEM.AVAILABLE.MIN}% available for 5m) | AVERAGE | 5%. Measured: 15% at least | The standard alert comes after a process was killed | Memory leak |
| PCP: Many tasks are stuck waiting for storage (>{$PCPZFS.BLOCKED.MAX} for 15m) | AVERAGE | 10 on average. Measured: 8 at most over 1h, during a large copy | No standard alert reads this value | Suspended pool, dying disk, lost share |
| PCP: Programs wait for memory (>{$PCPZFS.ALLOCSTALL.MAX} direct reclaims/s for 10m) | WARNING | 10/s. Measured: 2.5/s at most over 1h | Same | Large copy that takes all the memory |
| PCP: The kernel itself uses too much memory (>{$PCPZFS.SLAB.MAX.WARN}% for 1h) | WARNING | 25%. Measured: 12% at most | Same | Leak in a kernel module |
| PCP: Writes do not reach the disk (>{$PCPZFS.WRITEBACK.MAX} waiting for 10m) | WARNING | never under 1 MB. Measured: 1 KB on average | Same | System disk or network share that hangs |
| PCP ZFS: Cache efficiency has collapsed (<{$PCPZFS.ARC.HIT.MIN.WARN}% for 1h) | WARNING | 70%, with more than 90% the day before. Measured: 99.7% since the last boot | The standard version only knows the prefetch | Cache forced to shrink, job that reads everything |

## NFS and network

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| PCP NFS: Requests are refused (>{$PCPZFS.RPC.ERRORS.MAX}/s for 5m) | WARNING | 0.1/s. Measured: 0 | No standard alert reads it | Client missing from the exports, network scan |
| PCP NFS: Clients use files that no longer exist (>{$PCPZFS.NFS.STALE.MAX}/s for 10m) | WARNING | 1/s. Measured: one burst in 30 days | Same | Dataset unmounted under its clients |
| PCP: The network loses packets (>{$PCPZFS.TCP.RETRANS.MAX}% sent again over 10m) | WARNING | 5%. Measured: 0.03% normally, 1.4% at most over 10m | Same | Bad cable, saturated link, wrong MTU |
| PCP Network: {#PCP.INST} has errors (>{$PCPZFS.IF.ERRORS.MAX:"{#PCP.INST}"}/s for 10m) | WARNING | 0.1/s. Measured: 0 | The standard version does not watch interfaces | Bad cable or SFP module |
| PCP Network: {#PCP.INST} drops packets (>{$PCPZFS.IF.DROPS.MAX:"{#PCP.INST}"}/s for 10m) | WARNING | 10/s. Measured: 0 | Same | Ring buffer too small, broadcast storm |
| PCP Network: {#PCP.INST} is saturated (>{$PCPZFS.IF.UTIL.MAX:"{#PCP.INST}"}% for 15m) | WARNING | 90% of the speed | Same | Copy that takes the whole link |

## Changed behaviour

- **A failed essential module** (`{$PCPZFS.PMDA.ESSENTIAL.MATCHES}`: linux, pmcd, smart, zfs) is *High*. The others stay at *Warning*.
- **A lost SMART disk keeps its items for 7 days** (`DISABLE_NEVER`). Otherwise Zabbix disables them at once, and the loss switches off its own alert.

## Not covered

- State of the pool, errors of each device, scrub, free space, NFS and SMB services: use [`linux-zfs-nas`](../linux-zfs-nas/) as well.
- NFS over RDMA clients: PCP has no metric for iWARP or RoCE, and their traffic is not in the counters of the interface.
- NFS server without a free thread: the kernel always gives 0 for the counter read by the standard alert (0 in 30 days here).
- Memory and disk pressure (PSI): not enabled in every kernel, and absent from the server used for the measurements.
