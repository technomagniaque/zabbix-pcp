# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/qnap-qts/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 24 | the same, with the same thresholds; 4 of them stay silent when a more precise alert applies |
| Added alerts | — | 37 |
| Added items | — | 2, computed from the walks that the standard version already does: **no more request to the NAS** |
| To configure | nothing | nothing; [some macros](README.md#adapt-it-to-your-nas) if an alert does not suit your NAS |
| Suits | a NAS watched among others, few alerts wanted | the NAS that holds the only copy of something, or the backups |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

No threshold comes from the history of a real NAS: they come from the standard version, from the meaning of the values and from usual practice.
Adapt them with the macros after some normal days.

## Disks

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Disk #{#DISK.ID} ({#DISK.MODEL}): Has disappeared | HIGH | no status for 15m, or bay shown as empty (`--`), while the NAS answers | Zabbix disabled the items of a lost disk, without a word | Dead disk, bad contact |
| Disk #{#DISK.ID} ({#DISK.MODEL}): Status tells of a problem | AVERAGE | status text with a word such as "abnormal" or "error", SMART state still good | The standard version reads this text and has no alert on it | Disk rejected by QTS |
| SMART [{#SMART.DISK}] {#SMART.NAME}: Sectors cannot be read | AVERAGE | 1 sector (attribute 197) | The status of the attribute stays "Good" until its limit, far too late | Rebuild that fails on the last good disk |
| SMART [{#SMART.DISK}] {#SMART.NAME}: Disk is wearing out | AVERAGE | attributes 5 and 187 have grown within 7 days | Same | Disk that dies slowly |
| SMART [{#SMART.DISK}] {#SMART.NAME}: Many sectors were already replaced | WARNING | 50 sectors (attribute 5) | A disk that was already worn when monitoring started | Old disk kept in use |
| SMART [{#SMART.DISK}] {#SMART.NAME}: Transfer errors between the disk and the NAS | WARNING | 10 new errors within 24h (attribute 199) | Looks like a bad disk, but is a contact | Dirty connector, failing backplane |
| SMART [{#SMART.DISK}] {#SMART.NAME}: SSD is near the end of its life | INFO | 10% left (attributes 177, 202, 231, 233) | *Information*: [not verified on a real NAS](#not-verified-on-a-real-nas) | Two SSDs of a RAID 1 worn out together |
| SMART data is no longer read | WARNING | nothing for 1h, readable within 7 days | Every SMART alert is blind and nothing tells it | SMART service that hangs |
| Disk #{#DISK.ID} ({#DISK.MODEL}): Has been replaced | INFO | new serial number, closes within a day | Explains a change, or shows one that nobody made | Disks put back in the wrong bays |
| Disk perf #{#PERF.BLV}: Much slower than the last 7 days | INFO | 5 times the average, for 1h | A dying disk is slow before SMART says a word. *Information*: the unit is unknown | Slow disk |

## RAID groups, pools and volumes

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Disks, RAID and volumes are no longer reported | HIGH | nothing for 10m while the NAS answers | Every storage alert is blind and nothing tells it | Storage service that hangs |
| RAID #{#RAID.ID} ({#RAID.DEV}): Has disappeared | HIGH | no status for 15m while the NAS answers | A lost group is no longer discovered, so it had no alert | Two disks lost, expansion unit cut |
| RAID #{#RAID.ID} ({#RAID.DEV}): Rebuild or synchronization takes too long | WARNING | never "Ready" for 48h | "Synchronizing" is a normal state for the standard version | Rebuild stuck on a bad sector |
| Pool #{#POOL.ID}: Has disappeared | HIGH | no status for 15m while the NAS answers | Same as the RAID group | Same |
| Pool #{#POOL.ID}: Will soon be full | HIGH | less than 7 days at the pace of the last 7 days and of the last 2 days | The standard alerts look at the percentage, not at the speed | Snapshots that fill the pool |
| Volume {#VOL.NAME}: Has disappeared | HIGH | no state for 15m while the NAS answers | Same as the RAID group | Volume deleted or lost |
| Volume {#VOL.NAME}: Data cannot be used normally | HIGH | locked, not mounted, read-only, failed, for 5m | The standard version reads this state and has no alert on it | Encrypted volume still locked after a restart: backups stopped for days |
| Volume {#VOL.NAME}: Unusual state | WARNING | another state than normal, for 1h | Same | File system check that never ends |
| Volume {#VOL.NAME}: Will soon be full | HIGH | less than 7 days, as for the pool | 80% free can be gone in a week, 14% can last for years | Backup job that keeps every version |
| Volume {#VOL.NAME}: Will be full within weeks | WARNING | less than 30 days | Time to order disks | Same |
| Volume {#VOL.NAME}: Unusual growth | WARNING | 10% of the size written within 24h | Shows the day it happens | Runaway backup, files encrypted by malware |
| Volume {#VOL.NAME}: Much data was deleted | WARNING | 20% of the size freed within 24h | More free space never opened an alert | Backups deleted by mistake or by an attack |

## The NAS

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| NAS keeps restarting | HIGH | 3 restarts in 24h | Each restart is only a *Warning*, closed after 10 minutes | Failing power adapter |
| Enclosure #{#SNMPINDEX} ({#ENC.MODEL}): Has disappeared | HIGH | no temperature for 15m while the NAS answers | Same as the disk | Expansion unit without power |
| No SNMP data although the NAS answers to ping | AVERAGE | 15m without the uptime, while the ping answers | The standard alert is a *Warning* and says nothing when the availability is unknown | SNMP switched off by an update, NAS that hangs |
| FAN #{#FAN.IDX}: Has disappeared | AVERAGE | no state for 15m while the NAS answers | Same as the disk | Dead or unplugged fan |
| PSU #{#PSU.IDX}: Has disappeared | AVERAGE | same | Same | Redundancy lost |
| PSU #{#PSU.IDX}: State changes again and again | AVERAGE | 4 changes in 24h | Each change closes on its own | Loose power cable |
| FAN #{#FAN.IDX}: Has stopped | WARNING | 0 rpm for 10m, it turned within 7 days, state still normal | The standard alert trusts the state only | Blocked fan |
| Enclosure #{#SNMPINDEX} ({#ENC.MODEL}): Hotter than the last 7 days | WARNING | 8°C above the average, for 1h | A NAS that runs at 40°C can reach 58°C without a word | Blocked air inlet |
| CPU utilization is far above the last 7 days | WARNING | 40 points above the average, for 2h | The standard threshold is 90% | Coin miner, files being encrypted |
| Processor, memory and network are no longer read | WARNING | 15m without the fast walk, while the slow one works | Their alerts are blind and nothing tells it | Walk longer than the SNMP timeout |
| Packets are lost again and again | WARNING | some packets lost in 20 readings out of 1h | The standard alert needs 5 bad minutes in a row | Bad cable |
| QTS version has changed | INFO | new system description, closes within a day | Explains a restart, or shows an update that nobody made | Automatic update that breaks a backup job |

## Network

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Interface {#IFNAME}: Link keeps going down and up | WARNING | 6 changes in 1h | Each cut closes on its own | Damaged cable |
| Interface {#IFNAME}: Link is slower than before | WARNING | below the best speed of 7 days, for 15m | A slow link still looks up | 100 Mbit/s instead of 1 Gbit/s: backup not finished in the morning |
| Interface {#IFNAME}: Frames are damaged | WARNING | 2 per second on average over 15m | The standard version counts them without an alert | Bad cable |

## Alerts that can open without a fault

| Alert | When | What to do |
|---|---|---|
| "Low free space" and "Critical free space" of a **pool** (standard version) | A pool given entirely to thick volumes has no free space by design | Set `{$QNAP.POOL.FREE.WARN}` and `{$QNAP.POOL.FREE.CRIT}` to `0` on the host, and trust the alerts of the volumes |
| "Has disappeared" | A part removed on purpose | Close it by hand; forgotten after 7 days |
| FAN "Has stopped" | QTS may stop a fan when the NAS is cool | `{$QNAP.FAN.STOP.CONTROL:"<number>"}` = `0` |
| "Disk is wearing out", "Transfer errors" | The NAS numbers the attributes of all its disks one after the other: when a disk is added or removed, a number can move to another attribute | Close it by hand after the change |
| "SMART data is no longer read" | Disks that sleep, on a NAS that then gives no SMART data | Disable the alert on the host |
| "Unusual growth", "Much data was deleted" | Large copy, large cleanup, old snapshots that expire | Close it by hand, or raise the macro for this volume |
| "CPU utilization is far above…", "Hotter than…", "Much slower than…" | RAID synchronization, first backup, indexing, start of summer | Nothing: they close when the work ends, or within some days |
| "Rebuild or synchronization takes too long" | Very large disks | Raise `{$QNAP.RAID.SYNC.MAX}` |
| "NAS keeps restarting" | The uptime is the one of the SNMP service: changing its settings restarts it | Nothing |

**Several alerts for one cause.** A dead disk opens "Has disappeared" (which disk) and the RAID alert (which data is without protection). A lost expansion unit opens one alert for each
enclosure, disk, RAID group, pool and volume that went with it: Zabbix has no dependency between the objects of different discovery rules. Start with the enclosure.

## Changed behaviour

| Object | Change | Why |
|---|---|---|
| Disk, RAID group, pool, volume, enclosure, fan or power supply that leaves its table | Its items stay for 7 days instead of being disabled at once | Otherwise the loss switches off its own alert |
| Memory utilization, free space in % of a pool or volume | Computed from the SNMP walk itself instead of a separate calculated item; left out when the size is 0 | The calculated item was in error until the first walk, and when a locked volume has a size of 0: its alerts were then in the unknown state |
| Speeds and temperatures of -1 ("not measured") | Left out | They made the item unsupported |
| Disk status text | `--` (empty bay) is left out; kept every 5 minutes instead of every hour | Needed to see within 15 minutes that a disk is gone |
| "Has been restarted", "No SNMP data collection", "Low free space" of a pool or volume | Wait for the more precise alert | One cause raises one alert |

## Not verified on a real NAS

The objects of this template were read on one small NAS with one healthy disk (QTS 5.2). What was never seen:

| What | Consequence |
|---|---|
| The texts of a faulty disk or volume | The alerts look for words (`{$QNAP.DISK.STATUS.BAD}`, `{$QNAP.VOLUME.STATE.BAD}`). A text without any of them opens nothing for a disk, and "Unusual state" for a volume |
| SMART attributes of an SSD | "SSD is near the end of its life" is an *Information* |
| The unit of the latency | "Much slower than the last 7 days" is an *Information* |
| A bay that becomes empty | Both known ways are handled: the row disappears, or it shows `--` |
| Expansion units, redundant power supplies, QuTS hero | Same objects, not tried |

## What this template cannot see

- **Whether a backup job succeeded**: QTS does not give it by SNMP. Let the backup software tell it, or watch the age of a file on the share.
- Snapshots, and the date of the last RAID scrub.
- A NAS that is switched off on purpose every night opens "Unavailable by ICMP ping": use a maintenance period.
