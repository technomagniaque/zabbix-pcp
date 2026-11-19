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

## License

MIT — see [`LICENSE`](LICENSE).
