# Linux ZFS and storage telemetry through PCP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for a Linux storage server watched through Performance Co-Pilot (PCP) and
[`zabbix-agent2-plugin-pcp`](../../zabbix-agent2-plugins/). It tells you that the collection itself has holes, that one disk slows down the others,
that the ZFS cache, the memory or the network has a problem, and what to do about it. It is the
[standard template](../../zabbix-templates/linux-zfs-pcp/) with the same items and keys and **29 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. Install the plugin and its two profiles as for the [standard version](../../zabbix-templates/linux-zfs-pcp/README.md#deployment).
2. Add the third profile. No restart is needed:

   ```bash
   install -m 0644 files/zfs-extra.metrics /etc/zabbix/pcp-profiles/
   ```

3. Import `template_linux_zfs_pcp_agent2.yaml` and link it to the host.

Without step 2, the alerts about disks, SMART verdict, network, cache, available memory and restarts stay silent, and "Extra profile cannot be read" tells you so.

## When the collection has holes

`pmcd` serves one request at a time. While it waits for a slow module, up to 5 seconds, everybody waits, and Zabbix gives up after its own
timeout (3 seconds by default). `pmlogger` reads many more modules than this template, so a module that Zabbix never asks for can still cause holes.

1. Look at which second of the minute the values are lost. The same second each minute points to `pmlogger`.
2. Find the module with the most processor time: `ps -eo time,rss,args | grep pmda`.
3. `systemctl restart pmcd` gives a normal speed back.
4. To prevent it, remove the lines of this module from the `pmlogger` configuration, or the module itself (`./Remove` in its folder of `/var/lib/pcp/pmdas/`).

Seen with PCP 6.3.8: the `sockets` module needs 0.2 second at first and more than 5 seconds a day later, with a constant number of sockets.
`pmlogger` reads it every 60 seconds by default (`network.persocket`). Why it slows down is not known.

## Values that stay at 0

With PCP 6.3.8 and OpenZFS 2.4, the operations, throughput and latency **of the pool** (`pcp.zfs.pool.*` and `pcp.zfs.pcp.pool.*`) are always 0:
the `zfs` module expects a kernel file that no longer exists. Use the latency of each disk, added here.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$PCPZFS.INTERVAL.EXTRA}` | `30s` | Polling interval of the profile used only by the added alerts. |
| `{$PCPZFS.NODATA.SLOW}` | `3m` | Time without any slow or extra data before the alert. |
| `{$PCPZFS.FAST.VALUES.MIN}` | `94` | Average threshold for the share of the expected fast values received, in %. |
| `{$PCPZFS.FETCH.SLOW.MS}` | `1000` | A fast reading that takes longer than this, in ms, means that pmcd was blocked. |
| `{$PCPZFS.FETCH.SLOW.COUNT}` | `5` | Warning threshold for the number of blocked readings within 10 minutes. |
| `{$PCPZFS.PARTIAL.MAX}` | `2` | Number of metrics that may be missing, compared with the last 24 hours, before the alert. |
| `{$PCPZFS.RESTARTS.MAX}` | `3` | Average threshold for the number of restarts of pmcd, or of its modules, within 1 hour. |
| `{$PCPZFS.PMDA.ESSENTIAL.MATCHES}` | `^(linux\|pmcd\|smart\|zfs)$` | Modules whose failure is High instead of Warning. |
| `{$PCPZFS.DISK.MATCHES}` | `^(sd[a-z]+\|nvme[0-9]+n[0-9]+)$` | Disks to watch. |
| `{$PCPZFS.DISK.OPS.MIN}` | `2` | Operations per second under which the latency of a disk is not calculated. |
| `{$PCPZFS.DISK.RATIO.MAX}` | `3` | Average threshold for the latency of a disk divided by the median of the similar disks. Accepts the disk name as context. |
| `{$PCPZFS.DISK.RATIO.AWAIT.MIN}` | `20` | Latency, in ms, under which a disk is never called slower than the others. |
| `{$PCPZFS.DISK.AWAIT.MAX.WARN}` | `100` | Warning threshold for the latency of a disk, in ms. Accepts the disk name as context. |
| `{$PCPZFS.ARC.OPS.MIN}` | `100` | Requests per second under which the hit ratio of the ZFS cache is not calculated. |
| `{$PCPZFS.ARC.HIT.MIN.WARN}` | `70` | Warning threshold for the hit ratio of the ZFS cache over 1 hour, in %. |
| `{$PCPZFS.ARC.HIT.USUAL}` | `90` | The alert on the cache needs at least this ratio over the 24 hours before, in %. |
| `{$PCPZFS.BLOCKED.MAX}` | `10` | Average threshold for the number of tasks blocked on disk or network, averaged over 15 minutes. |
| `{$PCPZFS.WRITEBACK.MAX}` | `1M` | Warning threshold for the data being written that never falls under this size for 10 minutes. |
| `{$PCPZFS.MEM.AVAILABLE.MIN}` | `5` | Average threshold for the available memory, in %. |
| `{$PCPZFS.ALLOCSTALL.MAX}` | `10` | Warning threshold for the direct memory reclaims per second, over 10 minutes. |
| `{$PCPZFS.SLAB.MAX.WARN}` | `25` | Warning threshold for the memory of the kernel itself, in % of the RAM, for 1 hour. |
| `{$PCPZFS.RPC.ERRORS.MAX}` | `0.1` | Warning threshold for the refused RPC requests per second, over 5 minutes. |
| `{$PCPZFS.NFS.STALE.MAX}` | `1` | Warning threshold for the stale NFS file handles per second, over 10 minutes. |
| `{$PCPZFS.TCP.OUT.MIN}` | `100` | Segments sent per second under which the share of retransmissions is not calculated. |
| `{$PCPZFS.TCP.RETRANS.MAX}` | `5` | Warning threshold for the retransmitted TCP segments, in % over 10 minutes. |
| `{$PCPZFS.IF.NOT_MATCHES}` | `^(lo\|(docker\|br-\|veth\|virbr\|tap\|fw\|bonding_masters).*)$` | Network interfaces to ignore. |
| `{$PCPZFS.IF.ERRORS.MAX}` | `0.1` | Warning threshold for the network errors per second, over 10 minutes. Accepts the interface name as context. |
| `{$PCPZFS.IF.DROPS.MAX}` | `10` | Warning threshold for the dropped packets per second, over 10 minutes. Accepts the interface name as context. |
| `{$PCPZFS.IF.UTIL.MAX}` | `90` | Warning threshold for the utilization of a network interface, in % over 15 minutes. Accepts the interface name as context. |
| `{$PCPZFS.SMART.TEMP.MAX.CRIT}` | `60` | High threshold for the temperature of a disk, in °C. |
| `{$PCPZFS.SMART.NODATA}` | `15m` | Time without SMART values of a disk, read within the last day, before the alert. |

## Tested

- Every added alert was fired and closed on a disposable Zabbix 8.0 server, with simulated answers of the plugin.
- The thresholds were compared with 30 days of history and one day of PCP archives of a real server. **The extra profile was not read by a real
  agent yet.** The failures themselves (slow disk, refused requests, lost packets...) were only simulated.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` instead of
`tools/live_test.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .   # about 20 minutes
```

## License

MIT — see [`LICENSE`](LICENSE).
