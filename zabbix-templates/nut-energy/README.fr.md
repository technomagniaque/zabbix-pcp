# NUT Energy and Cost by Zabbix agent

Template Zabbix (format d'export `7.0`, compatible `7.0 / 7.4 / 8.0`, licence MIT, auteur `technomagniaque`) supervisant la répartition de puissance (total onduleur, serveur de référence, autres appareils), l'énergie intégrée (`kWh`) et le coût estimé à deux tranches à partir d'un fichier JSON contractuel versionné (par défaut `/run/nut-ipmi-web/energie.json`, voir [CONTRAT.md](CONTRAT.md)).

- **Collecte native zéro processus** : `vfs.file.contents["{$NUT.ENERGY.FILE}"]` à `1s` (avec `DISCARD_UNCHANGED_HEARTBEAT` `1m`) + `vfs.file.time["{$NUT.ENERGY.FILE}",modify]` à `30s`.
- **Détection de panne** : 3 déclencheurs chaînés (`No data` → `Contract file is stale` → `Calculation error`).
- **Graphiques** : répartition de puissance (`W`), consommation journalière/mensuelle/projetée (`kWh`), coût mensuel projeté (tranche 1 vs tranche 2).

## Génération et validation
```bash
python3 tools/generate_template.py
python3 tools/validate_template.py
```

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$NUT.ENERGY.CURRENCY}` | `$` | Currency unit displayed for cost metrics (default '$'). |
| `{$NUT.ENERGY.FILE}` | `/run/nut-ipmi-web/energie.json` | Path of the JSON energy and cost contract file read by the Zabbix agent. |
| `{$NUT.ENERGY.HEARTBEAT}` | `1m` | Discard unchanged with heartbeat period for fast-changing power/energy/cost items. |
| `{$NUT.ENERGY.INTERVAL.FAST}` | `1s` | Polling interval of the JSON contract file (tmpfs read via vfs.file.contents, no process spawned). |
| `{$NUT.ENERGY.INTERVAL.SLOW}` | `30s` | Polling interval of vfs.file.time to monitor freshness of the JSON contract file. |
| `{$NUT.ENERGY.NODATA.TIME}` | `1m` | Raise 'No data' when the JSON contract file has not been read for this period. |
| `{$NUT.ENERGY.STALE.MAX}` | `30` | Maximum age in seconds of the JSON contract file before raising a stale-data alert. |

