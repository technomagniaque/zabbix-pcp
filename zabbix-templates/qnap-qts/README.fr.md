# QNAP QTS by SNMP (QTS-MIB)

Template Zabbix générique et autonome (**7.0 / 7.4 / 8.0**) exploitant le plein potentiel de **QTS-MIB (`NAS.mib`, `1.3.6.1.4.1.55062`)**, **QNAP Storage/System MIB (`1.3.6.1.4.1.24681`)**, `HOST-RESOURCES-MIB` (RAM), `IF-MIB` 64 bits (`ifXTable`) et ICMP ping.

- **Auteur** : `technomagniaque` — **Licence** : MIT

## Architecture et portée

- **3 items maîtres SNMP bulk `walk[...]` (`history: 0`)** + items et règles LLD dépendants : zéro surcharge de l'agent SNMP QTS et **zéro item non supporté** pour les composants absents (PSU redondants, LUNs iSCSI, baies d'extension).
- **Cadences paramétrables et mesurées** :
  - `{$QNAP.INTERVAL.FAST}=10s` (interfaces 64 bits, CPU global & par cœur, RAM, IOPS/latence — écart justifié par la latence mesurée de `3.0 s` de l'agent SNMP QTS sur modèle ARM ; abaissable à `1s` sur QNAP x86).
  - `{$QNAP.INTERVAL.SLOW}=30s` (châssis, températures, ventilateurs, PSU, disques, RAID, pools, volumes, LUNs).
  - `{$QNAP.INTERVAL.SMART}=5m` (table complète des attributs SMART `55062.1.10.3` et applications QPKG `55062.1.15.1`).
- **Correctifs QTS 5.2 intégrés** : capacité/libre des volumes en KiB (`× 1024`), séparation état texte (`"Ready"`) vs code statut numérique (`.6`), filtrage des châssis factices `BOOT`/`USB` et des entrées PSU vides sur modèles bureau.

## Validation

```bash
bash tools/run_checks.sh --static-only   # or without --static-only: real Zabbix 7.0/7.4/8.0 import check (php-cli)
python3 tools/generate_template.py --check
python3 tools/validate_template.py
QNAP_MIB=/chemin/NAS.mib python3 -m unittest tools/test_template.py
```
