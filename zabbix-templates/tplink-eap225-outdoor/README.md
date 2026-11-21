# TP-Link EAP225-Outdoor by SNMP

Zabbix template (export `7.0`, compatible with Zabbix **7.0**, **7.4** and **8.0**) tailored specifically to the **TP-Link EAP225-Outdoor** (v3, firmware `5.2.3`) using only the real OIDs exposed by the device (`SNMPv2-MIB`, TP-Link EAP enterprise `1.3.6.1.4.1.11863.10.*`, MIB-II `IP/TCP/UDP`, and `IF-MIB::ifTable`).

## Highlights

- **Zero unsupported OIDs**: excludes UCD-SNMP, Host-Resources, and `ifXTable` HC counters absent from EAP225-Outdoor firmware (verified against full 470-OID device walk). Note: CPU and Memory gauges shown in the web UI are not exposed via SNMP by this firmware.
- **Single-walk bulk efficiency**: 1 bulk `walk[...]` at `1s` for all 10 `ifTable` counters across every discovered interface (`eth0`, `br0`, `wifi0`, `wifi1`, `ath0`, `ath10`), 1 bulk `walk[...]` at `1s` for 11 IP/TCP/UDP counters, and 1 bulk `walk[...]` at `30s` for LLD/status.
- **No 32-bit Counter32 wrap**: polling `ifInOctets`/`ifOutOctets` at `1s` prevents 32-bit counter wrap even on a saturated `1000Mbps - FD` Ethernet uplink (~34s minimum wrap time).

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$EAP225.HISTORY.FAST}` | `60d` | History retention period for 1s fast network/protocol counters. |
| `{$EAP225.HISTORY.SLOW}` | `60d` | History retention period for 30s status, metadata and ICMP items. |
| `{$EAP225.ICMP.LOSS.WARN}` | `20` | Warning threshold for ICMP packet loss percentage. |
| `{$EAP225.ICMP.RESPONSE.TIME.WARN}` | `0.15` | Warning threshold for ICMP response time in seconds. |
| `{$EAP225.IF.ERRORS.WARN}` | `2` | Warning threshold (errors/s over 5m) for interface error triggers. |
| `{$EAP225.IF.MATCHES}` | `^.*$` | Regex of interface names to include in IF-MIB discovery. |
| `{$EAP225.IF.NOT_MATCHES}` | `^(lo\|sit0)$` | Regex of loopback/tunnel interface names excluded by default. |
| `{$EAP225.IFCONTROL}` | `1` | Enable Link down trigger on discovered interfaces (1=enabled, 0=disabled). |
| `{$EAP225.INTERVAL.FAST}` | `1s` | Polling interval for interface and IP/TCP/UDP counters (prevents 32-bit wrap at 1 Gbps). |
| `{$EAP225.INTERVAL.SLOW}` | `30s` | Polling interval for system metadata, wireless client count and interface status. |
| `{$EAP225.SNMP.TIMEOUT}` | `5m` | Evaluation window for the SNMP availability trigger. |
| `{$EAP225.TRENDS}` | `1095d` | Trends retention period for numeric metrics. |

## Zabbix Template Guidelines Compliance

| Directive | Status / Deviation |
| --- | --- |
| Export format `7.0` (`7.0`/`7.4`/`8.0`) & `UUIDv4` strict | **OK** (`generate_template.py`) |
| No lab data, MIT license, vendor `technomagniaque` | **OK** (`run_checks.sh` grep check) |
| Master bulk walks + dependent items, `description`, `opdata`, tags, graphs | **OK** |
| Polling intervals `1s` / `30s` (`{$EAP225.INTERVAL.FAST}` / `SLOW`) | **Intentional**: `1s` fast counters / `30s` slow per operator policy; `1s` also prevents `Counter32` wrap at 1 Gbps (overridable via macros) |

## Validation

```bash
bash tools/run_checks.sh --static-only
# Full Zabbix PHP import check (requires php-cli):
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

## License

MIT — see [`LICENSE`](LICENSE).
