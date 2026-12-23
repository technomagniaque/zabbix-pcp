# Linux Kernel and Hardware Telemetry by Zabbix agent (FR)

Template Zabbix générique (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) pour superviser les compteurs noyau Linux (pagination/swap VM, TCP/UDP SNMP, files softnet, entropie, descripteurs de fichiers, fréquence CPU), les unités systemd et les températures matérielles hwmon (CPU et NVMe) via un collecteur léger POSIX `sh` + `awk`.

## Points clés

- **Aucun nouveau démon** : un simple script POSIX `sh` + `awk` (`files/linux-telemetry.sh`) appelé par deux `UserParameter` (`linux.telemetry[fast]` et `linux.telemetry[slow]`) — adapté aux hyperviseurs, NAS, VM et conteneurs.
- **Collecte rapide / lente** : `1 s` pour les métriques qui évoluent vite (`vmstat`, `snmp`, `softnet_stat`, entropie, `file-nr`, `cpufreq`) et `30 s` avec `DISCARD_UNCHANGED_HEARTBEAT` (`{$LKH.HEARTBEAT}=1m`) pour systemd et les sondes hwmon.
- **Sondes hwmon optionnelles** : les items CPU (`coretemp`, `k10temp`, `zenpower`, `acpitz`) et NVMe utilisent `error_handler: DISCARD_VALUE` afin de ne jamais passer en erreur sur les VM ou conteneurs sans capteurs.
- **Dépendances propres** : les triggers `nodata` sur les deux items maîtres masquent les alertes dépendantes en cas de coupure ; les seuils `WARNING` de température dépendent de leur seuil `HIGH`.
- **Tout paramétrable par macros `{$LKH.*}`** : intervalles, historique (`60d`), tendances (`1095d`), heartbeat (`1m`), délais `nodata` et seuils d'alerte.

## Installation rapide

```bash
sudo install -m 0755 -o root -g root files/linux-telemetry.sh /usr/local/bin/linux-telemetry.sh
# Pour Zabbix agent 2 :
sudo install -m 0644 -o root -g root files/20-linux-telemetry.conf /etc/zabbix/zabbix_agent2.d/20-linux-telemetry.conf
sudo systemctl restart zabbix-agent2
# Pour Zabbix agent (génération 1), installer dans /etc/zabbix/zabbix_agentd.d/ et redémarrer zabbix-agent.
```

Vérification locale :

```bash
zabbix_agent2 -t 'linux.telemetry[fast]'
zabbix_agent2 -t 'linux.telemetry[slow]'
```

Importer ensuite `template_linux_kernel_hw_zabbix_agent.yaml` (contrôles passifs) ou `template_linux_kernel_hw_zabbix_agent_active.yaml` (contrôles actifs, pour les hôtes derrière NAT/VPN où le port `10050/tcp` n'est pas joignable depuis le serveur Zabbix ; requiert `ServerActive=` et `Hostname=` dans `zabbix_agent2.conf` / `zabbix_agentd.conf`) dans Zabbix (*Collecte de données -> Modèles -> Importer*) et l'associer aux hôtes Linux.

## Validation

```bash
python3 -B tools/generate_template.py --all && bash tools/run_checks.sh --static-only
# Avec php-cli installé (validation complète d'import Zabbix 7.0 / 7.4 / 8.0) :
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$LKH.CPU.TEMP.MAX.CRIT}` | `92` | High threshold (°C) for maximum CPU hwmon temperature sustained for 3m. |
| `{$LKH.CPU.TEMP.MAX.WARN}` | `80` | Warning threshold (°C) for maximum CPU hwmon temperature sustained for 3m. |
| `{$LKH.HEARTBEAT}` | `1m` | Discard-unchanged heartbeat period for slow dependent items. |
| `{$LKH.HISTORY.FAST}` | `60d` | History retention period for fast (1s) dependent items. |
| `{$LKH.HISTORY.SLOW}` | `60d` | History retention period for slow (30s) dependent items. |
| `{$LKH.INTERVAL.FAST}` | `1s` | Polling interval for fast Linux kernel telemetry (linux.telemetry[fast]). |
| `{$LKH.INTERVAL.SLOW}` | `30s` | Polling interval for slow systemd and hwmon telemetry (linux.telemetry[slow]). |
| `{$LKH.NODATA.FAST}` | `30s` | Window without data from linux.telemetry[fast] before raising a HIGH availability trigger. |
| `{$LKH.NODATA.SLOW}` | `3m` | Window without data from linux.telemetry[slow] before raising a WARNING availability trigger. |
| `{$LKH.NVME.TEMP.MAX.CRIT}` | `75` | High threshold (°C) for maximum NVMe hwmon temperature sustained for 3m. |
| `{$LKH.NVME.TEMP.MAX.WARN}` | `65` | Warning threshold (°C) for maximum NVMe hwmon temperature sustained for 3m. |
| `{$LKH.SOFTNET.DROPS.MAX.WARN}` | `0` | Warning threshold (pkt/s) for kernel softnet packet drops over 1m. |
| `{$LKH.TRENDS}` | `1095d` | Trends retention period (default 3 years). |

## Licence

MIT — voir [`LICENSE`](LICENSE).
