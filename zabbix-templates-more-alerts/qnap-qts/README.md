# QNAP QTS by SNMP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for QNAP NAS under QTS. It tells you that a disk, a RAID group, a volume, a fan or the NAS itself has a
problem, and what to do, **before data or backups are lost**. It is the [standard template](../../zabbix-templates/qnap-qts/), with the same items and the same keys,
and **37 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the history, read the
> [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. On the NAS: *Control Panel > Network & File Services > SNMP*. Enable the service for the address of the Zabbix server only, with SNMPv3 if possible.
2. Import `template_qnap_qts_snmp.yaml`.
3. On the host, add an SNMP interface and link the template. A model without a second power supply, without a pool or without SMART data needs no setting.

This version sends **no more request to the NAS** than the standard one.

## Adapt it to your NAS

| Your situation | Macro on the host |
| --- | --- |
| The pool is given entirely to thick volumes, so it has no free space by design | `{$QNAP.POOL.FREE.WARN}` and `{$QNAP.POOL.FREE.CRIT}` = `0` |
| QTS may stop a fan when the NAS is cool | `{$QNAP.FAN.STOP.CONTROL:"1"}` = `0` (number of the fan) |
| A volume receives large copies every day | `{$QNAP.VOLUME.GROWTH.MAX:"DataVol1"}` = `30` (name of the volume) |
| A port is often unplugged | `{$QNAP.IFCONTROL:"eth1"}` = `0` |
| Very large disks: a rebuild lasts for days | `{$QNAP.RAID.SYNC.MAX}` = `96h` |

Other alerts that can open without a fault: [list](COMPARISON.md#alerts-that-can-open-without-a-fault).

## Good to know

- **A backup job that fails is not seen**: QTS does not tell it by SNMP. Watch the backup software too.
- Alerts that compare with the last 7 days need two days of history; the date at which a volume is full needs one day.
- After one very large copy, "Will be full within weeks" can open for some days: the pace includes that copy.
- The NAS numbers the SMART attributes of all its disks one after the other. After a disk was added or removed, close by hand the SMART alerts that make no sense.

## Macros added by this version

The macros of the standard version keep their name and their value: see [its list](../../zabbix-templates/qnap-qts/README.md#additional-macros).

| Macro | Default | Description |
| --- | --- | --- |
| `{$QNAP.CPU.UTIL.RISE}` | `40` | Warning threshold for the CPU utilization of the last 2 hours, in points above the average of the last 7 days. |
| `{$QNAP.DISK.LATENCY.MIN}` | `1000` | Below this latency, in the unit of the NAS (its MIB does not name it), a rise is ignored. |
| `{$QNAP.DISK.LATENCY.RATIO}` | `5` | Threshold for the latency of the last hour: this many times the average of the last 7 days. |
| `{$QNAP.DISK.STATUS.BAD}` | `abnormal\|error\|fail\|fault\|warning\|unplug\|remov\|missing\|lost\|not ` | Regex, without case, of the disk status texts that tell of a problem. |
| `{$QNAP.ENC.TEMP.RISE}` | `8` | Warning threshold for the enclosure temperature of the last hour, in °C above the average of the last 7 days. |
| `{$QNAP.FAN.STOP.CONTROL}` | `1` | Set to 0, with the number of the fan as context, if QTS is allowed to stop this fan when the NAS is cool. |
| `{$QNAP.FULL.TIME.HIGH}` | `7d` | High threshold for the estimated time before a volume or a pool is full. |
| `{$QNAP.FULL.TIME.WARN}` | `30d` | Warning threshold for the estimated time before a volume is full. |
| `{$QNAP.ICMP.LOSS.COUNT}` | `20` | Warning threshold for the number of readings with some lost packets within 1 hour (120 readings with the default interval). Readings without any answer are not counted. |
| `{$QNAP.IF.CHANGES.HOUR}` | `6` | Warning threshold for the link changes of a port within 1 hour. A cut counts for two changes. |
| `{$QNAP.IF.ERRORS.MAX}` | `2` | Warning threshold for the damaged frames of a port, per second, on average over 15 minutes. |
| `{$QNAP.IF.SPEEDCONTROL}` | `1` | Set to 0, with the interface name as context, if a port may become slower than before. |
| `{$QNAP.RAID.SYNC.MAX}` | `48h` | Warning threshold for the duration of a RAID rebuild or synchronization. In hours; at most the history of the item. |
| `{$QNAP.RESTART.COUNT.MAX}` | `3` | High threshold for the number of restarts within 24 hours. |
| `{$QNAP.SMART.CABLE.IDS}` | `^199$` | Regex of the SMART attribute IDs that count transfer errors between the disk and the NAS. |
| `{$QNAP.SMART.CABLE.MAX}` | `10` | Warning threshold for the number of new transfer errors within 24 hours. |
| `{$QNAP.SMART.GROWTH.IDS}` | `^(5\|187)$` | Regex of the SMART attribute IDs that must never grow: reallocated sectors (5), errors that the disk could not correct (187). |
| `{$QNAP.SMART.LIFE.IDS}` | `^(177\|202\|231\|233)$` | Regex of the SMART attribute IDs whose normalized value is the remaining life of an SSD, in %. |
| `{$QNAP.SMART.PENDING.IDS}` | `^197$` | Regex of the SMART attribute IDs that count unreadable sectors waiting for a decision. |
| `{$QNAP.SMART.PENDING.MAX}` | `1` | Average threshold for the number of unreadable sectors. |
| `{$QNAP.SMART.REALLOC.MAX}` | `50` | Warning threshold for the total number of reallocated sectors (attribute 5). |
| `{$QNAP.SSD.LIFE.MIN}` | `10` | Threshold for the remaining life of an SSD, in %. |
| `{$QNAP.VOLUME.DELETED.MAX}` | `20` | Warning threshold for the data deleted from a volume within 24 hours, in % of its size. |
| `{$QNAP.VOLUME.GROWTH.MAX}` | `10` | Warning threshold for the data written to a volume within 24 hours, in % of its size. |
| `{$QNAP.VOLUME.STATE.BAD}` | `^not \|\block\|unmount\|read\|delet\|fail\|error\|inactive\|offline\|corrupt` | Regex, without case, of the volume states in which the data cannot be used normally. "^Ready" is never matched. |
| `{$QNAP.VOLUME.STATE.OK}` | `^(Ready\|Degraded\|Rebuild\|Synchroni[sz])` | Regex, without case, of the volume states without an alert of their own: normal, or already told by the RAID alerts. |

## Tests

```bash
bash tools/run_checks.sh --static-only   # without the option: real import code of Zabbix 7.0, 7.4 and 8.0 (php-cli)
export ZBX_POD=zbx-qnap                  # one new disposable server for each of these three tests
../tools/disposable-zabbix.sh up
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .
../tools/disposable-zabbix.sh run python3 -u -B ../tools/live_defaults.py .
../tools/disposable-zabbix.sh run python3 -u -B tools/run_errors.py .
../tools/disposable-zabbix.sh down
```

- Every added alert was opened, then closed, on a disposable Zabbix 8.0 with the SNMP answers of a simulated NAS. Healthy disks, volumes and ports beside the faulty ones opened nothing.
- A small model was played too: one volume 70% full, a fan that cannot be read, no SMART data, hot, busy, and restarting.
- **This version was not linked to a real NAS yet.** What was never seen on one: [list](COMPARISON.md#not-verified-on-a-real-nas).

## License

MIT, see [`LICENSE`](LICENSE).
