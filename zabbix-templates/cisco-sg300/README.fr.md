# Cisco SG300 by SNMP — template Zabbix

Template Zabbix pour les **commutateurs Cisco Small Business SG300 / Sx300** (MIB CISCOSB) :
disponibilité, système et inventaire, processeur, ventilateurs, alimentations, PoE (budget et par
port), état des liens, vitesse et duplex — **tout sauf le trafic et les erreurs**, fournis par le
template compagnon **RMON by SNMP**.

- Auteur : technomagniaque — <https://github.com/technomagniaque/zabbix-template-cisco-sg300>
- Licence : MIT
- Version du template : `7.0-2` (format d'export 7.0)
- English version: [README.md](https://github.com/technomagniaque/zabbix-template-cisco-sg300/blob/main/README.md)

## Un complément de « RMON by SNMP » : liez les deux templates

Ce template s'utilise **avec
[RMON by SNMP](https://github.com/technomagniaque/zabbix-template-rmon)** sur le même hôte :

> **Liez les deux templates au commutateur : RMON by SNMP pour le trafic et les erreurs,
> Cisco SG300 by SNMP pour le reste.**

- Il ne lie **pas** RMON by SNMP (aucun template lié) et ne reprend **aucune** de ses données :
  aucun compteur de trafic, de paquets, de broadcast/multicast, d'erreurs, de pertes, de collisions
  ni de tailles de trames. Les contrôles statiques refusent tout OID de ce type.
- Il ne remplace pas non plus RMON by SNMP : sans RMON, pas de graphiques de trafic ni d'alertes
  d'erreurs ou de tempêtes.
- Il **remplace « Cisco IOS by SNMP »**, le template officiel souvent choisi pour du matériel Cisco,
  qui ne convient pas : les SG300 / Sx300 tournent sous le micrologiciel Cisco Small Business
  (CISCOSB-MIB, héritée de Radlan), pas sous Cisco IOS. Sur un SG300-10P, « Cisco IOS by SNMP »
  laisse 32 éléments et 5 règles de découverte en « No Such Object » (CISCO-PROCESS-MIB,
  CISCO-MEMORY-POOL-MIB, CISCO-ENVMON-MIB… absentes). Déliez-le avant de lier ce template.

### Qui couvre quoi

| Donnée | RMON by SNMP | Cisco SG300 by SNMP |
| --- | :---: | :---: |
| Trafic (bit/s), paquets, broadcast / multicast par port | **oui** | — |
| Erreurs de trames (CRC, runts, fragments, jabbers, oversize), collisions, pertes, tailles de trames | **oui** | — |
| Tempêtes de broadcast / multicast, anomalies par rapport aux semaines précédentes | **oui** | — |
| Disponibilité ICMP / SNMP, latence, pertes ICMP | — | **oui** |
| Nom, description, contact, emplacement, durée de fonctionnement, redémarrage | — | **oui** |
| Inventaire : modèle, numéro de série, révision matérielle, versions boot et logicielle (ENTITY-MIB) | — | **oui** |
| Utilisation du processeur (1 s, 1 min, 5 min) | — | **oui** |
| États des ventilateurs et des alimentations | — | **oui** |
| PoE : budget, consommation, état du PSE ; par port état, classe, puissance, tension, courant | — | **oui** |
| État du lien, état administratif, vitesse, duplex par port ; alertes lien coupé / half duplex | — | **oui** |

Les deux templates utilisent des espaces de clés (`rmon.*`, `sg300.*`) et de macros (`{$RMON.*}`,
`{$SG300.*}`) distincts : ils ne se chevauchent jamais.

## Prérequis

| | |
| --- | --- |
| Zabbix | **7.0 ou plus récent** (import vérifié avec le code d'import de 7.0, 7.4 et 8.0). |
| Équipement | Cisco Small Business **SG300 / SF300 / SG300X** (famille Sx300, micrologiciel 1.x, `sysObjectID` sous `1.3.6.1.4.1.9.6.1.83`). Développé et mesuré sur un **SG300-10P, micrologiciel 1.4.11.5**. Les autres commutateurs CISCOSB de la même génération (SG200 avec SNMP, SG500, SF302) implémentent les mêmes MIB et devraient fonctionner, sans avoir été testés. |
| Hôte | Une **interface SNMP**. Les identifiants sont sur l'interface (souvent `{$SNMP_COMMUNITY}` au niveau de l'hôte ou global ; le template n'en définit aucun). Préférez SNMPv3 `authPriv`, jamais `public`. Le commutateur doit accepter le SNMP du serveur ou du proxy Zabbix. |

Vérifiez que le commutateur répond avant de lier :

```bash
snmpget  -v2c -c "$COMMUNITY" -On <switch> 1.3.6.1.4.1.9.6.1.101.1.9.0   # rlCpuUtilDuringLast5Minutes
snmpwalk -v2c -c "$COMMUNITY" -On <switch> 1.3.6.1.2.1.105.1.3.1.1      # pethMainPseTable (modèles PoE)
```

## Installation

1. *Collecte de données → Templates → Importer*, choisir `template_cisco_sg300_snmp.yaml`.
2. Sur l'hôte : délier **Cisco IOS by SNMP** s'il est lié, puis lier **Cisco SG300 by SNMP** **et**
   **RMON by SNMP**.
3. Sur les modèles sans PoE, les découvertes du PoE ne trouvent rien. On peut désactiver les éléments *Get PoE data* et
   *Get PoE port measurements* pour économiser deux requêtes par minute (le second peut passer « non pris en charge »).
4. Ajuster les macros si besoin (voir *Macros*), par exemple `{$SG300.IF.TYPE.MATCHES}` pour inclure
   les agrégats de liens.

## Fonctionnement

- **Une requête SNMP par groupe de données** : chaque groupe est un élément maître `walk[]` sans
  historique, chaque valeur un élément dépendant (*SNMP walk value*) :

  | Élément maître | Clé | OID parcourus | Intervalle |
  | --- | --- | --- | --- |
  | Get CPU data | `sg300.cpu.get` | `rlCpuUtilEnable`, `rlCpuUtilDuringLastSecond/LastMinute/Last5Minutes` | 1m |
  | Get environment data | `sg300.env.get` | `rlEnvPhysicalDescription` (tables ventilateurs et alimentations en un seul sous-arbre) | 1m |
  | Get PoE data | `sg300.poe.get` | `pethPsePortTable` (activation, détection, classe), `pethMainPseTable`, `ifName` | 1m |
  | Get PoE port measurements | `sg300.poe.port.get` | `rlPethPsePortOutputVoltage/Current/Power` | 1m |
  | Get interface state data | `sg300.if.walk` | `ifName`, `ifAlias`, `ifType`, `ifAdminStatus`, `ifOperStatus`, `ifHighSpeed`, `dot3StatsDuplexStatus` | 1m |
  | Get ENTITY-MIB data (inventory) | `sg300.entity.walk` | colonnes descriptives d'`entPhysicalTable` | 1h |

  Les chaînes système sont lues par `get[]` toutes les heures, la durée de fonctionnement toutes les
  minutes. Le SG300 répond en 6 ms environ par OID : le template coûte quelques petites requêtes par
  minute. Aucune scrutation à la seconde : le processeur de gestion de ces commutateurs est faible.
- **Valeurs qui changent rarement** (états, classes, inventaire) : *Discard unchanged with
  heartbeat* ; les données de découverte ne sont traitées qu'en cas de changement (au moins toutes
  les `{$SG300.LLD.HEARTBEAT}`). Le duplex est stocké à chaque lecture : l'alerte half duplex en compte plusieurs.
- **Processeur** : la MIB renvoie la valeur fictive 101 quand la mesure est désactivée ; une étape
  *In range 0–100* l'écarte, et l'élément *CPU utilization measurement* lève un problème INFO
  (activer la mesure avec la commande CLI `service cpu-utilization`).
- **Ventilateurs et alimentations** : un seul walk de `rlEnvPhysicalDescription`. Les emplacements
  notPresent(5) sont écartés par les filtres de découverte : un modèle sans ventilateur (SG300-10P)
  n'en découvre aucun, un modèle sans table d'alimentations (SG300-10P aussi) n'en découvre aucune,
  sans élément non pris en charge.
- **Ports PoE nommés comme l'interface** : l'index de `pethPsePortTable` est `groupe.port`, où *port*
  est l'`ifIndex` ; une étape JavaScript de la découverte le croise avec `ifName` (`1.49` → `gi1`).
  Un port sans correspondance est nommé `PoE <groupe>/<port>`.
- **Utilisation du budget PoE** = `pethMainPseConsumptionPower / pethMainPsePower × 100`, calculée
  par JavaScript (0 si la puissance nominale vaut 0).
- **Interfaces** : ports Ethernet seulement par défaut (`ifType` 6). Les agrégats (`Po1`–`Po8`,
  `ifType` 161) sont exclus car les agrégats inutilisés sont toujours down ; mettre
  `{$SG300.IF.TYPE.MATCHES}` = `^(6|161)$` pour les inclure. Le déclencheur *Link down* réagit au
  **passage** à down : les ports inutilisés n'alarment jamais.

## Macros

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$SG300.CPU.UTIL.CRIT}` | `90` | Seuil, en %, de la moyenne sur 5 minutes du processeur. Les SG300 tournent souvent à 70-85 % au repos : gardez-le haut. |
| `{$SG300.CPU.UTIL.WINDOW}` | `15m` | La moyenne sur 5 minutes doit rester au-dessus du seuil pendant toute cette durée pour lever un problème, et en dessous pendant la même durée pour le résoudre. |
| `{$SG300.FAN.STATE.NOT_MATCHES}` | `^5$` | États de ventilateur exclus de la découverte (5 = notPresent). |
| `{$SG300.HISTORY}` | `7d` | Durée de conservation de l'historique. |
| `{$SG300.ICMP.LOSS.WARN}` | `20` | Seuil d'avertissement des pertes ICMP, en %. |
| `{$SG300.ICMP.RESPONSE.TIME.WARN}` | `0.15` | Seuil d'avertissement du temps de réponse ICMP, en secondes. |
| `{$SG300.IF.NAME.MATCHES}` | `^.*$` | Noms d'interfaces à découvrir. |
| `{$SG300.IF.NAME.NOT_MATCHES}` | `^$` | Noms d'interfaces à ignorer. |
| `{$SG300.IF.TYPE.MATCHES}` | `^6$` | Valeurs d'ifType à découvrir (6 = ethernetCsmacd ; 161 = agrégat). |
| `{$SG300.IFCONTROL}` | `1` | Active (1) ou coupe (0) le déclencheur *Link down*, avec le nom d'interface en contexte. |
| `{$SG300.INTERVAL.INVENTORY}` | `1h` | Intervalle des données d'inventaire. |
| `{$SG300.INTERVAL.SLOW}` | `1m` | Intervalle des données d'état (interfaces, environnement, PoE, disponibilité). |
| `{$SG300.LLD.HEARTBEAT}` | `1h` | Les données de découverte sont traitées en cas de changement, ou au moins une fois par période. |
| `{$SG300.POE.CONTROL}` | `1` | Active (1) ou coupe (0) le déclencheur *PoE stopped delivering power*, avec le nom d'interface en contexte. |
| `{$SG300.POE.IFNAME.MATCHES}` | `^.*$` | Ports PoE à découvrir. |
| `{$SG300.POE.IFNAME.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Ports PoE à ignorer. |
| `{$SG300.POE.UTIL.WARN}` | `90` | Seuil d'utilisation du budget PoE, en % de la puissance nominale. |
| `{$SG300.PSU.STATE.NOT_MATCHES}` | `^5$` | États d'alimentation exclus de la découverte (5 = notPresent, emplacement vide). `CHANGE_IF_NEEDED` pour surveiller aussi les emplacements vides. |
| `{$SG300.SNMP.TIMEOUT}` | `5m` | Fenêtre du déclencheur *No SNMP data collection*. |
| `{$SG300.TRENDS}` | `365d` | Durée de conservation des tendances. |

## Éléments et découvertes

| Élément ou découverte | Clés | Source |
| --- | --- | --- |
| ICMP ping, pertes, temps de réponse | `icmpping`, `icmppingloss`, `icmppingsec` | vérifications simples |
| Disponibilité de l'agent SNMP | `zabbix[host,snmp,available]` | interne |
| Nom, description, contact, emplacement, object ID, durée de fonctionnement | `sg300.system.*` | SNMPv2-MIB (champs d'inventaire de l'hôte) |
| Utilisation du processeur 1 s / 1 min / 5 min, mesure activée | `sg300.cpu.util[…]`, `sg300.cpu.measurement[rlCpuUtilEnable]` | CISCOSB-rndMng |
| ENTITY-MIB chassis discovery | `sg300.chassis.model/serial/hardware/firmware/software[{#SNMPINDEX}]` | ENTITY-MIB |
| Network interfaces discovery | `sg300.if.status/admin/speed/duplex[{#IFNAME}]` | IF-MIB, EtherLike-MIB |
| Fan discovery / Power supply discovery | `sg300.fan.status[…]`, `sg300.psu.status/source[…]` | CISCOSB-HWENVIROMENT |
| PoE PSE discovery | `sg300.poe.pse.power/consumption/threshold/status/util[{#SNMPINDEX}]` | POWER-ETHERNET-MIB |
| PoE port discovery | `sg300.poe.port.admin/status/class/power/voltage/current[{#IFNAME}]` | POWER-ETHERNET-MIB, CISCOSB-POE-MIB |

Graphiques : *CPU utilization* et, par PSE, *PoE PSE N: Power* (consommée / nominale).

## Déclencheurs

Tous les noms commencent par `Cisco SG300:`. Les noms de disponibilité gardent la formulation
habituelle de Zabbix (*Unavailable by ICMP ping*, *No SNMP data collection*) pour que les cartes et
actions écrites pour les templates officiels les retrouvent.

| Déclencheur | Gravité | Condition (défaut) | Dépend de |
| --- | --- | --- | --- |
| Unavailable by ICMP ping | Haute | 3 pings consécutifs perdus | — |
| High ICMP ping loss | Avertissement | pertes > 20 % pendant 5 min | Unavailable by ICMP ping |
| High ICMP ping response time | Avertissement | moyenne > 0,15 s pendant 5 min | High ICMP ping loss |
| No SNMP data collection | Avertissement | agent SNMP indisponible 5 min | Unavailable by ICMP ping |
| Device has been restarted | Information | durée de fonctionnement < 10 min (fermeture manuelle) | — |
| High CPU utilization | Avertissement | moyenne 5 min > 90 % pendant 15 min ; résolu après 15 min ≤ 90 % | — |
| CPU utilization measurement is disabled | Information | `rlCpuUtilEnable` = false | — |
| Chassis *N*: Software version has changed | Information | nouvelle version logicielle (fermeture manuelle) | — |
| Interface *X*: Link down | Moyenne | passage du lien à down, `{$SG300.IFCONTROL}` = 1 | — |
| Interface *X*: In half-duplex mode | Avertissement | half duplex pendant 5 min, avec un lien actif tout ce temps. Fermée à la main, elle se rouvre à la lecture suivante : la désactiver sur l'hôte pour un vieil appareil half duplex | — |
| Fan / Power supply *X*: State is critical | Moyenne | critical(3) ou shutdown(4) | — |
| Fan / Power supply *X*: State is warning | Avertissement | warning(2) ou notFunctioning(6) | — |
| PoE PSE *N*: PSE is faulty | Moyenne | faulty(3) | — |
| PoE PSE *N*: PSE is off | Avertissement | off(2) | — |
| PoE PSE *N*: High power budget usage | Avertissement | > 90 % pendant 5 min ; résolu après 5 min ≤ 90 % | — |
| Interface *X*: PoE fault | Avertissement | détection fault(4) | — |
| Interface *X*: PoE stopped delivering power | Avertissement | le port quitte deliveringPower(3) pour un autre état que disabled(1) (fermeture manuelle) | PoE fault |

### Processeur : les SG300 tournent haut

Le processeur de gestion du SG300 est faible et chargé : sur le SG300-10P de référence, la moyenne
sur 5 minutes reste vers **80 %** sans aucune supervision, et entre 80 et 99 % quand il est
interrogé. Un seuil sous le niveau de repos laisserait un problème ouvert en permanence : le défaut
est donc 90 % pendant 15 minutes, avec 15 minutes sous le seuil pour la résolution. Avant de mettre
en cause le commutateur, vérifiez les intervalles de tous les templates liés : un walk
d'`etherStatsTable` prend environ 2,4 s sur ce modèle, d'où l'intervalle de 5 s de RMON by SNMP 7.0-2.

## Ce qui n'est pas couvert, et pourquoi

| Non couvert | Raison |
| --- | --- |
| Trafic, paquets, erreurs, pertes, tempêtes | Fournis par **RMON by SNMP**. |
| Température | Le SG300-10P n'expose pas de sonde fiable. `rlPhdUnitEnvParamTable` ne correspond pas à la MIB publiée sur le micrologiciel 1.4.11.5 (la colonne 11 renvoie un TimeTicks alors que la MIB place la durée de fonctionnement en colonne 14, d'autres colonnes renvoient 0 ou 2) : elle n'est pas utilisée. |
| Utilisation mémoire | Aucun objet mémoire des MIB CISCOSB n'a pu être vérifié sur un équipement réel : rien n'est collecté plutôt qu'une approximation. |
| Ventilateurs / alimentations du SG300-10P | Modèle sans ventilateur et sans table d'alimentations : les deux découvertes sont vides, c'est voulu. |
| Ventilateur ou alimentation retiré | Zabbix désactive aussitôt ses éléments, et ses alertes avec eux. La [version « plus d'alertes »](https://github.com/technomagniaque/zabbix-pcp/tree/feat/more-alerts/zabbix-templates-more-alerts/cisco-sg300) a une alerte pour cela. |
| Empilement (SG500) | Prévu (une ligne par unité), non testé. |
| `pethPsePortDetectionStatus` = otherFault(6) | Les SG300 renvoient otherFault pour la plupart des ports sans appareil alimenté : seuls fault(4) et la perte de deliveringPower sont alarmés. |
| `sysUpTime` au-delà de 497 jours | Compteur TimeTicks 32 bits : il reboucle après 497 jours et *Device has been restarted* se déclenche une fois (à fermer à la main). |

## Validation

`tools/run_checks.sh` vérifie que le YAML est exactement celui produit par
`tools/generate_template.py` (UUID déterministes : modifier le générateur, jamais le YAML), lance
`tools/validate_template.py` (UUID, références, dépendances, macros, OID — OID CISCOSB résolus dans
`mibs-sources/` — et interdiction des compteurs de trafic et d'erreurs), lance
`tools/test_preprocessing.py` (JavaScript sous Node.js ou Duktape, découvertes et étapes *SNMP walk
value* simulées sur des walks d'un SG300-10P), cherche les adresses privées et adresses MAC dans les
fichiers publiés (et votre propre liste avec `--deny-file`), puis fait passer le template dans le
**vrai code d'import de Zabbix 7.0, 7.4 et 8.0** (`tools/zabbix_import_check.php`, avec php-cli ou le
conteneur `php:8.3-cli` : `--php-docker`). `--static-only` saute l'import.

Le tableau de conformité aux directives officielles de Zabbix est dans le [README anglais](README.md).

## Historique

Voir [CHANGELOG.md](https://github.com/technomagniaque/zabbix-template-cisco-sg300/blob/main/CHANGELOG.md).
