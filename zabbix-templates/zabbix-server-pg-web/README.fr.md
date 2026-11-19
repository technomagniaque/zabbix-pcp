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
