# NUT Energy and Cost by Zabbix agent

Zabbix template (export format `7.0`, compatible with Zabbix `7.0 / 7.4 / 8.0`, MIT License, author `technomagniaque`) monitoring power breakdown (UPS total, reference server, other devices), integrated energy (`kWh`), and two-tier estimated electricity cost from a versioned JSON contract file (default `/run/nut-ipmi-web/energie.json`, see [CONTRAT.md](CONTRAT.md)).

## Features

- **Zero-fork native collection**: reads `vfs.file.contents["{$NUT.ENERGY.FILE}"]` every `1s` (with `DISCARD_UNCHANGED_HEARTBEAT` `1m`) and `vfs.file.time["{$NUT.ENERGY.FILE}",modify]` every `30s`.
- **Chained failure detection**: 3 triggers (`No data` -> `Contract file is stale` -> `Calculation error`).
- **Graphs**: power breakdown (`W`), daily/monthly/projected energy (`kWh`), projected monthly cost (tier 1 vs tier 2).

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$NUT.ENERGY.FILE}` | `/run/nut-ipmi-web/energie.json` | Path to the JSON contract file produced by the energy calculator. |
| `{$NUT.ENERGY.STALE.MAX}` | `120` | Maximum allowed file age in seconds before triggering a staleness alert. |
| `{$NUT.ENERGY.NODATA}` | `5m` | Nodata window before triggering a missing-data alert. |
| `{$NUT.ENERGY.HISTORY}` | `30d` | History retention for fast energy/power items. |
| `{$NUT.ENERGY.TRENDS}` | `365d` | Trends retention. |

## Generation and Validation

```bash
python3 tools/generate_template.py --check
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

French documentation: [README.fr.md](README.fr.md).
