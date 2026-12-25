# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/linux-pcp-atop/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 15 | the same thresholds, with one [correction](#changed-alerts): silent when the computer starts |
| Added alerts | — | 35 (6 on the collector, 7 on processors and load, 6 on memory and processes, 10 on storage, 6 on NFS and network) |
| Added items | — | 1, [the memory of the largest process](#added-item) |
| Changes on the monitored host | — | none |
| Suits | a host watched for its graphs | a server, or a workstation whose slowness must be explained |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

The thresholds were **not compared with the history of a real host**. They are macros: adjust them after a few days.

## A computer that is switched off raises nothing

| Situation | What happens |
|---|---|
| Switched off, asleep, out of the network | nothing. An alert about missing values also needs recent values from pmcd |
| Starting up, waking up | nothing during the first 4 minutes, even if everything is busy: durations are counted in values received. Exception: an interruption shorter than a minute is not seen as a start |
| Agent ready before pmcd | nothing for the first minute (the standard version can raise a *High* alert) |
| Problem already open when the computer is switched off | an alert about missing values closes, the others stay open until the next values |

## Collector

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| PCP atop: Kernel values are missing although pmcd answers | AVERAGE | 2m, computer running | pmcd still answers, so the standard version says nothing | `linux` module of pmcd that has stopped |
| PCP atop: Process values are missing although pmcd answers | WARNING | 2m, computer running | Same, for the module that only this template needs | `proc` module of pmcd that has stopped |
| PCP atop: Slow values stopped arriving (nothing for {$ATOP.NODATA.SLOW}) | WARNING | 5m, computer running | The standard version only watches the fast profile | Profile file not installed; thousands of processes to read, too long for the timeout |
| PCP atop: Fast values have holes (<{$ATOP.FAST.VALUES.MIN}% of the values for 15m) | WARNING | between 50 and 90%, three times 5m in a row, closes at 92% | Most values still arrive | Poor Wi-Fi, pmcd that waits for a slow module |
| PCP atop: pmcd is blocked again and again (>={$ATOP.FETCH.SLOW.COUNT} readings over {$ATOP.FETCH.SLOW.MS}ms in 10m) | WARNING | 5 readings over 1s in 10m | The duration is stored but not watched | Module that becomes slower every day |
| PCP atop: pmcd keeps being lost (>={$ATOP.PMCD.LOST.MAX} times in 1h) | WARNING | 5 in 1h, closes after 30m without any | Each loss is too short for the standard alert | pmcd that restarts in a loop |

## Processors and load

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| PCP atop: Programs wait for a processor most of the time (>{$ATOP.PSI.CPU.HIGH}% for 15m) | AVERAGE | 75% on average for 15m, closes under 60% | The standard alert (25%, 3m) does not tell a busy computer from one that is overwhelmed | Twenty jobs started at the same time |
| PCP atop: Load has stayed very high (>{$ATOP.LOAD.PER_CPU.HIGH} per processor for 15m) | AVERAGE | 5-minute load over 4 per processor for 15m, closes under 2.8 | Same, for the load | Programs that pile up, busy or blocked |
| PCP atop: Processors have been busy for a long time (>{$ATOP.CPU.WARN}% on average for 1h) | WARNING | over 90% on average for 1h, closes under 72% | The standard alert wants 180 seconds in a row above the limit: one quiet second hides it | Program in a loop |
| PCP atop: The hypervisor does not give enough processor time (steal >{$ATOP.CPU.STEAL.WARN}% for 15m) | WARNING | 10% on average for 15m, closes under 7% | Stored but not watched | Hypervisor with too many virtual machines |
| PCP atop: Interrupts take a lot of processor time (>{$ATOP.CPU.INTR.WARN}% for 10m) | WARNING | 30% on average for 10m, closes under 21% | Stored but not watched | Network flood, faulty device |
| PCP atop CPU [{#PCP.INST}]: Processor only works for the kernel (>{$ATOP.CORE.SYS.WARN:"{#PCP.INST}"}% for 10m) | WARNING | 80% on average for 10m, closes under 56% | Invisible in the total: on 16 processors, one is 6% | Driver in a loop, interrupts all sent to one processor |
| PCP atop CPU [{#PCP.INST}]: One processor is fully busy although the others are not (for 30m) | WARNING | idle under 5% for 30m while the total is under 50%, closes at 15% | Same | Program that uses one processor and is stuck in a loop |

## Memory and processes

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| PCP atop: Programs are slowed down by the lack of memory (>{$ATOP.PSI.MEM.SOME.WARN}% for 10m) | WARNING | 10% on average for 10m, closes under 5% | The standard alert waits until everything is stopped (memory.full) | Computer that will freeze in a few minutes |
| PCP atop: One process uses most of the memory (>{$ATOP.HOG.MEM.PCT.WARN}% for 15m) | WARNING | 75% of the memory for 15m, closes at 70% | The five largest are stored as a text, which cannot be compared | Memory leak, before the kernel kills something |
| PCP atop: Processes have been blocked without a break for {$ATOP.PROC.STUCK.TIME} | WARNING | at least 1 at every reading for 30m | The standard alert needs more than 8 | NFS server that is gone, dying disk, driver |
| PCP atop: Very many processes are blocked (>{$ATOP.PROC.BLOCKED.HIGH} for 5m) | AVERAGE | more than 50 for 5m, closes under 25 | Same alert as the standard one, for a real outage | Storage that no longer answers on a server |
| PCP atop: Zombie processes fill the process table (>{$ATOP.PROC.ZOMBIE.HIGH} for 10m) | WARNING | more than 200 for 10m, closes under 140 | The standard alert is an *Information* that nobody receives | Service or container that does not collect its children |
| PCP atop: The number of processes grows quickly (>{$ATOP.PROC.GROWTH.MAX} more in 1h) | WARNING | 1000 more in 1h, closes under 500 | Stored but not watched | Scheduled job that never ends and starts again every minute |

## Storage

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| PCP atop: Programs wait for storage most of the time (>{$ATOP.PSI.IO.SOME.WARN}% for 30m) | WARNING | 60% on average for 30m, closes under 42% | The standard alert only sees the moments when everything is stopped (io.full) | Disk that is too slow for its work |
| PCP atop Disk [{#PCP.INST}]: Requests are waiting and none completes (for {$ATOP.DISK.STUCK.TIME:"{#PCP.INST}"}) | HIGH | requests in flight, no read and no write for 3m | A disk that no longer answers has a latency of 0: the standard alerts say nothing | Dead disk or controller, before the kernel gives up |
| PCP atop Disk [{#PCP.INST}]: Reads are extremely slow (>{$ATOP.DISK.READ.MS.HIGH:"{#PCP.INST}"}ms) | AVERAGE | over 1000 ms during at least 60s of the last 10m, and half of the seconds with reads; closes under 20s | The standard alert mixes reads and writes and wants 180 seconds in a row | Disk that tries damaged sectors again and again |
| PCP atop Disk [{#PCP.INST}]: Reads are slow (>{$ATOP.DISK.READ.MS.WARN:"{#PCP.INST}"}ms) | WARNING | same with 200 ms | Same | Overloaded hard disk, worn SSD |
| PCP atop Disk [{#PCP.INST}]: Writes are slow (>{$ATOP.DISK.WRITE.MS.WARN:"{#PCP.INST}"}ms) | WARNING | same with 1000 ms. Writes wait in large groups, so hundreds of ms are normal | Same | SSD without free blocks, SMR disk, RAID being rebuilt |
| PCP atop Disk [{#PCP.INST}]: Requests pile up (more than {$ATOP.DISK.QUEUE.WARN:"{#PCP.INST}"} in the queue for 15m) | WARNING | 64 on average for 15m, closes under 45 | Stored but not watched | Too much work for one disk |
| PCP atop Disk [{#PCP.INST}]: Disk has been busy for a long time (>{$ATOP.DISK.UTIL.LONG.WARN:"{#PCP.INST}"}% on average for 1h) | WARNING | over 90% on average for 1h, closes under 72% | One quiet second hides the standard alert | Program that never stops writing |
| PCP atop DM [{#PCP.INST}]: Requests are waiting and none completes (for {$ATOP.DISK.STUCK.TIME:"{#PCP.INST}"}) | AVERAGE | busy at 99%, no read and no write for 3m | The standard version has **no alert** on volumes | Thin pool that is full and holds the writes |
| PCP atop DM [{#PCP.INST}]: Volume is slow (>{$ATOP.DM.AWAIT.WARN:"{#PCP.INST}"}ms per request) | WARNING | over 1000 ms, counted as for the disks | Same | Large snapshot, thin pool almost full |
| PCP atop DM [{#PCP.INST}]: Requests pile up (more than {$ATOP.DM.QUEUE.WARN:"{#PCP.INST}"} in the queue for 15m) | WARNING | 128 on average for 15m, closes under 90 | Same | Virtual machine that asks for too much |

## NFS and network

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| PCP atop: NFS servers answer too late or not at all (>={$ATOP.NFS.CLIENT.RETRANS.PCT}% of the requests sent again in 15m) | AVERAGE | 5 requests sent again in 15m, and 5% of them | Stored but not watched | NFS server that is gone, bad network |
| PCP atop: This NFS server refuses requests (>={$ATOP.NFS.SERVER.ERRORS.PCT}% in 10m) | WARNING | 60 in 10m and 5% of the requests, closes under 30 | Stored but not watched | Client that is not allowed, expired Kerberos ticket |
| PCP atop NIC [{#PCP.INST}]: Damaged frames keep coming back (>={$ATOP.NET.ERRORS.MAX:"{#PCP.INST}"} in 1h) | WARNING | 100 in 1h, closes under 5 in 15m | The standard alert wants errors at each of 60 seconds in a row | Bad cable or module |
| PCP atop NIC [{#PCP.INST}]: Packets are lost (>={$ATOP.NET.DROPS.PCT:"{#PCP.INST}"}% for 15m) | WARNING | 1% of the packets and 1000 in 15m, closes under 100 in 5m | The standard alert wants more than 10/s at each of 60 seconds | Receive ring too small, processor too busy |
| PCP atop NIC [{#PCP.INST}]: Link is full (>{$ATOP.NET.FULL.PCT:"{#PCP.INST}"}% of its speed for 15m) | WARNING | 90% of the speed on average for 15m, closes under 75% | Speed and traffic are stored but not compared | Backup that takes all the network; gigabit card that fell to 100 Mbit/s |
| PCP atop NIC [{#PCP.INST}]: Link keeps going down (>={$ATOP.NET.FLAPS.MAX:"{#PCP.INST}"} times in 1h) | WARNING | 5 times in 1h, closes after 30m without any | Stored but not watched | Bad cable, module or port |

## One cause, one alert

In each family, the lower level waits for the higher one, and the standard alerts take part in it. For example an overloaded processor opens "Programs
wait for a processor", and not also the load, the utilization and the standard PSI alert. Zabbix cannot link alerts of two discovery rules, so
these pairs remain:

| Cause | Alerts that can open together |
|---|---|
| A disk that no longer answers | one for the disk, one for each volume on it, and one about blocked processes or storage pressure. The first tells where, the last tells that programs suffer |
| pmcd that has stopped | none twice, except with `linux-workstation-pcp` on the same host: see below |

## With other templates on the same host

| Template | Same failure seen twice | What to do |
|---|---|---|
| [`linux-workstation-pcp`](../linux-workstation-pcp/) | pmcd unreachable, lost, blocked, with holes, or without kernel values | **set `{$ATOP.COLLECTOR.ALERTS}` to 0**: these five alerts are then left to it |
| [`linux-workstation-pcp`](../linux-workstation-pcp/) | `proc` module of pmcd that has stopped: "Module is stopped" there, "Process values are missing" here | nothing, or disable one |
| [`linux-workstation-pcp`](../linux-workstation-pcp/) | NFS server that is slow (there, for each share) or silent (here, for all of them) | nothing: a slow server that still answers opens only the first |
| [`linux-kernel-hw`](../linux-kernel-hw/) | tasks stalled on memory (PSI), blocked and hung tasks, continuous swapping | disable "Programs are slowed down by the lack of memory" and "Very many processes are blocked" here |
| [`linux-hw-gpu`](../linux-hw-gpu/) | damaged frames, dropped packets, link that keeps going down | disable them here: that template also sees a lost link and a lower speed |
| [`linux-pcp`](../linux-pcp/) | pmcd that has stopped | set `{$ATOP.COLLECTOR.ALERTS}` to 0 |

## Changed alerts

| Alerts | Change | Why |
|---|---|---|
| The 14 standard alerts that read a measure | They also need most of the values of their period, and of the last 5 minutes | `min(x,3m)>90` is true with one value alone. When a computer starts or wakes up, the first busy second opened the alert |
| PCP atop: pmcd unreachable by Agent 2 plugin | Two minutes without pmcd, with at least one minute of readings, instead of the maximum over 30 seconds. `{$ATOP.COLLECTOR.ALERTS}` can switch it off | Same reason, when the agent is ready before pmcd |

When a host moves from one version to the other, the 15 previous alerts stay on it without a template: delete them by hand
(*Data collection > Hosts > Triggers*, filter *Inherited: No*).

## Added item

`pcp.atop.proc.top_mem.first`: resident and swapped memory of the largest process, from the document that is already collected. The standard version keeps the five
largest as a text, which an alert cannot compare with the memory of the computer.

## Cost of the long windows

Zabbix keeps the values read by a trigger in its value cache. With the default interval of one second:

| Alerts | Window | Values in the cache |
|---|---|---|
| Disk busy (each disk), damaged frames and link (3 items per interface), processors busy, number of processes, pmcd lost | 1h | about 3600 per item |
| One processor busy (each processor), storage pressure, blocked processes | 30m | about 1800 per item |
| Traffic, drops, queues | 15m | about 900 per item |

A computer with 64 processors, 10 disks and 10 interfaces needs about 500 000 values, some tens of MiB: look at `ValueCacheSize`. Exclude the
interfaces of containers with `{$ATOP.NET.FILTER.NOT_MATCHES}`, for example `^(lo|veth.*)$`.

## Not covered

| Subject | Where |
|---|---|
| Processes killed for lack of memory, swap almost full, memory of each NUMA node, ECC, failed services | [`linux-kernel-hw`](../linux-kernel-hw/) |
| Data not written to disk, memory held by the kernel, TCP states, wear of NVMe drives | [`linux-pcp`](../linux-pcp/) |
| Errors of each NFS share, SMART of the disks, modules of pmcd | [`linux-workstation-pcp`](../linux-workstation-pcp/) |
| Lost link, lower speed, dead NVMe drive, graphics card, computer that must always be on | [`linux-hw-gpu`](../linux-hw-gpu/) |
| Process that uses a lot of processor time | No alert: PCP gives the average **since the process started** (`proc.hog.cpu`), so a program that has just gone into a loop hardly shows. "One processor is fully busy" sees its effect |
| Committed memory above its limit | No alert: with the default setting of Linux (`vm.overcommit_memory=0`) it is normal |
| Disk or volume that disappears | No alert: unplugging a USB disk or removing a snapshot is normal |
