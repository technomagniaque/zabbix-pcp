# Dell iDRAC6 by SNMP

Zabbix template (export `7.0`, compatible with Zabbix **7.0**, **7.4** and **8.0**) built specifically for **Dell PowerEdge 11G / iDRAC6** out-of-band SNMP monitoring using the actual `Dell-RAC-MIB` (`1.3.6.1.4.1.674.10892.2.*`) and `SNMPv2-MIB` OIDs exposed by iDRAC6 instead of iDRAC7/8/9 (`.5.*`) OIDs.

## Highlights

- **Zero unsupported `.5.*` OIDs**: iDRAC6 out-of-band SNMP does not implement `1.3.6.1.4.1.674.10892.5.*`; this template polls only `Dell-RAC-MIB::drsGlobalSystemStatus` (`2.2.1.0`), product/firmware/Service Tag (`2.1.1.*`), `SNMPv2-MIB`, `snmpEngineTime`, and SNMP traps.
- **Macro-driven intervals & retention**: `{$IDRAC6.INTERVAL.SLOW}=30s`, `{$IDRAC6.HISTORY.SLOW}=60d`, `{$IDRAC6.TRENDS}=1095d`.
- **Full trigger metadata**: every trigger defines `description`, `opdata`, `scope` tag and dependencies (`Warning` -> `Critical`).

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$DELL.SNMP.HEALTH.STATUS.CRIT}` | `5` | Critical overall status code in Dell-RAC-MIB::drsGlobalSystemStatus. |
| `{$DELL.SNMP.HEALTH.STATUS.DISASTER}` | `6` | Non-recoverable overall status code in Dell-RAC-MIB::drsGlobalSystemStatus. |
| `{$DELL.SNMP.HEALTH.STATUS.WARN}` | `4` | Warning (non-critical) overall status code in Dell-RAC-MIB::drsGlobalSystemStatus. |
| `{$DELL.SNMP.TIMEOUT}` | `5m` | Evaluation window for the SNMP agent availability trigger. |
| `{$IDRAC6.HISTORY.SLOW}` | `60d` | History retention period for iDRAC6 scalar metrics. |
| `{$IDRAC6.INTERVAL.SLOW}` | `30s` | Polling interval for iDRAC6 scalar metrics. |
| `{$IDRAC6.TRENDS}` | `1095d` | Trends retention period for numeric iDRAC6 items. |

## Zabbix Template Guidelines Compliance

| Directive | Status / Deviation |
| --- | --- |
| Export format `7.0` (`7.0`/`7.4`/`8.0`) & `UUIDv4` strict | **OK** (`generate_template.py`) |
| No lab data, MIT license, vendor `technomagniaque` | **OK** (`run_checks.sh` grep check) |
| Item/trigger `description`, `opdata`, tags (`component`/`scope`), dependencies | **OK** |
| Polling interval `30s` (`{$IDRAC6.INTERVAL.SLOW}`) | **Intentional**: `30s` scalar cadence per operator policy (overridable via macro) |

## Validation

```bash
bash tools/run_checks.sh --static-only
# Full Zabbix PHP import check (requires php-cli):
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

## License

MIT — see [`LICENSE`](LICENSE).
