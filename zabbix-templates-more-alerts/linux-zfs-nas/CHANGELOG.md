# Changelog

## 7.0-1 (2026-12-24)

- First extended alerts version, generated from the standard version 7.0-1: same items and keys, 32 added alerts.
- 7 added items and the discovery of every imported pool with native agent keys or existing data: nothing to install.
- `files/nas-zpool-status.sh` and its key `nas.zpool.status`: devices, errors, scrub, resilver and usable space (13 items). Optional.
- The two "No ... data from agent" alerts read an item that keeps its history, so Zabbix 8.0 can evaluate them.
