# Ubiquiti airMAX AC by SNMP

Template Zabbix `7.0+` (`7.0`, `7.4`, `8.0`) en **SNMPv1** pour les ponts radio **Ubiquiti airMAX AC** sous airOS 8 (LiteBeam 5AC, NanoBeam 5AC, PowerBeam 5AC…).

## Couverture

- **Système & santé (`30s`)** : `SNMPv2-MIB`, ping ICMP (disponibilité, perte, latence), disponibilité SNMP.
- **Radio & lien sans fil (`UBNT-AirMAX-MIB` `1.3.6.1.4.1.41112.1.4.*`)** : mode (`sta`/`ap`/`aprepeater`/`apwds`), fréquence, largeur de canal, DFS, puissance TX, SSID, MAC AP, signal, bruit, SNR calculé, RSSI par chaîne (Chain 0 / Chain 1), débits TX/RX, nombre de stations.
- **Découverte des stations associées (`ubntStaTable`)** : signal, bruit, CINR, débits, capacités TX/RX, **trafic Counter64**, airtime TX/RX, latence, uptime de connexion + 4 prototypes de graphiques.
- **CPU & mémoire (`UBNT-AirMAX-MIB` + `FROGFOOT-RESOURCES-MIB`)** : charge CPU, load 1/5/15 min, mémoire totale/libre/buffers/cache et pourcentage utilisé.
- **Interfaces réseau (`IF-MIB::ifTable`)** : découverte LLD, statut, vitesse, MTU, MAC, trafic, paquets, erreurs et discards.

## Prérequis

Configurer l'interface SNMP de l'hôte en **SNMPv1** dans Zabbix (airOS 8 ne répond qu'en SNMPv1) ; aucune MIB externe n'est requise.

## Validation

```bash
bash tools/run_checks.sh --static-only
```

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$AIRMAX.CPU.UTIL.WARN}` | `85` | Warning threshold for airMAX host CPU utilization percentage. |
| `{$AIRMAX.HISTORY.FAST}` | `60d` | History retention period for 1s fast radio and network metrics. |
| `{$AIRMAX.HISTORY.SLOW}` | `60d` | History retention period for 30s metadata, status, memory and ICMP metrics. |
| `{$AIRMAX.ICMP.LOSS.WARN}` | `20` | Warning threshold for ICMP packet loss percentage. |
| `{$AIRMAX.ICMP.RESPONSE.TIME.WARN}` | `0.15` | Warning threshold for ICMP response time in seconds. |
| `{$AIRMAX.IF.ERRORS.WARN}` | `2` | Warning threshold (errors/s over 5m) for interface error triggers. |
| `{$AIRMAX.IF.MATCHES}` | `^.*$` | Regex of interface names to include in IF-MIB discovery. |
| `{$AIRMAX.IF.NOT_MATCHES}` | `^(lo\|gre0\|teql0\|sit0\|airview1)$` | Regex of virtual/loopback interfaces excluded by default. |
| `{$AIRMAX.IFCONTROL}` | `1` | Enable Link down trigger on discovered interfaces (1=enabled, 0=disabled). |
| `{$AIRMAX.INTERVAL.FAST}` | `1s` | Polling interval for fast radio/station and IF-MIB traffic counters. |
| `{$AIRMAX.INTERVAL.SLOW}` | `30s` | Polling interval for system metadata, CPU/memory, radio config and ICMP. |
| `{$AIRMAX.MEMORY.UTIL.WARN}` | `90` | Warning threshold for memory utilization percentage. |
| `{$AIRMAX.SIGNAL.WARN}` | `-72` | Warning threshold for weak wireless signal strength in dBm. |
| `{$AIRMAX.SNMP.TIMEOUT}` | `5m` | Evaluation window for the SNMP availability trigger. |
| `{$AIRMAX.STA.MIN}` | `1` | Minimum expected connected stations on the wireless link. |
| `{$AIRMAX.TRENDS}` | `1095d` | Trends retention period for numeric metrics. |

