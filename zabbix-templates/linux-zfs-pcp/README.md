# Linux ZFS and Storage PCP Telemetry by Zabbix agent 2

Production-ready Zabbix template (**7.0 / 7.4 / 8.0**) for monitoring Linux ZFS storage servers via Performance Co-Pilot (PCP) using the generic native Go Zabbix Agent 2 external plugin (`zabbix-agent2-plugin-pcp`).

## Key Features

- **Zero Python `pcp2zabbix`, zero Zabbix Trapper, zero custom `/etc/pcp/derived` files**: connects persistently to `pmcd` over the local Unix socket (`local:`) via `libpcp.so.3` and executes a single atomic `pmFetchHighRes()` per poll (`0` forks/s, ~5 MB RAM).
- **Generic & future-proof**: `zabbix-agent2-plugin-pcp` works with **any present and future PCP PMDA** (`zfs`, `smart`, `linux`, `zswap`, `infiniband`, `lmsensors`, `openmetrics`, custom PMDAs) via profile files (`/etc/zabbix/pcp-profiles/*.metrics`) or direct PMNS prefixes (`pcp.fetch[prefix.]`) without recompiling.
- **Complete storage & kernel telemetry**:
  - **1s fast profile** (`pcp.fetch[zfs-fast]`): scheduler runnable/blocked/pswitch/sysfork, dirty/writeback memory, TCP listen drops/overflows and states, ZFS pool read/write IOPS, throughput and await latency, ZIL commits, zfetch prefetch hit ratio, ARC throttle/deleted, NFSv4 & RPC calls/errors, per-NUMA-node CPU user/sys.
  - **30s slow profile** (`pcp.fetch[zfs-slow]`): kernel slab/pagetables/anon/shmem/corrupthardware, OOM kills, kswapd scan/steal & allocstall, VFS inodes/dentries, ZFS ARC c/p/MRU%/MFU%/overhead, dbuf cache, ABD scatter, Zswap, SATA/SAS SMART attributes, and **automatic discovery & health monitoring of all active PMDAs** (`pcp.pmda.list`).
- **3-tier retention defaults**: `60d` history (`{$PCPZFS.HISTORY.FAST}`, `{$PCPZFS.HISTORY.SLOW}`) and `1095d` trends (`{$PCPZFS.TRENDS}`).

## Deployment

1. Build `zabbix-agent2-plugin-pcp` on a build workstation (never install compilers on critical servers).
2. Install on target host:
   - Binary: `/usr/local/libexec/zabbix-agent2-plugins/zabbix-agent2-plugin-pcp` (`0755`)
   - Config: `/etc/zabbix/zabbix_agent2.d/plugins.d/pcp.conf`
   - Profiles: `files/zfs-fast.metrics` and `files/zfs-slow.metrics` into `/etc/zabbix/pcp-profiles/`
3. Restart `zabbix-agent2`, import `template_linux_zfs_pcp_agent2.yaml`, and link to the ZFS host.

## Additional macros

Template macros not documented elsewhere in this file:

| Macro | Default | Description |
| --- | --- | --- |
| `{$PCPZFS.INTERVAL.FAST}` | `1s` | Polling interval for fast PCP metrics. |
| `{$PCPZFS.INTERVAL.SLOW}` | `30s` | Polling interval for slow PCP metrics. |
| `{$PCPZFS.LLD.INTERVAL}` | `1h` | Discovery interval for NUMA, ZFS pools, SMART disks and PMDAs. |
| `{$PCPZFS.NODATA.FAST}` | `60s` | Nodata/failure window for pmcd fast collector. |
| `{$PCPZFS.SMART.CRC.MAX.WARN}` | `0` | Warning threshold for SMART UDMA CRC error increase. |
| `{$PCPZFS.SMART.OFFLINE.MAX.CRIT}` | `0` | Disaster threshold for SMART offline uncorrectable sectors. |
| `{$PCPZFS.SMART.PENDING.MAX.CRIT}` | `0` | High threshold for SMART current pending sectors. |
| `{$PCPZFS.SMART.REALLOC.MAX.CRIT}` | `0` | High threshold for SMART reallocated sectors. |
| `{$PCPZFS.SMART.TEMP.MAX.WARN}` | `50` | Warning threshold for SATA/SAS disk temperature (C). |
| `{$PCPZFS.TCP.LISTENDROPS.MAX.WARN}` | `1` | Warning threshold for TCP listen drops/s. |
| `{$PCPZFS.ZFS.POOL.STATE.OK}` | `1` | Expected pmdazfs zfs.pool.state code for ONLINE (1 on Linux ZFS). |
| `{$PCPZFS.ZFS.THROTTLE.MAX.WARN}` | `0` | Warning threshold for ZFS ARC memory throttle/s. |

