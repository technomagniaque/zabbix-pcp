# Changelog

## 7.0-2 (2026-12-24)

- Corrected: "No fast data from agent" and "No slow data from agent" never fired. `nodata()` read the raw document, which keeps no history, and Zabbix 8.0 cannot evaluate it. It now reads `zfs.arc.size` and `zfs.pool.size`.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version.

## 7.0-1 (2026-11-19)

- Initial public release (Zabbix 7.0 / 7.4 / 8.0 compatible).
- Two UserParameter master items (`nas.telemetry[fast]` at `1s`, `nas.telemetry[slow]` at `30s`) backed by portable POSIX `sh` + `awk` collector (`files/nas-telemetry.sh`) configured via `/etc/default/zabbix-telemetry`.
- 26 dependent items covering ZFS ARC/L2ARC, ZFS pool capacity/health/I/O, RDMA link state, active SMB / NFS-RDMA / WebUI connections and SMB / NFS / application systemd services.
- `DISCARD_UNCHANGED_HEARTBEAT` on all slow items, dedicated valuemaps, 3 graphs, overview dashboard and `nodata`-chained triggers (max severity `HIGH`).
- Macro-driven history (`60d`) and trends (`1095d`) retention.
