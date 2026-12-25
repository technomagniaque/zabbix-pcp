# Linux performance in the style of atop through PCP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for a Linux server or workstation watched through Performance Co-Pilot (PCP) and
[`zabbix-agent2-plugin-pcp`](../../zabbix-agent2-plugins/). It tells you **why a computer is slow or frozen**: a disk that no longer answers, a volume that
holds its writes, a processor stuck in a loop, a program that takes all the memory, an NFS server that is gone, a full link. It is the
[standard template](../../zabbix-templates/linux-pcp-atop/) with the same items and keys, **35 more alerts** and one more item.

**A computer that is switched off, asleep or starting up raises nothing.** See [how](COMPARISON.md#a-computer-that-is-switched-off-raises-nothing).

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. Install the plugin and copy the two profiles of `files/` to `/etc/zabbix/pcp-profiles/`, as for the [standard version](../../zabbix-templates/linux-pcp-atop/README.md). The files are the same in both versions.
2. Import one of the two templates and link it to the host:
   - `template_linux_pcp_atop_agent2.yaml`: Zabbix connects to the computer (passive checks);
   - `template_linux_pcp_atop_agent2_active.yaml`: the computer connects to Zabbix (active checks), for a laptop or a host behind NAT.
3. If [`linux-workstation-pcp`](../linux-workstation-pcp/) is linked to the same host, set `{$ATOP.COLLECTOR.ALERTS}` to `0` on it: a failure of pmcd then opens one alert, not two.
   For the other templates, see [the table](COMPARISON.md#with-other-templates-on-the-same-host).

Pressure alerts (PSI) need a kernel that has it (`/proc/pressure`), and the alert about blocked programs needs the `proc` module of PCP, present by default.
Without them, these alerts wait for values and never open.

## Limits to adjust first

| Case | Macro |
|---|---|
| Processor reserved for a virtual machine, always busy | `{$ATOP.CORE.IDLE.MIN:"cpu5"}` = `0` |
| Database or virtual machine that is meant to use most of the memory | `{$ATOP.HOG.MEM.PCT.WARN}` |
| Server whose disks never rest, or driver that always keeps a blocked process | `{$ATOP.PROC.STUCK.MIN}` |
| USB disk, shingled hard disk (SMR) | `{$ATOP.DISK.READ.MS.WARN:"sdc"}`, `{$ATOP.DISK.WRITE.MS.WARN:"sdc"}` |
| Fast array that works with long queues | `{$ATOP.DISK.QUEUE.WARN:"nvme0n1"}`, `{$ATOP.DM.QUEUE.WARN:"vg-data"}` |
| Host with containers | `{$ATOP.NET.FILTER.NOT_MATCHES}` = `^(lo\|veth.*)$` |

If you change an interval, keep a unit (`1s`, `30s`): the alerts use it to count the values.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$ATOP.COLLECTOR.ALERTS}` | `1` | Set it to 0 on a host that also has linux-workstation-pcp: that template already announces the failures of pmcd, and one failure would open two alerts. |
| `{$ATOP.NODATA.SLOW}` | `5m` | Time without slow values, while the computer is running, before the alert. |
| `{$ATOP.NODATA.KERNEL}` | `2m` | Time without kernel or process values, while pmcd answers, before the alert. |
| `{$ATOP.FAST.VALUES.MIN}` | `90` | Warning threshold for the share of the expected fast values received, in %. |
| `{$ATOP.FAST.VALUES.OFF}` | `50` | Share of the expected fast values, in %, under which the computer is taken as switched off or asleep during a part of the time. |
| `{$ATOP.FETCH.SLOW.MS}` | `1000` | A fast reading that takes longer than this, in ms, means that pmcd was blocked. |
| `{$ATOP.FETCH.SLOW.COUNT}` | `5` | Warning threshold for the number of blocked readings within 10 minutes. |
| `{$ATOP.PMCD.LOST.MAX}` | `5` | Warning threshold for the number of times pmcd was lost and came back within 1 hour. |
| `{$ATOP.PSI.CPU.HIGH}` | `75` | Average threshold for the share of the time during which a task waits for a processor (PSI cpu.some), in %, over 15 minutes. |
| `{$ATOP.PSI.MEM.SOME.WARN}` | `10` | Warning threshold for the share of the time during which a task waits for memory (PSI memory.some), in %, over 10 minutes. |
| `{$ATOP.PSI.IO.SOME.WARN}` | `60` | Warning threshold for the share of the time during which a task waits for storage (PSI io.some), in %, over 30 minutes. |
| `{$ATOP.CPU.STEAL.WARN}` | `10` | Warning threshold for the processor time that the hypervisor gives to others, in %, over 15 minutes. |
| `{$ATOP.CPU.INTR.WARN}` | `30` | Warning threshold for the processor time spent on interrupts, in %, over 10 minutes. |
| `{$ATOP.CORE.IDLE.MIN}` | `5` | A processor whose idle time stays under this, in %, over 30 minutes is taken as fully busy. Accepts the processor name as context; 0 disables the alert. |
| `{$ATOP.CORE.TOTAL.MAX}` | `50` | Total processor utilization, in %, above which one busy processor is not announced: the whole computer is working. |
| `{$ATOP.CORE.SYS.WARN}` | `80` | Warning threshold for the time that one processor spends in the kernel, in %, over 10 minutes. Accepts the processor name as context. |
| `{$ATOP.LOAD.PER_CPU.HIGH}` | `4` | Average threshold for the 5-minute load average per logical processor, during 15 minutes. |
| `{$ATOP.HOG.MEM.PCT.WARN}` | `75` | Warning threshold for the memory (resident and swapped) of the largest process, in % of the physical memory, over 15 minutes. |
| `{$ATOP.PROC.STUCK.MIN}` | `1` | Number of blocked processes (state D) that must be reached at every reading for {$ATOP.PROC.STUCK.TIME}. Raise it if a driver always keeps some. |
| `{$ATOP.PROC.STUCK.TIME}` | `30m` | Time during which processes are blocked at every reading before the alert. |
| `{$ATOP.PROC.BLOCKED.HIGH}` | `50` | Average threshold for the number of blocked processes (state D) during 5 minutes. |
| `{$ATOP.PROC.ZOMBIE.HIGH}` | `200` | Warning threshold for the number of zombie processes during 10 minutes. |
| `{$ATOP.PROC.GROWTH.MAX}` | `1000` | Warning threshold for the number of processes gained within 1 hour. |
| `{$ATOP.NFS.CLIENT.RETRANS.MIN}` | `5` | Number of NFS requests sent again within 15 minutes under which nothing is said. |
| `{$ATOP.NFS.CLIENT.RETRANS.PCT}` | `5` | Average threshold for the share of the NFS requests sent again within 15 minutes, in %. |
| `{$ATOP.NFS.SERVER.ERRORS.MIN}` | `60` | Number of NFS requests refused by this server within 10 minutes under which nothing is said. |
| `{$ATOP.NFS.SERVER.ERRORS.PCT}` | `5` | Warning threshold for the share of the NFS requests refused by this server within 10 minutes, in %. |
| `{$ATOP.DISK.STUCK.TIME}` | `3m` | Time during which requests wait and none completes before the alert. Accepts the disk or volume name as context. |
| `{$ATOP.DISK.READ.MS.WARN}` | `200` | Warning threshold for the time taken by a read, in ms. Accepts the disk name as context. |
| `{$ATOP.DISK.READ.MS.HIGH}` | `1000` | Average threshold for the time taken by a read, in ms. Accepts the disk name as context. |
| `{$ATOP.DISK.WRITE.MS.WARN}` | `1000` | Warning threshold for the time taken by a write, in ms. Many writes wait together, so it is normally longer than for the reads. Accepts the disk name as context. |
| `{$ATOP.DISK.QUEUE.WARN}` | `64` | Warning threshold for the average number of requests in the queue of a disk, over 15 minutes. Accepts the disk name as context. |
| `{$ATOP.DISK.UTIL.LONG.WARN}` | `90` | Warning threshold for the time during which a disk is busy, in %, over 1 hour. Accepts the disk name as context. |
| `{$ATOP.DM.AWAIT.WARN}` | `1000` | Warning threshold for the time taken by a request on a logical volume, in ms. Accepts the volume name as context. |
| `{$ATOP.DM.QUEUE.WARN}` | `128` | Warning threshold for the average number of requests in the queue of a logical volume, over 15 minutes. Accepts the volume name as context. |
| `{$ATOP.NET.ERRORS.MAX}` | `100` | Warning threshold for the number of damaged frames within 1 hour. Accepts the interface name as context. |
| `{$ATOP.NET.DROPS.PCT}` | `1` | Warning threshold for the share of the packets dropped within 15 minutes, in %. Accepts the interface name as context. |
| `{$ATOP.NET.DROPS.MIN}` | `1000` | Number of packets dropped within 15 minutes under which nothing is said. Accepts the interface name as context. |
| `{$ATOP.NET.FULL.PCT}` | `90` | Warning threshold for the use of the link, in % of its speed, over 15 minutes. Accepts the interface name as context. |
| `{$ATOP.NET.FULL.MIN}` | `5M` | Traffic, in bit/s, under which the use of the link is not judged. Interfaces without a known speed (Wi-Fi) are never judged. |
| `{$ATOP.NET.FLAPS.MAX}` | `5` | Warning threshold for the number of times the link was lost and came back within 1 hour. Accepts the interface name as context. |

## Tested

- Imported by the import code of Zabbix 7.0, 7.4 and 8.0.
- Live test on a disposable Zabbix 8.0 server, passive and active versions: each of the 35 added alerts and the 15 corrected ones fired once and recovered. Nothing fired while the computer was switched off or starting.
- With the default macros, on a new host without any value and then with 26 hours of history: no trigger in the unknown state, no unsupported item, no problem. Unreadable values: no unsupported item.
- The live test found that "Link is full" stayed in the unknown state for a Wi-Fi card, whose speed is not known: Zabbix also evaluates the recovery expression while the alert is closed. This is corrected.
- **Not tested on a real host.** The thresholds were not compared with a real history. The meaning and the unit of the main values were read with `pminfo` on one computer.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` instead of `tools/live_test.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .   # about 60 minutes for the two templates
```

## License

MIT, see [`LICENSE`](LICENSE).
