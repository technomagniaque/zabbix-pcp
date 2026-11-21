# TP-Link EAP225-Outdoor by SNMP

Template Zabbix (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) conçu sur mesure pour le point d'accès **TP-Link EAP225-Outdoor** (v3, firmware `5.2.3`) en n'interrogeant strictement que les OIDs réellement exposés par l'équipement.

- **Zéro OID absent** : exclut `UCD-SNMP`, `HOST-RESOURCES-MIB` et `ifXTable` HC absents du firmware (CPU/RAM de l'interface web non exposés en SNMP).
- **Collecte groupée `walk[...]` à `1s` / `30s`** : `eth0`, `br0`, `wifi0`, `wifi1`, `ath0`, `ath10` (débit bits/s, paquets unicast et non-unicast, pertes, erreurs, statut, vitesse, IP/TCP/UDP, clients Wi-Fi `11863.10.1.1.1.0`, ICMP, graphiques).
- **Vérification** : `bash tools/run_checks.sh --static-only` (ou `--versions "7.0 7.4 8.0"` avec `php-cli`).
