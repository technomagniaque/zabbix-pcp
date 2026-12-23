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

## Macros supplémentaires

Macros du template non documentées ailleurs dans ce fichier (descriptions en anglais, telles que dans l'export) :

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$NUT.AMBIENT.HUMIDITY.MAX.WARN}` | `80` | Ambient relative humidity (%) for a WARNING. Device context allowed. |
| `{$NUT.AMBIENT.TEMP.MAX.CRIT}` | `45` | Ambient sensor temperature (°C) for a HIGH. Device context allowed. |
| `{$NUT.AMBIENT.TEMP.MAX.WARN}` | `35` | Ambient sensor temperature (°C) for a WARNING. Device context allowed. |
| `{$NUT.BATTERY.CHARGE.HYSTERESIS}` | `5` | Battery charge triggers recover only above threshold + this value (percentage points). |
| `{$NUT.BATTERY.CHARGE.MIN.CRIT}` | `25` | Battery charge (%) below which a HIGH is raised. Can be used with the device as context. |
| `{$NUT.BATTERY.CHARGE.MIN.WARN}` | `50` | Battery charge (%) below which a WARNING is raised. Can be used with the device as context. |
| `{$NUT.BATTERY.RUNTIME.HYSTERESIS}` | `60` | Battery runtime triggers recover only above threshold + this value (seconds). |
| `{$NUT.BATTERY.RUNTIME.MIN.CRIT}` | `300` | Battery runtime (seconds) below which a HIGH is raised. Can be used with the device as context. |
| `{$NUT.BATTERY.RUNTIME.MIN.WARN}` | `600` | Battery runtime (seconds) below which a WARNING is raised. Can be used with the device as context. |
| `{$NUT.BATTERY.TEMP.MAX.CRIT}` | `50` | Battery temperature (°C) for a HIGH. Device context allowed. |
| `{$NUT.BATTERY.TEMP.MAX.WARN}` | `40` | Battery temperature (°C) for a WARNING. Device context allowed. |
| `{$NUT.EXPORTER.FILE}` | `/run/zabbix-nut-exporter/nut.json` | JSON document written by zabbix-nut-exporter (setting 'output' of /etc/zabbix-nut-exporter.conf). |
| `{$NUT.EXPORTER.STALE.TIME}` | `30s` | Raise 'Exporter is not updating its data' when its sequence number did not move for this period. |
| `{$NUT.HEARTBEAT.INVENTORY}` | `1h` | Inventory values (model, serial, firmware, nominal values, thresholds) are stored only when they change, and at least once per this period. |
| `{$NUT.INPUT.FREQUENCY.DEVIATION.MAX.WARN}` | `5` | Allowed deviation (%) of the input frequency from input.frequency.nominal. Device context allowed. |
| `{$NUT.INPUT.FREQUENCY.MAX.WARN}` | `65` | Highest acceptable input frequency (Hz) for devices that do not report input.frequency.nominal. Device context allowed. |
| `{$NUT.INPUT.FREQUENCY.MIN.WARN}` | `45` | Lowest acceptable input frequency (Hz) for devices that do not report input.frequency.nominal. Device context allowed. |
| `{$NUT.INPUT.VOLTAGE.DEVIATION.MAX.WARN}` | `10` | Allowed deviation (%) of the input voltage from input.voltage.nominal. Device context allowed. |
| `{$NUT.INPUT.VOLTAGE.MAX.WARN}` | `264` | Highest acceptable input voltage (V) for devices that do not report input.voltage.nominal. Device context allowed. |
| `{$NUT.INPUT.VOLTAGE.MIN.WARN}` | `90` | Lowest acceptable input voltage (V) for devices that do not report input.voltage.nominal (default: universal 100-240 V range). Device context allowed. |
| `{$NUT.INTERVAL.SLOW}` | `30s` | Interval of the item that sends {$NUT.SERVERS} and the credentials to the exporter (one short process per interval). |
| `{$NUT.LLD.FILTER.DEVICE.MATCHES}` | `.*` | Discover only devices whose NUT name matches. |
| `{$NUT.LLD.FILTER.DEVICE.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Ignore devices whose NUT name matches. |
| `{$NUT.LLD.FILTER.SENSOR.MATCHES}` | `.*` | Discover only extended IPMI analog sensors (experimental.ipmi.sensor.*) whose key matches. |
| `{$NUT.LLD.FILTER.SENSOR.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Ignore extended IPMI analog sensors whose key matches. |
| `{$NUT.LLD.FILTER.SERVER.MATCHES}` | `.*` | Discover only servers (and their devices) that match. |
| `{$NUT.LLD.FILTER.SERVER.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Ignore servers (and their devices) that match. |
| `{$NUT.LLD.FILTER.TYPE.MATCHES}` | `.*` | Discover only devices whose device.type matches (ups, pdu, scd, psu, ats). |
| `{$NUT.LLD.HEARTBEAT}` | `1h` | Discovery data is processed only when it changes, and at least once per this period. |
| `{$NUT.LOAD.HYSTERESIS}` | `5` | Load triggers recover only below threshold - this value (percentage points). |
| `{$NUT.LOAD.MAX.CRIT}` | `90` | Output load (%) for a HIGH. Device context allowed. |
| `{$NUT.LOAD.MAX.WARN}` | `80` | Output load (%) for a WARNING. Device context allowed. |
| `{$NUT.NODATA.TIME}` | `1m` | Raise 'No data from the exporter file' when nothing was read for this period. Keep it at least 3 x {$NUT.INTERVAL.FAST}. |
| `{$NUT.ONBATTERY.RECOVERY.TIME}` | `2m` | Hysteresis: 'Device is on battery' recovers only after the device stayed off battery for this period (no alert storm on a flickering mains). |
| `{$NUT.SEL.USAGE.MAX.WARN}` | `80` | IPMI System Event Log (SEL) usage (%) above which a WARNING is raised (when published by the driver). Device context allowed. |
| `{$NUT.SELFTEST.FAIL.MATCHES}` | `fail\|error\|warn\|abort` | Case-insensitive regular expression: a ups.test.result that matches raises 'Last self-test failed'. |
| `{$NUT.SERVER.RESPONSE.TIME.MAX.WARN}` | `1` | Maximum time in seconds for one full poll of a server (LIST UPS + LIST VAR of every device). |
| `{$NUT.TEMP.HYSTERESIS}` | `3` | Temperature and humidity triggers recover only below threshold - this value. |
| `{$NUT.TIME.PERIOD}` | `5m` | Evaluation window of the threshold triggers (load, temperatures, input voltage and frequency, battery charge and runtime, server response time). |
| `{$NUT.UPS.TEMP.MAX.CRIT}` | `55` | Device (ups.temperature) temperature (°C) for a HIGH. Device context allowed. |
| `{$NUT.UPS.TEMP.MAX.WARN}` | `45` | Device (ups.temperature) temperature (°C) for a WARNING. Device context allowed. |

