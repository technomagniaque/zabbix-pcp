# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/linux-zfs-nas/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes | the same, with two [corrections](#changed-alerts) |
| Added alerts | — | 32 (29 on the host, 3 on every discovered pool) |
| Added items | — | 20, plus 1 per pool |
| Changes on the monitored host | — | none for 16 of the added alerts; the other 16 need one script and one agent file |
| Suits | storage already watched by other tools | storage server that others depend on |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

"Seen in production" means that this situation happened without an alert on a host that used the standard version, or that its
alert could not tell it. The other alerts cover failures the template can measure but that were not observed; their thresholds
for errors, slow requests, duration and growth are not based on real failures.

## Added alerts that need nothing on the host

They use native agent keys or items of the standard version.

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| ZFS pool {#POOL}: Suspended or faulted, data is unavailable | DISASTER | immediately | Everything that uses the pool hangs, and so do `zpool` commands; the kernel still tells the state | Disk controller or power lost |
| ZFS pool {#POOL}: No longer imported | HIGH | 5m | The pool is gone although ZFS works | Pool not imported after a change of disks |
| ZFS pool {#POOL}: Degraded | HIGH | immediately | The standard version watches a single pool | Failed disk in a second pool |
| NFS: The server is active but no longer listens | HIGH | 2m | The service looks healthy, clients hang | NFS server without a listener |
| NFS: RDMA listener is gone, clients cannot use NFS over RDMA | HIGH | 2m, if seen within 7d | RDMA is often added after the server starts, and that step can fail | Network card ready too late at boot |
| SMB: The server is active but no longer listens on port {$LZFS.SMB.PORT} | HIGH | 2m | The service looks healthy, clients cannot connect | SMB server that failed to open its port |
| NFS/RDMA: All clients have disconnected | WARNING | 10m, with a client within 1d | At least one client was always connected during the 13 days measured | Link or switch lost |
| ZFS pool: Raw free space exhausted in less than {$LZFS.FULL.TIME.HIGH} at the current pace | HIGH | 7d, over the last 7 and 2 days | Only while the usable space below is unknown | Runaway backup |
| ZFS pool: Raw free space exhausted in less than {$LZFS.FULL.TIME.AVG} at the current pace | AVERAGE | 30d, over the last 7 and 2 days | Same, earlier. On a real server the estimate went from more than 100 days to 31 in five days | **Seen in production**: pool at 96% that fills up faster and faster, behind an alert open at 90% for weeks |
| ZFS pool: Unusual growth (>{$LZFS.POOL.GROWTH.MAX}% of the pool in 24h) | WARNING | 3% of the pool in 24h | The highest growth measured was 0.6% | Runaway log, files encrypted by malware |
| ZFS pool: Free space is fragmented (>={$LZFS.POOL.FRAG.MAX.WARN}% for 1h) | WARNING | 50% for 1h | Writes become slow. 30 to 37% was measured on a pool 96% full | Pool full for too long |
| ZFS ARC: Writes are delayed because memory is short | AVERAGE | 1, stays open 1h | Comes just before the kernel kills a process. The counter stays at 0 in normal use | Memory leak on the storage server |
| ZFS ARC: Cache squeezed out by other programs (target under {$LZFS.ARC.TARGET.MIN.WARN}% for 30m) | WARNING | target under 10% of the maximum and free memory under 5%, for 30m | The hit ratio does not show it: it never went below 96% (hourly average) | Same, earlier |
| ZFS event daemon (zed) is not running | WARNING | 10m | No hot spare is started, no e-mail is sent | Disabled service |
| ZFS NAS telemetry: Native items have no data | WARNING | 10m | The alerts above would be blind | Agent that denies `vfs.file.*` |
| ZFS NAS telemetry: Disks, scrub and usable space are not monitored (nas.zpool.status missing) | INFO | 10m | States what is not watched | — |

## Added alerts that need nas.zpool.status

They need `files/nas-zpool-status.sh` and `files/21-nas-zpool-status.conf` on the host, and OpenZFS 2.3 or later. Device alerts give
the name of the devices in the event name, hence in the notification.

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| ZFS pool: Files are damaged (permanent data errors) | HIGH | 1 | Data is lost and must be restored | Errors on a pool that has no redundancy left |
| ZFS pool: The last scrub found errors it could not repair | HIGH | 1 for 2m | Errors were found but no damaged file is listed (any more) | Same |
| ZFS pool: Repeated device errors (>={$LZFS.ERRORS.MAX.HIGH} in {$LZFS.EVENT.WINDOW}) | HIGH | 10 in 1h | The disk is about to be dropped | Failing disk or cable |
| ZFS pool: A device failed or is missing | AVERAGE | 1 | Names the device. A failed spare, log or cache leaves the pool ONLINE and shows nowhere else | Disk lost |
| ZFS pool: New read or write errors on a device | AVERAGE | 1, stays open 1h | First sign of a failing disk | Same, earlier |
| ZFS pool: New checksum errors on a device | AVERAGE | 1, stays open 1h | A disk, a cable or memory changes data silently | Same, earlier |
| ZFS pool: A device answers very slowly (>{$LZFS.SLOW.IO.MAX.WARN} slow requests in {$LZFS.EVENT.WINDOW}) | WARNING | 10 requests over 30s in 1h | Often comes before a failure | Same, earlier |
| ZFS pool: Usable space is almost exhausted (<{$LZFS.USABLE.MIN.HIGH}%) | HIGH | 2% | Raw free space ignores parity and reservations | **Seen in production**: 1,096 GB free according to `zpool list`, about 430 GB for the datasets |
| ZFS pool: Full in less than {$LZFS.FULL.TIME.HIGH} at the current pace | HIGH | 7d, over the last 7 and 2 days | Time to act before writes fail | Runaway backup |
| ZFS pool: Full in less than {$LZFS.FULL.TIME.AVG} at the current pace | AVERAGE | 30d, over the last 7 and 2 days | Time to order disks | Same as the raw estimate above |
| ZFS pool: No complete scrub for more than {$LZFS.SCRUB.AGE.AVG}, or never | AVERAGE | 75d | Hidden errors prevent a rebuild when a disk fails | Monthly job lost |
| ZFS pool: Last complete scrub is old (>{$LZFS.SCRUB.AGE.WARN}) | WARNING | 40d | One monthly scrub was missed (at most 35 days apart) | Same, earlier |
| ZFS pool: Scrub paused or cancelled for {$LZFS.SCAN.PAUSED.MAX} | WARNING | 1d | The check did not finish | Scrub paused and forgotten |
| ZFS pool: Scrub or resilver takes too long (>{$LZFS.SCAN.DURATION.MAX}) | WARNING | 48h | 14 hours were measured for 31 TB | Slow, failing disk |
| ZFS pool: Resilver in progress, redundancy is reduced | WARNING | immediately | Another failure may lose the pool | Disk replaced by a spare |
| ZFS NAS telemetry: Detailed pool status stopped arriving | WARNING | 10m | The alerts of this table would be blind | Hung `zpool` command |

## Changed alerts

| Alert | Change | Why |
|---|---|---|
| ZFS NAS telemetry: No fast data from agent | `nodata()` reads `zfs.arc.size` instead of `nas.telemetry[fast]` | The master item keeps no history, so Zabbix 8.0 reports "item history is disabled" and **the alert never fires**. Seen in production |
| ZFS NAS telemetry: No slow data from agent | `nodata()` reads `zfs.pool.size` instead of `nas.telemetry[slow]` | Same |

When a host moves from the standard version, its two old "No ... data from agent" alerts stay on it: delete them by hand.

## One failure, sometimes two alerts

- A failed disk raises "ZFS pool is not ONLINE" (*High*, standard version) and "A device failed or is missing" (*Average*, which names
  the disk). Notifications on *High* and above are sent once.
- If that disk also returned errors, "Repeated device errors" (*High*) can open as well. A failed disk hides no error alert on purpose:
  errors on another disk matter most when redundancy is already reduced.
- A suspended pool raises the *Disaster* alert and usually "ZFS pool is not ONLINE".

An alert of severity *Average* or higher never depends on another data source: if one collector stops, the other still warns.

## What this template cannot see

- **Disk, error, scrub and usable space alerts of a second pool**: `nas.zpool.status` reads the pool set in
  `/etc/default/zabbix-telemetry`. Other pools only have the three alerts of the first table that name `{#POOL}`.
- A sequential rebuild (`zpool replace -s`, dRAID): the disk is reported, the progress is not.
- SMART values and disk temperature: use *SMART by Zabbix agent 2*.
- A dataset limited by its own quota.
- The time of the last scrub when a resilver came after it: a complete resilver counts as a scrub.
