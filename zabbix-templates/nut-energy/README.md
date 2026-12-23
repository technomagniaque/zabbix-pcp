# NUT Energy and Cost by Zabbix agent

Zabbix template (export format `7.0`, compatible with Zabbix `7.0 / 7.4 / 8.0`, MIT License, author `technomagniaque`) monitoring power breakdown (UPS total, reference server, other devices), integrated energy (`kWh`), and two-tier estimated electricity cost from a versioned JSON contract file (default `/run/nut-ipmi-web/energie.json`, see [CONTRAT.md](CONTRAT.md)).

## Features

- **Zero-fork native collection**: reads `vfs.file.contents["{$NUT.ENERGY.FILE}"]` every `1s` (with `DISCARD_UNCHANGED_HEARTBEAT` `1m`) and `vfs.file.time["{$NUT.ENERGY.FILE}",modify]` every `30s`.
- **Chained failure detection**: 3 triggers (`No data` -> `Contract file is stale` -> `Calculation error`).
- **Graphs**: power breakdown (`W`), daily/monthly/projected energy (`kWh`), projected monthly cost (tier 1 vs tier 2).

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$NUT.ENERGY.FILE}` | `/run/nut-ipmi-web/energie.json` | Path of the JSON energy and cost contract file read by the Zabbix agent. |
| `{$NUT.ENERGY.INTERVAL.FAST}` | `1s` | Polling interval of the JSON contract file (tmpfs read via `vfs.file.contents`, no process spawned). |
| `{$NUT.ENERGY.INTERVAL.SLOW}` | `30s` | Polling interval of `vfs.file.time`, used to monitor the freshness of the contract file. |
| `{$NUT.ENERGY.HEARTBEAT}` | `1m` | Discard-unchanged heartbeat period for the fast-changing power/energy/cost items. |
| `{$NUT.ENERGY.STALE.MAX}` | `30` | Maximum age in seconds of the contract file before the stale-data alert. |
| `{$NUT.ENERGY.NODATA.TIME}` | `1m` | Raise "No data" when the contract file has not been read for this period. |
| `{$NUT.ENERGY.CURRENCY}` | `$` | Currency unit displayed for the cost metrics. |

History and trends of the dependent items use the Zabbix server defaults (31 d / 365 d); there is no history or trends macro.

## Generation and Validation

```bash
python3 tools/generate_template.py --check
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

French documentation: [README.fr.md](README.fr.md).
