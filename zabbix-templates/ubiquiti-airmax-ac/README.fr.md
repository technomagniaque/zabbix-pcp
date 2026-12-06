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
