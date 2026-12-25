# Linux telemetry pushed by PCP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for a Linux host whose kernel, memory, TCP, ext4 and NVMe values are pushed by
Performance Co-Pilot (`pcp2zabbix`). It tells you that the collection itself has holes, that memory runs out, that a file system or a drive has
disappeared or wears out, and what to do about it. It is the [standard template](../../zabbix-templates/linux-pcp/) with the same items and keys and
**27 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. On the host, if the standard version is not installed yet: `sudo bash files/install.sh`. The files are the same in both versions.
2. Import `template_linux_pcp_pcp2zabbix.yaml` and link it to the host.
3. If `pcp2zabbix@fast` does not send its values every second, set `{$PCP.INTERVAL.FAST}` to its interval in seconds. Otherwise
   "PCP fast telemetry has holes" stays open.

To watch the processors, the swap, the memory of each NUMA node and the temperatures as well, add [`linux-kernel-hw`](../linux-kernel-hw/).
The two templates complete each other. A process killed for lack of memory and lost network packets are announced by both.

## Limits to adjust first

| Host | Macro |
|---|---|
| Database with a large shared memory | `{$PCP.SHMEM.MAX}` |
| Machine that compiles software | `{$PCP.FORKS.MAX}` |
| Database on ext4 | `{$PCP.JBD2.COMMITS.MAX:"journal name"}` |
| Volume mounted only for a backup | `{$PCP.JBD2.NODATA:"journal name"}`, above the time during which it is unmounted, or close the problem by hand |

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$PCP.INTERVAL.FAST}` | `1` | Interval of pcp2zabbix@fast in seconds, as a plain number. Change it if fast.conf uses another one. |
| `{$PCP.FAST.VALUES.MIN}` | `94` | Average threshold for the share of the expected fast values received, in %. |
| `{$PCP.RESTARTS.MAX}` | `3` | Average threshold for the number of times the collector services stopped and started again within 1 hour. |
| `{$PCP.OOM.MAX}` | `3` | High threshold for the number of processes killed within 1 hour because memory ran out. |
| `{$PCP.PAGETABLES.MAX}` | `10` | Warning threshold for the memory used by page tables, in % of the RAM. |
| `{$PCP.SLAB.UNRECLAIMABLE.MAX}` | `25` | Warning threshold for the kernel memory that cannot be freed, in % of the RAM. |
| `{$PCP.SHMEM.MAX}` | `50` | Average threshold for shared memory and tmpfs, in % of the RAM. |
| `{$PCP.RECLAIM.SCAN.MIN}` | `1000` | Pages scanned per second under which the efficiency of memory reclaim is not judged. |
| `{$PCP.RECLAIM.MIN}` | `30` | Average threshold for the share of the scanned pages that could be freed, in %. |
| `{$PCP.WRITEBACK.MAX}` | `1M` | Warning threshold for the data being written that never falls under this size for 10 minutes. |
| `{$PCP.DIRTY.MAX}` | `15` | Warning threshold for the data not written to disk yet, in % of the RAM. The kernel starts to write at 10 and blocks the programs at 20 by default. |
| `{$PCP.ZSWAP.LIMIT.MAX}` | `0.1` | Warning threshold for the times per second that the zswap pool is full, over 10 minutes. |
| `{$PCP.ZSWAP.REJECT.MAX}` | `1` | Warning threshold for the pages per second that zswap could not store, over 10 minutes. |
| `{$PCP.TCP.LISTENDROPS.BURST.MAX}` | `30` | Warning threshold for the number of TCP connections refused within 10 minutes. |
| `{$PCP.TCP.CLOSE_WAIT.MAX}` | `100` | Warning threshold for the connections that a local program does not close. |
| `{$PCP.TCP.TIME_WAIT.MAX}` | `20000` | Warning threshold for the connections in TIME_WAIT. A client has about 28000 local ports for each destination. |
| `{$PCP.TCP.ESTABLISHED.USUAL}` | `50` | Usual number of connections under which their sudden loss is not watched. |
| `{$PCP.TCP.ESTABLISHED.MIN}` | `10` | Average threshold for the connections left, in % of the hour before. |
| `{$PCP.FORKS.MAX}` | `300` | Warning threshold for the processes created per second, over 10 minutes. |
| `{$PCP.JBD2.COMMITS.MAX}` | `100` | Warning threshold for the journal transactions per second, over 1 hour. Accepts the journal name as context. |
| `{$PCP.JBD2.NODATA}` | `10m` | Time without values of a journal, seen within the last day, before the alert. Accepts the journal name as context. |
| `{$PCP.NVME.NODATA}` | `15m` | Time without SMART values of an NVMe drive, seen within the last day, before the alert. Keep it above {$PCP.NODATA.SLOW}. |
| `{$PCP.NVME.EVENT.WINDOW}` | `1d` | Period in which new media errors and unsafe shutdowns are looked for. |
| `{$PCP.NVME.WEAR.MAX.CRIT}` | `100` | High threshold for the NVMe endurance used, in %. It can exceed 100. |
| `{$PCP.NVME.WEAR.WINDOW}` | `168h` | Period in which the speed of NVMe wear is measured, from the hourly trends. Write it in hours, never in days: Zabbix would not evaluate the alert. |
| `{$PCP.NVME.WEAR.SPEED.MAX}` | `2` | Warning threshold for the endurance used within {$PCP.NVME.WEAR.WINDOW}, in points of %. |
| `{$PCP.NVME.SPARE.WINDOW}` | `168h` | Period in which the loss of NVMe spare blocks is measured, from the hourly trends. Write it in hours, never in days: Zabbix would not evaluate the alert. |
| `{$PCP.NVME.SPARE.DROP.MAX}` | `3` | Warning threshold for the spare blocks lost within {$PCP.NVME.SPARE.WINDOW}, in points of %. |

## Tested

- Every added alert was fired and closed on a disposable Zabbix 8.0 server, with simulated values.
- `../tools/live_defaults.py` also evaluated every alert with the **default** macros: none is in the unknown state, and the two alerts that read the trends fire.
- The meaning of the NVMe values (totals, not rates) was checked in the source code of PCP.
- **Not tested on a real host.** The thresholds were not compared with a real history, and the failures themselves were only simulated.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` instead of
`tools/live_test.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .   # about 15 minutes
../tools/disposable-zabbix.sh run python3 -u -B ../tools/live_defaults.py .   # default macros, about 5 minutes
```

## License

MIT — see [`LICENSE`](LICENSE).
