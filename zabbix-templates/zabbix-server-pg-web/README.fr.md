# Zabbix Server PostgreSQL and Web by Zabbix agent (FR)

Template Zabbix générique (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) pour superviser PostgreSQL, TimescaleDB, les connexions TCP par groupe de ports et les services systemd d'un serveur Zabbix, sans lancer de processus chaque seconde.

## Points clés

- **Zéro fork par seconde** : le démon Python `files/zabbix-server-extra-exporter` maintient une connexion PostgreSQL persistante, lit `/proc/net/tcp*` en Python pur toutes les `1 s` et interroge la taille de la base, les chunks TimescaleDB et `systemctl is-active` (un seul appel) toutes les `30 s`.
- **Compatible SELinux** : écrit atomiquement `/run/zabbix/zabbix-server-extra.json` (`0644`, contexte `zabbix_var_run_t`), lu nativement par `zabbix-agent2` via `vfs.file.contents` et `vfs.file.time`.
- **100 % générique par LLD** : les services systemd (`SERVICES`, suffixe `!` pour sévérité `HIGH`) et groupes de ports TCP (`TCP_PORTS`) sont définis dans `/etc/zabbix-server-extra-exporter.conf`.
- **Santé du collecteur visible** : fraîcheur du fichier (`fuzzytime`), compteur de séquence (`zbxpg.exporter.seq`), état PostgreSQL (`zbxpg.pg.ok` / `zbxpg.pg.error`).
- **Rétention par macros** : `{$ZBXPG.HISTORY.FAST}=60d`, `{$ZBXPG.HISTORY.SLOW}=60d`, `{$ZBXPG.TRENDS}=1095d`.

## Installation rapide

```bash
sudo SERVICES="postgresql!,nginx!,php-fpm!" TCP_PORTS="http:80+443" bash files/install.sh
```

## Validation

```bash
bash tools/run_checks.sh
```

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$ZBXPG.EXPORTER.FILE}` | `/run/zabbix/zabbix-server-extra.json` | Path to the atomic JSON file written by zabbix-server-extra-exporter. |
| `{$ZBXPG.FILE.MAX_AGE}` | `15` | Maximum age (seconds) of the exporter JSON file before raising a stale-file trigger. |
| `{$ZBXPG.HEARTBEAT}` | `1m` | Discard-unchanged heartbeat for slow or low-churn items. |
| `{$ZBXPG.HISTORY.FAST}` | `60d` | History retention period for fast (1s) items. |
| `{$ZBXPG.HISTORY.SLOW}` | `60d` | History retention period for slow (30s) and state items. |
| `{$ZBXPG.INTERVAL.FAST}` | `1s` | Polling interval for fast metrics (PostgreSQL counters and TCP sockets). |
| `{$ZBXPG.INTERVAL.SLOW}` | `30s` | Polling interval for file freshness checks. |
| `{$ZBXPG.LLD.HEARTBEAT}` | `1h` | Discard-unchanged heartbeat for discovery rules. |
| `{$ZBXPG.NODATA.TIME}` | `30s` | Period without new exporter sequence increments before raising a stalled-collector trigger. |
| `{$ZBXPG.PG.CACHE_HIT.MIN.WARN}` | `90` | Warning threshold (%) for PostgreSQL buffer cache hit ratio. |
| `{$ZBXPG.PG.CONNS.MAX.WARN}` | `80` | Warning threshold for total PostgreSQL connections to the monitored database. |
| `{$ZBXPG.SVC.FILTER.MATCHES}` | `.*` | Regex of systemd service names to include in discovery. |
| `{$ZBXPG.SVC.FILTER.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Regex of systemd service names to exclude from discovery. |
| `{$ZBXPG.TCP.FILTER.MATCHES}` | `.*` | Regex of TCP port group labels to include in discovery. |
| `{$ZBXPG.TCP.FILTER.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Regex of TCP port group labels to exclude from discovery. |
| `{$ZBXPG.TRENDS}` | `1095d` | Trends retention period (default 3 years). |

