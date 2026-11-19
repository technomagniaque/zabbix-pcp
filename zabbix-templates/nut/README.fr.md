# NUT UPS by Zabbix agent — Template Zabbix

Template Zabbix générique pour **Network UPS Tools (NUT)** : découvre automatiquement **tous les appareils d'un ou plusieurs serveurs `upsd`** — onduleurs (`ups`), PDU/serveurs IPMI (`pdu`), ATS et alimentations redondantes (`psu` via `nut-ipmipsu`) — ne crée des items que pour les variables réellement publiées par chaque appareil (aucun item batterie sur un `psu` ou un `pdu`), et alerte sur les événements d'alimentation, seuils, redondance, capteurs IPMI étendus et pertes de communication.

- Auteur : `technomagniaque` — <https://github.com/technomagniaque/zabbix-template-nut-ups>
- Licence : MIT (template et fichiers `files/`)
- Version : `7.0-1` (format d'export Zabbix 7.0 ; importable dans Zabbix 7.0, 7.2, 7.4 et 8.0)
- Version anglaise : [README.md](README.md)

## Architecture

```text
upsd (un ou plusieurs serveurs) ──TCP 3493 persistant──► zabbix-nut-exporter ──► /run/zabbix-nut-exporter/nut.json
                                                         (1 collecte/s)                     │
Serveur Zabbix ◄── agent : vfs.file.contents[...] toutes les {$NUT.INTERVAL.FAST} (1 s) ◄───┘
               ◄── agent : nut.exporter.config[{$NUT.SERVERS},...] toutes les {$NUT.INTERVAL.SLOW} (30 s)
```

- **Connexion TCP persistante, zéro processus par seconde** : `zabbix-nut-exporter` garde une connexion TCP ouverte par serveur NUT, écrit un JSON atomique dans `/run` (tmpfs), lu nativement par `zabbix-agent` / `zabbix-agent2` via `vfs.file.contents`.
- **Découvertes LLD** :
  - `nut.server.discovery` : état de connexion, durée d'interrogation, nombre d'appareils, version `upsd`.
  - `nut.device.discovery` : tous les appareils (`ups`, `psu`, `pdu`, `ats`, `scd`), création conditionnelle par overrides sur `{#NUT.VARS}` (puissance réelle, charge, batterie, tensions, fréquences, températures, redondance PSU/ventilateurs, énergie cumulée BMC, châssis, SEL).
  - `nut.exp.psu.discovery` : alimentations individuelles (`experimental.psu.n.*`) publiées par un pilote PDU/IPMI.
  - `nut.exp.fan.discovery` : ventilateurs (`experimental.fan.n.*`, vitesse RPM, état, seuil critique BMC).
  - `nut.ipmi.sensor.discovery` : capteurs analogiques SDR (`experimental.ipmi.sensor.*.value`, unité et état IPMI).
- **Seuils intelligents** : utilise en priorité les seuils publiés par l'appareil/BMC (`ambient.temperature.high.*`, `experimental.dell.power.*`, `experimental.fan.n.speed.low.critical`, `input.voltage.nominal`), sinon les macros utilisateur contextuelles `{$NUT.*}`.
- **Un problème = une alerte** : chaîne complète de dépendances (exportateur → serveur injoignable → communication appareil perdue → FSD → LB → OB ; critique → avertissement).

## Installation rapide

1. Sur l'hôte portant l'agent Zabbix (ex. conteneur dédié ou serveur de supervision, jamais l'hyperviseur si évitable) :
   ```bash
   sudo NUT_SERVERS=127.0.0.1 ./files/install.sh
   sudo ./files/install.sh --check
   sudo ./files/install.sh --rollback
   ```
2. Dans Zabbix : importer `template_nut_ups_zabbix_agent.yaml`, lier **NUT UPS by Zabbix agent** à l'hôte, renseigner `{$NUT.SERVERS}` (identifiants `{$NUT.USERNAME}` / `{$NUT.PASSWORD}` optionnels : la lecture NUT n'en requiert pas).

## Conformité aux directives Zabbix

Tableau complet point par point dans [README.md](README.md#compliance-with-the-zabbix-template-guidelines) :
- Format d'export `7.0` compatible `7.0 / 7.4 / 8.0`, UUIDv4 déterministes, groupe officiel `Templates/Power`.
- Macros `{$NUT.*}` toutes documentées avec suffixes `.MIN/.MAX/.WARN/.CRIT`, `{$NUT.PASSWORD}` en `SECRET_TEXT`, contexte par appareil.
- Maîtres en `history: 0`, items rapides en `DISCARD_UNCHANGED_HEARTBEAT` (`{$NUT.HEARTBEAT}` = `1m`), découverte avec heartbeat `1h`.
- Écart justifié : `{$NUT.INTERVAL.FAST}` = `1s` (lecture fichier tmpfs sans fork, détection d'événement d'alimentation à la seconde ; ajustable par macro).
