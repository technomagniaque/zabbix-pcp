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

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$QNAP.APP.NAME.MATCHES}` | `^.*$` | Regex of QPKG applications to discover (set to '^$' to disable QPKG discovery). |
| `{$QNAP.CPU.UTIL.WARN}` | `90` | CPU utilization warning threshold (%). |
| `{$QNAP.ENC.TEMP.CRIT}` | `70` | Enclosure temperature critical threshold (°C). |
| `{$QNAP.ENC.TEMP.WARN}` | `60` | Enclosure temperature warning threshold (°C). |
| `{$QNAP.ENCLOSURE.NOT_MATCHES}` | `^(BOOT\|USB)$` | Regex of synthetic enclosure models (BOOT/USB) to exclude. |
| `{$QNAP.HDD.TEMP.CRIT}` | `55` | Disk temperature critical threshold (°C). |
| `{$QNAP.HDD.TEMP.WARN}` | `48` | Disk temperature warning threshold (°C). |
| `{$QNAP.HISTORY.FAST}` | `60d` | History retention for fast metrics. |
| `{$QNAP.HISTORY.SLOW}` | `60d` | History retention for slow metrics. |
| `{$QNAP.ICMP.LOSS.WARN}` | `20` | ICMP packet loss warning threshold (%). |
| `{$QNAP.ICMP.RESP.WARN}` | `0.15` | ICMP response time warning threshold (s). |
| `{$QNAP.IF.NAME.MATCHES}` | `^.*$` | Regex of network interfaces to discover. |
| `{$QNAP.IF.NAME.NOT_MATCHES}` | `^(lo\|dummy[0-9]*\|docker[0-9]*\|lxc.*\|veth.*)$` | Regex of network interfaces to exclude. |
| `{$QNAP.IFCONTROL}` | `1` | Set to 0 (with interface context) to suppress link-down alerts on unused ports. |
| `{$QNAP.INTERVAL.FAST}` | `10s` | Fast SNMP bulk walk interval (interfaces 64-bit, CPU, RAM, disk IOPS/latency). 10s avoids overloading ARM QNAP SNMP agents (~3s walk time); lower to 1s-5s on x86 QNAP models. |
| `{$QNAP.INTERVAL.ICMP}` | `30s` | ICMP ping / loss / response time interval. |
| `{$QNAP.INTERVAL.SLOW}` | `30s` | Slow SNMP bulk walk interval (enclosures, fans, PSUs, disks, RAID, pools, volumes, LUNs). |
| `{$QNAP.INTERVAL.SMART}` | `5m` | SNMP bulk walk interval for detailed QTS-MIB SMART attribute table and QPKG applications. |
| `{$QNAP.LLD.HEARTBEAT}` | `1h` | Heartbeat for LLD unchanged-data discarding. |
| `{$QNAP.MEM.UTIL.CRIT}` | `95` | Memory utilization critical threshold (%). |
| `{$QNAP.MEM.UTIL.WARN}` | `85` | Memory utilization warning threshold (%). |
| `{$QNAP.POOL.FREE.CRIT}` | `5` | Storage pool critical free space threshold (%). |
| `{$QNAP.POOL.FREE.WARN}` | `15` | Storage pool low free space warning threshold (%). |
| `{$QNAP.SNMP.TIMEOUT}` | `5m` | SNMP unavailability trigger window. |
| `{$QNAP.TRENDS}` | `1095d` | Trends retention period. |
| `{$QNAP.VOLUME.FREE.CRIT}` | `5` | Volume critical free space threshold (%). |
| `{$QNAP.VOLUME.FREE.WARN}` | `15` | Volume low free space warning threshold (%). |

