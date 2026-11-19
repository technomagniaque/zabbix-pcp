# Plugins externes Go natifs pour Zabbix Agent 2 (8.0)

Ce répertoire contient deux plugins externes Go persistants pour `zabbix-agent2` (`8.0.0`, protocole `6.4.0`), compilés **exclusivement** sur le poste de travail `debian13z640eti` (zéro compilateur ni paquet `-dev` sur les machines critiques `pve1` et `debian13zfs1`).

## 1. `zabbix-agent2-plugin-linux-telemetry` (`linux-telemetry/`)
- **Type** : Pur Go statique (`CGO_ENABLED=0`, ~4,5 Mo, aucune dépendance dynamique).
- **Clés exposées** :
  - `linux.telemetry[fast|slow]` (template `Linux Kernel and Hardware Telemetry by Zabbix agent`, 0 fork/s sur le chemin 1s `/proc` et `/sys`)
  - `nas.telemetry[fast|slow]` (template `Linux ZFS Storage and File Services by Zabbix agent`, configuration via `/etc/default/zabbix-telemetry`)

## 2. `zabbix-agent2-plugin-pcp` (`pcp/`)
- **Type** : Go + CGo lié à `libpcp.so.3` (~4,5 Mo), connexion persistante par socket Unix (`local:`) à `pmcd`.
- **Universel (présent et futur)** : fonctionne avec **n'importe quel PMDA PCP** sans recompilation :
  - `pcp.fetch[<profil_ou_liste_ou_prefix.>]` : 1 seul appel atomique `pmFetchHighRes()`, calcul de taux/s automatique sur les compteurs (`:raw` pour valeur brute), rechargement à chaud des profils `/etc/zabbix/pcp-profiles/*.metrics` et invalidation automatique sur `PMCD_ADD_AGENT` / `PMCD_NAMES_CHANGE`.
  - `pcp.get[<metrique>,<instance>,<mode>]` : lecture ponctuelle de n'importe quelle métrique PCP.
  - `pcp.discovery[<metrique_ou_prefix.>]` : découverte LLD des instances ou d'un sous-arbre PMNS.
  - `pcp.pmda.list` : découverte LLD et état de tous les PMDA actifs (`pmcd.agent.status`).

## Compilation (uniquement sur Z640)

```bash
./build.sh
```
Les binaires sont générés dans `bin/` (ignoré par Git).
