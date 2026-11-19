# Linux ZFS Storage and File Services by Zabbix agent

Production Zabbix template (export `7.0`, compatible with Zabbix **7.0**, **7.4** and **8.0**) for monitoring a Linux ZFS storage and file server (ARC, L2ARC, pool capacity/health/I/O, RDMA link, SMB, NFS/RDMA and application WebUI connections and systemd units) without installing any extra daemon on the storage host.

## Highlights

- **Zero new daemon on the NAS**: relies on two lightweight `UserParameter` master items (`nas.telemetry[fast]` at `1s` and `nas.telemetry[slow]` at `30s`) backed by a portable POSIX `sh` + `awk` script (`files/nas-telemetry.sh`).
- **Site-agnostic configuration**: pool name, RDMA interface, TCP/RDMA ports and systemd units are configured in `/etc/default/zabbix-telemetry` (template provided in `files/zabbix-telemetry.default.example`).
- **26 dependent items**: full coverage of ZFS ARC/L2ARC stats, pool ARC and direct throughput/IOPS, pool size/allocated/free/fragmentation/capacity/health, active SMB / NFS-RDMA / application WebUI connections, RDMA port state and SMB / NFS / application service states.
- **Lean storage footprint**: `DISCARD_UNCHANGED_HEARTBEAT` (`{$LZFS.HEARTBEAT}=1m`) on all slow items and macro-controlled retention (`{$LZFS.HISTORY.FAST}=60d`, `{$LZFS.HISTORY.SLOW}=60d`, `{$LZFS.TRENDS}=1095d`).
- **Structured alerting**: `nodata` triggers on both fast and slow collectors with dependency chains so downstream triggers do not storm when the agent is unreachable; max severity `HIGH`.

## Quick start

1. Install the collector script and configuration on the Linux ZFS host:

```bash
sudo install -m 0755 files/nas-telemetry.sh /usr/local/bin/nas-telemetry.sh
sudo install -m 0644 files/20-nas-telemetry.conf /etc/zabbix/zabbix_agent2.d/20-nas-telemetry.conf
sudo cp files/zabbix-telemetry.default.example /etc/default/zabbix-telemetry
sudo nano /etc/default/zabbix-telemetry
sudo systemctl restart zabbix-agent2
```

2. Verify the collector output locally:

```bash
/usr/local/bin/nas-telemetry.sh fast
/usr/local/bin/nas-telemetry.sh slow
```

3. Import `template_linux_zfs_nas_zabbix_agent.yaml` in Zabbix (*Data collection -> Templates -> Import*) and link it to the host.

## Key Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$LZFS.INTERVAL.FAST}` | `1s` | Polling interval for fast ARC, pool I/O and connection counters |
| `{$LZFS.INTERVAL.SLOW}` | `30s` | Polling interval for slow pool capacity/health, RDMA and service states |
| `{$LZFS.HISTORY.FAST}` | `60d` | History retention for fast (`1s`) items |
| `{$LZFS.HISTORY.SLOW}` | `60d` | History retention for slow (`30s`) items |
| `{$LZFS.TRENDS}` | `1095d` | Trends retention period |
| `{$LZFS.HEARTBEAT}` | `1m` | `DISCARD_UNCHANGED_HEARTBEAT` period on slow items |
| `{$LZFS.NODATA.FAST}` | `30s` | Fast telemetry `nodata` window |
| `{$LZFS.NODATA.SLOW}` | `3m` | Slow telemetry `nodata` window |
| `{$LZFS.POOL.CAP.WARN}` | `80` | ZFS pool capacity warning threshold (%) |
| `{$LZFS.POOL.CAP.CRIT}` | `90` | ZFS pool capacity high threshold (%) |
| `{$LZFS.ARC.HIT.MIN.WARN}` | `80` | ZFS ARC hit ratio warning threshold (% over 15m) |

## Validation

```bash
bash tools/run_checks.sh
```

## License

MIT — see [`LICENSE`](LICENSE).
