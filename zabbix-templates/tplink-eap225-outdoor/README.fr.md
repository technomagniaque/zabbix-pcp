# TP-Link EAP225-Outdoor by SNMP

Template Zabbix (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) conçu sur mesure pour le point d'accès **TP-Link EAP225-Outdoor** (v3, firmware `5.2.3`) en n'interrogeant strictement que les OIDs réellement exposés par l'équipement.

- **Zéro OID absent** : exclut `UCD-SNMP`, `HOST-RESOURCES-MIB` et `ifXTable` HC absents du firmware (CPU/RAM de l'interface web non exposés en SNMP).
- **Collecte groupée `walk[...]` à `1s` / `30s`** : `eth0`, `br0`, `wifi0`, `wifi1`, `ath0`, `ath10` (débit bits/s, paquets unicast et non-unicast, pertes, erreurs, statut, vitesse, IP/TCP/UDP, clients Wi-Fi `11863.10.1.1.1.0`, ICMP, graphiques).
- **Vérification** : `bash tools/run_checks.sh --static-only` (ou `--versions "7.0 7.4 8.0"` avec `php-cli`).

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$EAP225.HISTORY.FAST}` | `60d` | History retention period for 1s fast network/protocol counters. |
| `{$EAP225.HISTORY.SLOW}` | `60d` | History retention period for 30s status, metadata and ICMP items. |
| `{$EAP225.ICMP.LOSS.WARN}` | `20` | Warning threshold for ICMP packet loss percentage. |
| `{$EAP225.ICMP.RESPONSE.TIME.WARN}` | `0.15` | Warning threshold for ICMP response time in seconds. |
| `{$EAP225.IF.ERRORS.WARN}` | `2` | Warning threshold (errors/s over 5m) for interface error triggers. |
| `{$EAP225.IF.MATCHES}` | `^.*$` | Regex of interface names to include in IF-MIB discovery. |
| `{$EAP225.IF.NOT_MATCHES}` | `^(lo\|sit0)$` | Regex of loopback/tunnel interface names excluded by default. |
| `{$EAP225.IFCONTROL}` | `1` | Enable Link down trigger on discovered interfaces (1=enabled, 0=disabled). |
| `{$EAP225.INTERVAL.FAST}` | `1s` | Polling interval for interface and IP/TCP/UDP counters (prevents 32-bit wrap at 1 Gbps). |
| `{$EAP225.INTERVAL.SLOW}` | `30s` | Polling interval for system metadata, wireless client count and interface status. |
| `{$EAP225.SNMP.TIMEOUT}` | `5m` | Evaluation window for the SNMP availability trigger. |
| `{$EAP225.TRENDS}` | `1095d` | Trends retention period for numeric metrics. |

