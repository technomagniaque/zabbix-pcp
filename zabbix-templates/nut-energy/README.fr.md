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
