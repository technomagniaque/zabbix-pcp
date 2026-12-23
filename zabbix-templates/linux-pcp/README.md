# Linux PCP Telemetry by pcp2zabbix

Production Zabbix template (export `7.0`, compatible with Zabbix **7.0**, **7.4** and **8.0**) for high-frequency Linux kernel, scheduler, NUMA, memory/slab/zswap, TCP/softnet, jbd2 and NVMe SMART metrics pushed natively by Performance Co-Pilot (`pcp2zabbix@fast` at `1s`, `pcp2zabbix@slow` at `30s`).

## Highlights

- **100 % hardware-agnostic**: NUMA nodes, NVMe SMART drives and ext4/jbd2 journals are discovered via LLD (`files/pcp-lld-publisher`, native Zabbix Trapper protocol, zero external dependencies).
- **Root-cause fix for NVMe `critical_warning`**: decodes PCP hex strings (`"0x00"`) into integer flags via JavaScript preprocessing.
- **Visible collector health**: monitors `pmcd`, `pcp2zabbix@fast`, `pcp2zabbix@slow` and `nodata` on fast metrics.
- **Macro-controlled retention**: `{$PCP.HISTORY.FAST}=60d`, `{$PCP.HISTORY.SLOW}=60d`, `{$PCP.TRENDS}=1095d`.

## Quick start

```bash
sudo bash files/install.sh
```

Import `template_linux_pcp_pcp2zabbix.yaml` in Zabbix and link it to the host.

## Macros

Complete list of the template macros (default value and description as in the export). All of them can be overridden per host or per template.

| Macro | Default | Description |
| --- | --- | --- |
| `{$PCP.HISTORY.FAST}` | `60d` | History retention period for fast (1s) PCP trapper items. |
| `{$PCP.HISTORY.SLOW}` | `60d` | History retention period for slow (30s) PCP trapper items. |
| `{$PCP.NODATA.FAST}` | `60s` | Window without fast PCP metrics before raising a collector-down alert. |
| `{$PCP.NODATA.SLOW}` | `5m` | Window without exporter health heartbeat before alerting. |
| `{$PCP.NVME.SPARE.MIN.WARN}` | `15` | Warning threshold (%) for NVMe SMART available spare. |
| `{$PCP.NVME.TEMP.MAX.WARN}` | `65` | Warning threshold (°C) for NVMe SMART composite temperature. |
| `{$PCP.NVME.WEAR.MAX.WARN}` | `90` | Warning threshold (%) for NVMe SMART percentage used. |
| `{$PCP.SOFTNET.DROPS.MAX.WARN}` | `1` | Warning threshold (/s) for kernel softnet packet drops. |
| `{$PCP.TCP.LISTENDROPS.MAX.WARN}` | `1` | Warning threshold (/s) for TCP listen drops. |
| `{$PCP.TRENDS}` | `1095d` | Trends retention period (default 3 years). |

## License

MIT — see [`LICENSE`](LICENSE).
