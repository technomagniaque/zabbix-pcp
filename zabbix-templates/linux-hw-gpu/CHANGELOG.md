# Changelog

## 7.0-2 (2026-12-24)

- Corrected: "Collector sequence stalled" fired at every start of the computer, because the first value alone is both the minimum and the maximum. It now needs 2 minutes without progress and a value older than 1 minute.
- Corrected: "No data from collector" never fired (it read an item without history). It now reads the sequence number, after `{$LHW.COLLECTOR.TIME}` (2m), and only while the agent answers: a computer that is switched off raises nothing. New item `vfs.file.exists["{$LHW.EXPORTER.FILE}"]`.
- Corrected: a stopped collector put about 100 items in error, and some stayed there after its return.
- `files/linux-hw-gpu-exporter.service` runs as the user of the agent (`zabbix`): `systemctl` failed with a made-up user, so failed units were never counted. Install the service again to get this correction.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version.

## 7.0-1 (2026-11-19)

- Initial public release (Zabbix 7.0 / 7.4 / 8.0 compatible).
- Persistent pure-Python exporter (`files/linux-hw-gpu-exporter`, 0 forks/s).
- Six LLD rules: AMD GPUs, CPU cores, NVMe drives (with hwmon `temp1_alarm`), extra thermal sensors, physical NIC error counters and RDMA ports.
- Macro-controlled history (`60d`) and trends (`1095d`) retention.
