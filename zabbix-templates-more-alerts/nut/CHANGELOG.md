# Changelog

## 7.0-1 (2026-12-24)

- First extended alerts version, generated from the standard version 7.0-1: same items and keys, 28 added alerts.
- 8 added items, all computed from the document of the exporter: nothing more to poll.
- `files/zabbix-nut-exporter` 1.1.0: number of `upsmon` clients of each device (`GET NUMLOGINS`, read-only). Optional, and accepted by the standard template.
- Items computed by a script became unsupported when a device or its server stopped answering, because Zabbix ignores `error_handler` on a JavaScript step: the value is now discarded. The six alerts that read the battery flag with another measurement no longer stay silent when only `ups.status` is missing.
