# Linux ZFS Storage and File Services by Zabbix agent, extended alerts

Zabbix template (export `7.0`) for a Linux ZFS storage and file server, that tells you when a disk, the pool, a scrub, free space, NFS or
SMB goes wrong. It is the [standard template](../../zabbix-templates/linux-zfs-nas/) with the same items and keys and **32 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## What works without the new script, and what needs it

| | Host set up for the standard version | With `nas.zpool.status` added |
|---|---|---|
| Alerts of the standard version | yes | yes |
| Pool suspended, degraded or gone, for **every** pool | yes | yes |
| NFS, NFS over RDMA or SMB that no longer listens, clients gone | yes | yes |
| Memory shortage, cache squeezed out, `zed` stopped | yes | yes |
| Unusual growth, fragmentation | yes | yes |
| Estimated date of a full pool | yes, from **raw** free space (too optimistic) | yes, from **usable** space |
| Usable space almost exhausted | no | yes |
| Failed or missing disk, spare, log or cache, **by name** | no | yes |
| Read, write and checksum errors, slow disks, damaged files | no | yes |
| Scrub old, failed, stuck, paused or cancelled; resilver | no | yes |
| Total of the added alerts | **16** | **32** |

Without the script, the item "ZFS pool: Get detailed status" is *not supported* and an *Information* alert says what is not watched.

## Requirements

- Zabbix server 7.0 or later, Zabbix agent or agent 2 (6.0 or later) on a Linux host with OpenZFS.
- The collector of the standard version (`files/nas-telemetry.sh`, unchanged).
- Added items use the native keys `vfs.file.contents`, `vfs.file.regexp`, `vfs.dir.get`, `net.tcp.listen` and `proc.num`. If the agent uses
  `AllowKey` / `DenyKey`, allow them.
- For `nas.zpool.status`: **OpenZFS 2.3 or later** (`zpool status -j`) and `flock` (util-linux). Nothing runs as root and nothing is written.

## Installation

1. Install the collector and its configuration as for the [standard version](../../zabbix-templates/linux-zfs-nas/README.md#quick-start).
2. Recommended: add the detailed pool status.

```bash
sudo install -m 0755 -o root -g root files/nas-zpool-status.sh /usr/local/bin/nas-zpool-status.sh
# Zabbix agent 2 (for the first generation agent, use /etc/zabbix/zabbix_agentd.d/ and restart zabbix-agent)
sudo install -m 0644 -o root -g root files/21-nas-zpool-status.conf /etc/zabbix/zabbix_agent2.d/21-nas-zpool-status.conf
sudo -u zabbix /usr/local/bin/nas-zpool-status.sh
sudo systemctl restart zabbix-agent2
```

3. Import `template_linux_zfs_nas_zabbix_agent.yaml` and link it to the host.

To go back, remove these two files and restart the agent: the other alerts keep working.

The answer of `zpool status` contains the serial numbers of the disks. Zabbix reduces it on arrival and stores only counters, states, and the
name of devices with a problem.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$LZFS.INTERVAL.STATUS}` | `1m` | Polling interval of nas.zpool.status (devices, errors, scrub, usable space). |
| `{$LZFS.EVENT.WINDOW}` | `1h` | How long an alert on an error counter stays open after the last increase. |
| `{$LZFS.NODATA.NATIVE}` | `10m` | Window without data from the native /proc items before raising a WARNING trigger. |
| `{$LZFS.NODATA.POOL}` | `5m` | Window without the state of a discovered pool before raising a HIGH trigger. |
| `{$LZFS.NODATA.STATUS}` | `10m` | Window without data from nas.zpool.status before saying so. |
| `{$LZFS.ERRORS.MAX.HIGH}` | `10` | High threshold for new read, write and checksum errors of the pool within {$LZFS.EVENT.WINDOW}. |
| `{$LZFS.SLOW.IO.MAX.WARN}` | `10` | Warning threshold for new disk requests slower than 30s (zio_slow_io_ms) within {$LZFS.EVENT.WINDOW}. |
| `{$LZFS.SCRUB.AGE.WARN}` | `40d` | Warning threshold for the time since the last complete scrub. A monthly scrub is at most 35 days old. |
| `{$LZFS.SCRUB.AGE.AVG}` | `75d` | Average threshold for the time since the last complete scrub (two monthly scrubs missed). |
| `{$LZFS.SCAN.DURATION.MAX}` | `48h` | Warning threshold for the duration of a scrub or a resilver. |
| `{$LZFS.SCAN.PAUSED.MAX}` | `1d` | Warning threshold for the time a scrub stays paused or cancelled. |
| `{$LZFS.USABLE.MIN.HIGH}` | `2` | High threshold (%) for the space that datasets can still use. |
| `{$LZFS.FULL.TIME.AVG}` | `30d` | Average threshold for the estimated time before the pool is full. |
| `{$LZFS.FULL.TIME.HIGH}` | `7d` | High threshold for the estimated time before the pool is full. |
| `{$LZFS.POOL.GROWTH.MAX}` | `3` | Warning threshold (% of the pool size) for the space allocated within 24h. |
| `{$LZFS.POOL.FRAG.MAX.WARN}` | `50` | Warning threshold (%) for free space fragmentation over 1h. |
| `{$LZFS.ARC.TARGET.MIN.WARN}` | `10` | Warning threshold (% of the maximum) for the ARC target size over 30m, when memory is also short. |
| `{$LZFS.ARC.FREE.MIN.WARN}` | `5` | Free memory seen by ZFS (% of the ARC maximum) under which memory is considered short. |
| `{$LZFS.SMB.PORT}` | `445` | TCP port on which the SMB server must listen. |
| `{$LZFS.SEEN.WINDOW}` | `7d` | NFS over RDMA is expected if it was seen within this period. |

Keep every `{$LZFS.NODATA.*}` window at least twice as long as `{$LZFS.HEARTBEAT}`, and `{$LZFS.NODATA.STATUS}` several times
`{$LZFS.INTERVAL.STATUS}`. `{$LZFS.HISTORY.SLOW}` must be longer than `{$LZFS.SEEN.WINDOW}` and than the 7 days used by the estimates.

The estimated date of a full pool starts after one day of data. It uses the pace of the last 7 days **and** of the last 2 days, and an alert
needs both:

| What happens | Alert "full in less than..." |
|---|---|
| The pool fills up steadily | Opens when the estimate goes below 30 days, then 7 days |
| Much space is freed at once | Closes within about 3 hours |
| The pool fills up again | Opens again when both estimates are short |
| The growth stops, nothing is freed | Closes within 2 days |
| A little space is freed, the growth goes on | Stays open |
| One large copy | May open, closes within 2 days |

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

The disk failures used by the tests are built from the source code of OpenZFS, not recorded on a broken pool: see `tools/samples/`.
To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers). On the same server,
`tools/live_forecast.py` plays the cases of the table above.

## License

MIT — see [`LICENSE`](LICENSE).
