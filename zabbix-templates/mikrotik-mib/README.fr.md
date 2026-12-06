# MikroTik RouterOS by SNMP (MIKROTIK-MIB)

Template Zabbix générique et autonome (**7.0 / 7.4 / 8.0**) exploitant le plein potentiel de la **MIKROTIK-MIB** (`1.3.6.1.4.1.14988`), combinée à `IF-MIB` 64 bits (`ifXTable`), `HOST-RESOURCES-MIB`, `SNMPv2-MIB` et ICMP ping.

- **Auteur** : `technomagniaque` — **Licence** : MIT

## Architecture et portée

- **4 items maîtres SNMP bulk `walk[...]` (`history: 0`)** + items et règles LLD dépendants : aucune tempête SNMP et **zéro item non supporté** pour les options absentes d'un modèle donné (SFP, PoE, Wi-Fi Wave2, VRRP, Netwatch, LTE, pools IP, queues).
- **Cadences paramétrables** : `{$MIKROTIK.INTERVAL.FAST}=1s` (trafic 64 bits, CPU par cœur, Connection Tracking, baux DHCP — ~135 ms mesurés sur hAP ax³), `{$MIKROTIK.INTERVAL.SLOW}=30s` (système, capteurs `mtxrGaugeTable`, RAM/flash, PoE, SFP, Wi-Fi, VRRP, Netwatch, voisins, queues, LTE).
- **Triggers avec dépendances** : ICMP → SNMP → Redémarrage ; firmware RouterBOOT obsolète ; températures WARN/CRIT ; surcharge CPU/RAM/flash ; PoE overload/court-circuit ; SFP RX-LOS/TX-Fault/RX faible/température ; VRRP fail/bascule ; Netwatch DOWN ; lien interface DOWN ; saturation pool IP.

## Validation

```bash
bash tools/run_checks.sh --static-only   # or without --static-only: real Zabbix 7.0/7.4/8.0 import check (php-cli)
python3 tools/generate_template.py --check
python3 tools/validate_template.py
MIKROTIK_MIB=/chemin/MIKROTIK-MIB.mib python3 -m unittest tools/test_mib_oids.py
```
