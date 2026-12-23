# Dell iDRAC6 by SNMP

Template Zabbix (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) conçu pour les contrôleurs **Dell iDRAC6** (PowerEdge 11G), basé uniquement sur les OIDs réels de `Dell-RAC-MIB` (`1.3.6.1.4.1.674.10892.2.*`) et `SNMPv2-MIB` (au lieu des OIDs `.5.*` réservés aux iDRAC 7/8/9).

- **Zéro OID `.5.*` inexistant** : statut global (`drsGlobalSystemStatus`), modèle, firmware, Service Tag, URL web, uptime, `SNMPv2-MIB`, `snmptrap.fallback` et disponibilité SNMP.
- **Intervalles & rétention par macros** : `{$IDRAC6.INTERVAL.SLOW}=30s`, `{$IDRAC6.HISTORY.SLOW}=60d`, `{$IDRAC6.TRENDS}=1095d`.
- **Vérification** : `bash tools/run_checks.sh --static-only` (ou `--versions "7.0 7.4 8.0"` avec `php-cli`).

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$DELL.SNMP.HEALTH.STATUS.CRIT}` | `5` | Critical overall status code in Dell-RAC-MIB::drsGlobalSystemStatus. |
| `{$DELL.SNMP.HEALTH.STATUS.DISASTER}` | `6` | Non-recoverable overall status code in Dell-RAC-MIB::drsGlobalSystemStatus. |
| `{$DELL.SNMP.HEALTH.STATUS.WARN}` | `4` | Warning (non-critical) overall status code in Dell-RAC-MIB::drsGlobalSystemStatus. |
| `{$DELL.SNMP.TIMEOUT}` | `5m` | Evaluation window for the SNMP agent availability trigger. |
| `{$IDRAC6.HISTORY.SLOW}` | `60d` | History retention period for iDRAC6 scalar metrics. |
| `{$IDRAC6.INTERVAL.SLOW}` | `30s` | Polling interval for iDRAC6 scalar metrics. |
| `{$IDRAC6.TRENDS}` | `1095d` | Trends retention period for numeric iDRAC6 items. |

