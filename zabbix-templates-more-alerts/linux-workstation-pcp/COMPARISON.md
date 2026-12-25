# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/linux-workstation-pcp/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 3 | the same, with one [correction](#changed-alert-and-rule) |
| Added alerts | — | 20 (6 on the collector, 2 per PCP module, 4 per NFS share, 8 per SATA or SAS disk) |
| Added items | — | none |
| Changes on the monitored host | — | none |
| Suits | a workstation watched for its graphs | a workstation with files that matter, on its own disks or on a NAS |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

The thresholds were **not compared with the history of a real host**. They are macros: adjust them after a few days.

## A computer that is switched off raises nothing

| Situation | What happens |
|---|---|
| Switched off, asleep, out of the network | nothing. An alert about missing values also needs recent values from another source of the same computer |
| Starting up, waking up | nothing: a duration is counted in values received, so an alert "for 10m" needs 10 minutes of use |
| Agent ready before pmcd | nothing for the first minute (the standard version can raise a *High* alert) |
| NFS share unmounted, or mounted only from time to time | nothing |
| Problem already open when the computer is switched off | an alert about missing values closes, the others stay open until the next value |

To be told that a computer does not answer, set `{$LHW.ALWAYS.ON}` to 1 in [`linux-hw-gpu`](../linux-hw-gpu/).

## Collector

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| PCP Workstation: Kernel values are missing although pmcd answers | AVERAGE | 2m, computer running | pmcd still answers, so the standard version says nothing | `linux` module of pmcd that has stopped |
| PCP Workstation: Kernel counters are frozen (no context switch for 5m) | AVERAGE | 0 for 5m | Values arrive, but they never change | Same module, stuck |
| PCP Workstation: Slow values stopped arriving (nothing for {$PCPWS.NODATA.SLOW}) | AVERAGE | 5m, computer running | The standard version only watches the fast profile | Profile file not installed, module that answers too late: SMART and killed processes are no longer watched |
| PCP Workstation: Fast values have holes (<{$PCPWS.FAST.VALUES.MIN}% of the values for 15m) | WARNING | between 50 and 90%, three times 5m in a row, closes at 92% | Most values still arrive | Poor Wi-Fi, pmcd that waits for a slow module |
| PCP Workstation: pmcd is blocked again and again (>={$PCPWS.FETCH.SLOW.COUNT} readings over {$PCPWS.FETCH.SLOW.MS}ms in 10m) | WARNING | 5 readings over 1s in 10m. A few readings on one laptop: 4 to 16 ms | The duration is stored but not watched | Module that becomes slower every day |
| PCP Workstation: pmcd keeps being lost (>={$PCPWS.PMCD.LOST.MAX} times in 1h) | WARNING | 5 in 1h, closes after 30m without any | Each loss is too short for the standard alert | pmcd that restarts in a loop |

## Modules of pmcd

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| PCP PMDA [{#PMDA.NAME}]: Module is stopped | WARNING | 5m | The standard version stores the status of each module but does not watch it | Module broken by an update; pmcd does not manage to start it again |
| PCP PMDA [{#PMDA.NAME}]: Module keeps stopping (seen >={$PCPWS.PMDA.FAILS.MAX:"{#PMDA.NAME}"} times in 1h) | WARNING | 3 in 1h, closes after 30m without any | Each stop lasts about a minute, too short for the alert above | Module that crashes or takes more than 5s |

## NFS shares

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| NFS [{#PCP.INST}]: Writes fail (>={$PCPWS.NFS.ERRORS.PCT:"{#PCP.INST}"}% of the requests in 10m) | HIGH | 10 errors and 10% of the requests in 10m | The error comes after the program has closed its file: nobody sees it | Full share, quota, expired Kerberos ticket |
| NFS [{#PCP.INST}]: Reads fail (>={$PCPWS.NFS.ERRORS.PCT:"{#PCP.INST}"}% of the requests in 10m) | AVERAGE | same | The standard version stores the errors but does not watch them | Stale file handles, disk error on the server |
| NFS [{#PCP.INST}]: The server answers slowly to reads (>{$PCPWS.NFS.READ.MS.MAX:"{#PCP.INST}"}ms for 15m) | WARNING | 500 ms on average, three times 5m in a row, with at least 1 request/s, closes under 350 ms | The desktop freezes and nothing tells why | Dying disk in the NAS, bad link |
| NFS [{#PCP.INST}]: The server answers slowly to writes (>{$PCPWS.NFS.WRITE.MS.MAX:"{#PCP.INST}"}ms for 15m) | WARNING | same with 3 s, closes under 2.1 s. A large copy sends many writes at once and each one waits for the others, so hundreds of ms are normal | Same | Same |

## SATA and SAS disks

The standard version stores these values without any alert.

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| SMART [{#PCP.INST}]: Many sectors cannot be read (>={$PCPWS.SMART.PENDING.HIGH:"{#PCP.INST}"}) | HIGH | 10 | Files are already damaged | Failing disk |
| SMART [{#PCP.INST}]: Some sectors cannot be read (>={$PCPWS.SMART.PENDING.AVG:"{#PCP.INST}"}) | AVERAGE | 1 | First sign of the above | Same, or a power cut during a write |
| SMART [{#PCP.INST}]: Disk is losing sectors quickly (>={$PCPWS.SMART.REALLOC.NEW.HIGH} in {$PCPWS.SMART.REALLOC.WINDOW}) | HIGH | 10 in 1h | The total alone does not tell an old scar from a failure in progress | Failing disk |
| SMART [{#PCP.INST}]: Disk has just replaced damaged sectors (>={$PCPWS.SMART.REALLOC.NEW.AVG} in {$PCPWS.SMART.REALLOC.WINDOW}) | AVERAGE | 1 in 1h | Same | Disk that starts to fail |
| SMART [{#PCP.INST}]: Disk has replaced sectors (>={$PCPWS.SMART.REALLOC.WARN:"{#PCP.INST}"}) | WARNING | 1, stays open until the limit is raised for this disk | Such a disk needs a backup | Old disk still in use |
| SMART [{#PCP.INST}]: Disk is dangerously hot (>{$PCPWS.SMART.TEMP.HIGH:"{#PCP.INST}"}°C for 5m) | HIGH | 65 °C for 5m, closes at 62 | Makers allow 60 °C for most hard disks and 70 °C for many SSDs | Stopped fan |
| SMART [{#PCP.INST}]: Disk is hot (>{$PCPWS.SMART.TEMP.WARN:"{#PCP.INST}"}°C for 10m) | WARNING | 55 °C for 10m, closes at 52 | Same | Dust, disk without air |
| SMART [{#PCP.INST}]: Disk no longer gives any value (for {$PCPWS.SMART.NODATA:"{#PCP.INST}"}) | AVERAGE | 15m, computer running, value within the last day | The items kept their last values | Dead disk, loose cable |

One cause, one alert: in each pair above, the lower level waits for the higher one. If the `smart` module itself stops, "Module is stopped" opens, and
then one "no longer gives any value" per disk.

The names `sda` and `sdb` can be swapped at a start of the computer. New replacements are therefore looked for only within one hour without any
interruption; a disk that replaces a sector during a shorter session is still reported by "Disk has replaced sectors".

## Changed alert and rule

| Alert or rule | Change | Why |
|---|---|---|
| PCP Workstation: pmcd unreachable by Agent 2 plugin | Two minutes without pmcd, with at least one minute of readings, instead of the maximum over 30 seconds | After a start of the computer, the first reading is alone in the 30 seconds. If the agent is ready before pmcd, the standard version raises a *High* alert |
| PCP SMART disk discovery | A lost disk is no longer disabled at once | Zabbix would disable the alert about its loss with it |

When a host moves from one version to the other, the previous "pmcd unreachable" alert stays on it: delete it by hand.

## Cost of the long windows

Zabbix keeps the values read by a trigger in its value cache. Per item, with the default intervals:

| Alerts | Window | Values in the cache |
|---|---|---|
| pmcd keeps being lost | 1h, every second | about 3600 |
| Holes, NFS response time (4 items per share) | 15m, every second | about 900 |
| NFS errors, blocked readings | 10m, every second | about 600 |
| Disk without values | 1 day, every 30s | about 2900 for each disk |
| Replaced sectors, modules | 1h, every 30s | about 120 |

## Not covered

Nothing is repeated from the templates below: link them to the same host.

| Subject | Where |
|---|---|
| Processes killed for lack of memory (one kill that stays visible), swap, tasks stalled on memory (PSI), memory of each NUMA node, blocked and hung tasks, retransmissions, ECC, failed services | [`linux-kernel-hw`](../linux-kernel-hw/) |
| Graphics card, NVMe link, network interfaces and RDMA ports, computer that must always be on | [`linux-hw-gpu`](../linux-hw-gpu/) |
| Data not written to disk, tmpfs that fills the memory, memory held by the kernel, page tables, reclaim, zswap, TCP states and refused connections, processes created in a loop, wear of NVMe drives | [`linux-pcp`](../linux-pcp/). The values exist here too, so graphs are available, but these alerts are only there. It needs its own collector, `pcp2zabbix` |
| Processors, load, latency of the disks | [`linux-pcp-atop`](../../zabbix-templates/linux-pcp-atop/), standard version |
| NFS server that no longer answers at all | No alert here: requests that never end are not counted, which looks like an idle share. "A task is hung" of `linux-kernel-hw` shows its effect |
| NFS share that is no longer mounted | No alert: on a workstation, shares come and go |
| Uncorrectable sectors found offline, verdict of the disk on itself | No item for them in this template. *SMART by Zabbix agent 2* has them |
| Load of each NUMA node | No alert: the template does not know the number of processors of a node |

The items "Read RTT" and "Write RTT" are not the response time of one request, although their unit is `ms`: they are the milliseconds waited per
second by all the requests together. The alerts divide them by the number of requests.
