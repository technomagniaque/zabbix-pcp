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

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$MIKROTIK.CPU.UTIL.WARN}` | `90` | CPU core utilization warning threshold (%). |
| `{$MIKROTIK.CT.WARN}` | `50000` | Connection tracking active entries warning threshold. |
| `{$MIKROTIK.HISTORY.FAST}` | `60d` | History retention for fast-changing metrics. |
| `{$MIKROTIK.HISTORY.SLOW}` | `60d` | History retention for slow-changing metrics. |
| `{$MIKROTIK.ICMP.LOSS.WARN}` | `20` | ICMP packet loss warning threshold (%). |
| `{$MIKROTIK.ICMP.RESP.WARN}` | `0.15` | ICMP response time warning threshold (s). |
| `{$MIKROTIK.IF.ERRORS.WARN}` | `2` | Interface error rate warning threshold (errors/s). |
| `{$MIKROTIK.IF.NAME.MATCHES}` | `^.*$` | Regex of interface names to discover. |
| `{$MIKROTIK.IF.NAME.NOT_MATCHES}` | `^(lo\|dummy[0-9]*)$` | Regex of interface names to exclude from discovery. |
| `{$MIKROTIK.IF.UTIL.WARN}` | `90` | Interface bandwidth utilization warning threshold (%). |
| `{$MIKROTIK.IFCONTROL}` | `1` | Set to 0 (with interface context) to suppress link-down triggers on non-critical ports. |
| `{$MIKROTIK.INTERVAL.FAST}` | `1s` | Fast SNMP bulk walk interval (interfaces 64-bit, CPU load, connection tracking, DHCP leases). |
| `{$MIKROTIK.INTERVAL.ICMP}` | `30s` | ICMP ping / loss / latency polling interval. |
| `{$MIKROTIK.INTERVAL.IFSTATS}` | `30s` | SNMP bulk walk interval for hardware interface error counters (mtxrInterfaceStatsTable). |
| `{$MIKROTIK.INTERVAL.SLOW}` | `30s` | Slow SNMP bulk walk interval (system, health sensors, PoE, SFP, Wi-Fi, IP pools, VRRP, Netwatch, queues, memory/storage). |
| `{$MIKROTIK.IPPOOL.UTIL.WARN}` | `85` | DHCP IP pool utilization warning threshold (%). |
| `{$MIKROTIK.LLD.HEARTBEAT}` | `1h` | Heartbeat for LLD unchanged-data discarding. |
| `{$MIKROTIK.MEM.UTIL.CRIT}` | `95` | Memory utilization critical threshold (%). |
| `{$MIKROTIK.MEM.UTIL.WARN}` | `85` | Memory utilization warning threshold (%). |
| `{$MIKROTIK.SFP.RX.LOW}` | `-20` | SFP/SFP+ low optical RX power warning threshold (dBm). |
| `{$MIKROTIK.SFP.TEMP.WARN}` | `65` | SFP/SFP+ module temperature warning threshold (°C). |
| `{$MIKROTIK.SNMP.TIMEOUT}` | `5m` | SNMP unavailability trigger window. |
| `{$MIKROTIK.STORAGE.MATCHES}` | `^.*$` | Regex of storage descriptions to discover. |
| `{$MIKROTIK.STORAGE.NOT_MATCHES}` | `^$` | Regex of storage descriptions to exclude. |
| `{$MIKROTIK.STORAGE.UTIL.CRIT}` | `95` | Flash/disk utilization critical threshold (%). |
| `{$MIKROTIK.STORAGE.UTIL.WARN}` | `85` | Flash/disk utilization warning threshold (%). |
| `{$MIKROTIK.TEMP.CRIT}` | `85` | Temperature sensor critical threshold (°C). |
| `{$MIKROTIK.TEMP.WARN}` | `70` | Temperature sensor warning threshold (°C). |
| `{$MIKROTIK.TRENDS}` | `1095d` | Trends retention period. |

