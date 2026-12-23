# RMON by SNMP — template Zabbix

Template Zabbix générique, indépendant du constructeur, pour le groupe statistiques de RMON :
**RFC 2819 RMON-MIB `etherStatsTable`**, avec les **compteurs 64 bits de la RFC 3273 HC-RMON-MIB**
quand l'équipement les fournit. Il transforme les compteurs RMON par port de n'importe quel switch,
routeur ou sonde en débits (trafic, paquets, broadcast/multicast, erreurs de trame, tailles de
trame) et alerte sur les erreurs de trame, les **tempêtes broadcast/multicast** et les **anomalies
par rapport aux semaines précédentes**.

- Auteur : technomagniaque — <https://github.com/technomagniaque/zabbix-template-rmon>
- Licence : MIT
- Version du template : `7.0-1` (format d'export 7.0)
- English version: [README.md](https://github.com/technomagniaque/zabbix-template-rmon/blob/main/README.md)

## Prérequis

| | |
| --- | --- |
| Zabbix | **7.0 ou plus récent** (la CI le passe dans le code d'import réel de 7.0, 7.4 et 8.0). Items `walk[]` et prétraitements *SNMP walk* depuis 6.4 ; `baselinedev`/`baselinewma` depuis 6.0 ; `trendavg` depuis 5.4. |
| Équipement | Agent SNMP v1/v2c/v3 qui expose `etherStatsTable` (`1.3.6.1.2.1.16.1.1`). `etherStatsHighCapacityTable` (`1.3.6.1.2.1.16.1.7`) et les noms IF-MIB (`ifName`, `ifDescr`, `ifAlias`, `ifHighSpeed`) sont utilisés s'ils existent. |
| Hôte | Une **interface SNMP**. La communauté ou les identifiants SNMPv3 sont sur l'interface (en général `{$SNMP_COMMUNITY}` au niveau hôte ou global ; le template ne la définit pas, aucun identifiant n'est livré avec). Préférer SNMPv3 `authPriv`, jamais `public`. |

Vérifier que l'équipement répond avant de lier :

```bash
snmpwalk -v2c -c "$COMMUNAUTE" -On <equipement> 1.3.6.1.2.1.16.1.1.1.2   # etherStatsDataSource : une ligne par entrée RMON
snmpwalk -v2c -c "$COMMUNAUTE" -On <equipement> 1.3.6.1.2.1.16.1.7.1.4   # octets HC : compteurs 64 bits disponibles
```

Beaucoup de switchs ne remplissent `etherStatsTable` que pour les ports où les statistiques RMON
sont activées (ex. Cisco IOS : `interface Gi1/0/1` puis `rmon collection stats 1 owner zabbix`). Une
table vide déclenche l'alerte INFO *etherStatsTable is empty*.

## Installation

1. *Data collection → Templates → Import*, choisir `template_rmon_snmp.yaml`.
2. Lier **RMON by SNMP** à un hôte qui a une interface SNMP.
3. Adapter `{$RMON.INTERVAL.FAST}` à la taille de l'équipement (voir *Avertissement de charge*) et
   les seuils par macros de contexte si besoin (voir *Réglages*).

## Fonctionnement

- **Deux requêtes SNMP par équipement, quel que soit le nombre de ports.** `rmon.ether.stats.get`
  parcourt `etherStatsEntry` et `etherStatsHighCapacityEntry` toutes les `{$RMON.INTERVAL.FAST}` ;
  chaque débit est un item dépendant de ce walk (*SNMP walk value* + *Change per second*).
  `rmon.ether.control.get` lit les colonnes de contrôle et les noms IF-MIB toutes les
  `{$RMON.INTERVAL.SLOW}`.
- **Découverte** : chaque `etherStatsIndex` est relié à son interface. `etherStatsDataSource` vaut
  `ifIndex.N` (RFC 2819), donc `{#IFINDEX}` = N et `{#IFNAME}` = `ifName.N` (sinon `ifDescr.N`, sinon
  `etherStats.<index>` si la source n'est pas une interface). Les données de découverte ne sont
  retraitées que si elles changent (au moins toutes les `{$RMON.LLD.HEARTBEAT}`).
- **64 bits quand c'est possible** : pour chaque entrée, le script de découverte pointe octets,
  paquets et les six tranches de taille vers `etherStatsHighCapacityTable` (Counter64) si
  l'équipement l'a, sinon vers les colonnes 32 bits d'`etherStatsTable` (l'item *Counter width*
  l'indique). Broadcast, multicast et erreurs n'existent qu'en Counter32 (HC-RMON n'a pas d'équivalent).
- **Débordements de compteurs** : *Change per second* écarte un échantillon dont le compteur a
  reculé ; un tour de compteur ou un redémarrage de l'agent coûte un échantillon, jamais un pic. En
  32 bits, l'intervalle doit rester sous le temps de tour `2^32 × 8 / débit` : 34 s à 1 Gbit/s,
  3,4 s à 10 Gbit/s. À 1 s, les compteurs 32 bits sont sûrs jusqu'à ~34 Gbit/s.
- RMON compte **toutes les trames vues sur le segment** de la source. Sur un port de switch, la
  plupart des implémentations ne comptent que le sens reçu, certaines les deux sens : à garder en
  tête pour lire le trafic et régler `{$RMON.STORM.UTIL.CRIT}`.

### Avertissement de charge (`{$RMON.INTERVAL.FAST}` = 5s par défaut)

La valeur par défaut est de 5 s depuis la version 7.0-2 (elle était de 1 s). Mesure sur un Cisco
SG300-10P : un walk d'`etherStatsTable` (378 valeurs) prend **2,35 s** ; à 1 s, le processeur de
gestion restait à 95-99 % et les données ne pouvaient de toute façon pas arriver plus vite. À 1 s,
le template fait **un bulk walk SNMP d'`etherStatsTable` par seconde** : environ 21 varbinds × ports (×2 avec HC-RMON) par seconde
traités par le processeur de l'équipement, et environ 20 valeurs par port et par seconde écrites
dans la base Zabbix (48 ports ≈ 1 000 valeurs/s). Les petits ou vieux switchs répondent au SNMP avec
un processeur de gestion faible et peuvent ralentir ou perdre des requêtes. Pour les gros ou petits
équipements, utiliser `10s` à `60s` (en 32 bits, rester sous le temps de tour ci-dessus), par hôte :
`{$RMON.INTERVAL.FAST}` = `10s`, ou `1s` sur un équipement qui répond au walk en bien moins
d'une seconde (le chronométrer d'abord avec `snmpbulkwalk`).

## Macros

Le tableau complet (valeurs par défaut et descriptions, en anglais comme dans le template) est
dans [README.md](README.md#macros). Résumé :

| Famille | Macros | Défaut |
| --- | --- | --- |
| Intervalles | `{$RMON.INTERVAL.FAST}`, `{$RMON.INTERVAL.SLOW}`, `{$RMON.LLD.HEARTBEAT}` | 5s, 30s, 1h |
| Stockage | `{$RMON.HISTORY}`, `{$RMON.TRENDS}`, `{$RMON.NODATA.TIMEOUT}` | 7d, 365d, 5m |
| Filtres LLD | `{$RMON.LLD.FILTER.IFNAME.MATCHES}`, `…NOT_MATCHES`, `{$RMON.LLD.FILTER.STATUS.MATCHES}` | `.*`, `CHANGE_IF_NEEDED`, `^1$` |
| Erreurs (par s, moyenne sur `{$RMON.ERRORS.WINDOW}` = 5m) | `CRC.WARN` / `CRC.HIGH`, `UNDERSIZE`, `FRAGMENTS`, `JABBERS` (`.WARN`), `OVERSIZE.WARN`, `COLLISIONS.WARN`, `DROPS.WARN` | 0.01 / 1, 0.01, 0.01, 0.01, 1, 0.1, 0.1 |
| Tempêtes (fenêtre `{$RMON.STORM.WINDOW}` = 1m, hystérésis `{$RMON.STORM.RECOVERY.RATIO}` = 0.8) | `BCAST.PPS.WARN/HIGH`, `BCAST.PCT.WARN/HIGH`, `MCAST.PPS.WARN/HIGH`, `MCAST.PCT.WARN/HIGH`, `STORM.PPS.MIN`, `STORM.SHARE.CRIT`, `STORM.UTIL.CRIT` | 1000/5000 pps, 20/50 %, 5000/20000 pps, 50/80 %, 100 pps, 50 %, 90 % |
| Anomalies | `{$RMON.ANOMALY.SEASONS}`, `{$RMON.ANOMALY.STDDEV.MAX}`, `{$RMON.ANOMALY.{BITS,PKTS,BCAST,MCAST,ERRORS}.MIN}` | 4 semaines, 3 σ, 10 Mbit/s, 1000, 50, 100, 0.01 |

Chaque seuil est lu avec le nom de l'interface comme contexte, ex. `{$RMON.MCAST.PCT.WARN:"Ethernet12"}`.

## Déclencheurs

Sévérités et dépendances : **un problème = une alerte**. Le niveau inférieur dépend du supérieur,
tout dépend de *No statistics data*.

| Déclencheur | Sévérité | Condition (défaut) | Rétablissement (hystérésis) | Dépend de |
| --- | --- | --- | --- | --- |
| No statistics data | Avertissement | aucun résultat de walk pendant 5 min | données revenues | — |
| etherStatsTable is empty | Info | 0 entrée | entrées > 0 | No data |
| **Storm is saturating the link** | **Désastre** | (bcast+mcast) > 50 % des paquets **et** charge fil ≥ 90 % d'`ifHighSpeed` (moy. 1 min) | part < 40 % ou charge < 72 % | No data |
| Broadcast storm | Élevé | > 5000 pps ou > 50 % des paquets | sous 80 % des deux seuils pendant 1 min | Désastre |
| High broadcast rate | Avertissement | > 1000 pps ou > 20 % | sous 80 % des deux | Broadcast storm |
| Multicast storm | Élevé | > 20000 pps ou > 80 % | sous 80 % des deux | Désastre |
| High multicast rate | Avertissement | > 5000 pps ou > 50 % | sous 80 % des deux | Multicast storm |
| High CRC/alignment error rate | Élevé | > 1 /s (moy. 5 min) | aucune seconde au-dessus pendant 5 min | No data |
| CRC/alignment errors | Avertissement | > 0,01 /s (≥ 3 erreurs en 5 min) | aucune erreur pendant 5 min | High CRC |
| Collisions | Avertissement | > 0,1 /s | idem | No data |
| Fragments | Avertissement | > 0,01 /s | idem | Collisions |
| Undersize (runts) / Jabbers | Avertissement | > 0,01 /s | idem | No data |
| Oversize frames | Info | > 1 /s | idem | No data |
| RMON probe is dropping packets | Avertissement | > 0,1 /s | idem | No data |
| etherStats entry is not valid | Info | EntryStatus ≠ valid | valid | No data |
| Abnormal broadcast / multicast rate | Avertissement | voir ci-dessous | heure suivante normale | High broadcast / multicast rate |
| Abnormal frame error rate | Avertissement | voir ci-dessous | heure suivante normale | CRC, fragments, runts, jabbers |
| Abnormal traffic / packet rate | Info | voir ci-dessous | heure suivante normale | Désastre |

Les conditions en pourcentage sont ignorées sous `{$RMON.STORM.PPS.MIN}` paquets/s. Le
déclencheur Désastre ne se déclenche jamais si la vitesse de l'interface est inconnue.

### Détection d'anomalie (lignes de base sur les tendances)

```
baselinedev(item, 1h:now/h, "w", {$RMON.ANOMALY.SEASONS}) > {$RMON.ANOMALY.STDDEV.MAX}
and trendavg(item, 1h:now/h) > baselinewma(item, 1h:now/h, "w", {$RMON.ANOMALY.SEASONS})
and trendavg(item, 1h:now/h) > {$RMON.ANOMALY.<X>.MIN}
```

La dernière heure complète est comparée à **la même heure du même jour de la semaine** des 4
semaines précédentes : plus de 3 écarts-types au-dessus de la ligne de base pondérée, et au-dessus
d'un plancher qui ignore les liens presque inactifs. Ces déclencheurs n'utilisent que des fonctions
de tendance : Zabbix les évalue **une fois par heure** ; il leur faut `{$RMON.ANOMALY.SEASONS}`
semaines de tendances avant de pouvoir se déclencher. Version minimale de ces fonctions : 6.0
(`baselinedev`, `baselinewma`), 5.4 (`trendavg`) ; le template complet exige 7.0. `forecast`/
`timeleft` n'ont pas été retenus : ils extrapolent une tendance, ils ne comparent pas à l'habituel.

## Réglages

- Par interface, par **macros de contexte** sur l'hôte : `{$RMON.MCAST.PCT.WARN:"Ethernet7"}` = `95`
  pour un port audio sur IP (AES67) ou IPTV, `{$RMON.OVERSIZE.WARN:"Ethernet1"}` = `100000` pour un
  port en trames jumbo, `{$RMON.STORM.UTIL.CRIT:"Ethernet1"}` = `180` si l'équipement compte les deux sens.
- Partir des graphiques d'une semaine normale : AVERTISSEMENT vers 3× le pic habituel, ÉLEVÉ vers 10×.
- Exclure des ports avec `{$RMON.LLD.FILTER.IFNAME.NOT_MATCHES}` (expression régulière sur `{#IFNAME}`).
- Détection plus rapide : `{$RMON.STORM.WINDOW}` = `30s` ; moins de clignotement : baisser
  `{$RMON.STORM.RECOVERY.RATIO}` (ex. `0.5`).

## Tester les alertes

Sur un segment de test ou un port dédié, jamais sur un réseau de production ; arrêter le générateur
après quelques minutes.

1. **Prétraitement** : dans l'interface, item prototype → *Test* → *Get value and test*.
2. **Seuils sans trafic** : macro de contexte très basse sur un port (ex.
   `{$RMON.BCAST.PPS.WARN:"Ethernet5"}` = `0.1`), observer le problème, retirer la macro, observer le
   rétablissement après une fenêtre (hystérésis).
3. **Broadcast / multicast contrôlés** avec `mausezahn` (paquet `netsniff-ng`) depuis une machine
   branchée sur le port surveillé :

   ```bash
   # ~2000 trames broadcast/s pendant 2 min -> « High broadcast rate » (AVERTISSEMENT)
   sudo timeout 120 mausezahn eth0 -c 0 -d 500usec -a rand -b bcast -p 64
   # ~10000 trames/s -> « Broadcast storm » (ÉLEVÉ), l'AVERTISSEMENT est masqué par dépendance
   sudo timeout 120 mausezahn eth0 -c 0 -d 100usec -a rand -b bcast -p 64
   # multicast (01:00:5e:7f:00:01 = 239.0.0.1) -> déclencheurs multicast
   sudo timeout 120 mausezahn eth0 -c 0 -d 100usec -a rand -b 01:00:5e:7f:00:01 -p 64
   ```

   Le Désastre exige une inondation proche du débit ligne (boucle volontaire sur un switch de test
   isolé) : ne pas le tester sur un réseau partagé.
4. **Erreurs** : un cordon abîmé ou un mauvais duplex forcé sur un port de test produit erreurs CRC,
   collisions et fragments.

## Conformité aux directives officielles de Zabbix

Vérifié contre <https://www.zabbix.com/documentation/guidelines/en/template_guidelines>,
<https://www.zabbix.com/documentation/guidelines/en/thosts/key_principles> et les exigences des
templates communautaires.

| Directive | État |
| --- | --- |
| Nom « X by Y », groupe `Templates/Network devices`, un tag `class` (`network`) et un tag `target` (`rmon`) | OK |
| Description avec usage, auteur, URL, licence, version ; `vendor` nom/version | OK |
| Macros en majuscules avec espace de noms (`{$RMON.…}`), suffixes `.WARN/.HIGH/.CRIT/.MIN/.MAX`, description sur chaque macro, macros de contexte pour les seuils des prototypes | OK |
| Aucun identifiant livré ; secrets en macros secrètes | OK — les identifiants SNMP restent sur l'interface de l'hôte |
| Noms d'items préfixés par la ressource, entité découverte entre crochets, items maîtres « Get … » | OK |
| Clés en minuscules `espace.composant.métrique`, `.get` pour les maîtres, `.rate` pour les débits, nom d'objet MIB en paramètre | OK |
| SNMP : OID numériques sans point initial, objet MIB dans la description | OK |
| Unités de base (`bps`, `pps`, `bit`), value maps `MIB::objet` | OK (`RMON counter width` n'est pas un objet MIB) |
| Description sur chaque item, déclencheur, règle LLD et macro | OK |
| Tag `component` de la liste officielle sur chaque item (`raw` pour les maîtres, `network` sinon) | OK ; tags en plus `interface` et `rmon` |
| Items maîtres/dépendants ; *Discard unchanged with heartbeat* sur les champs qui changent peu | OK ; l'item d'entrées garde un heartbeat d'1 min pour que `nodata()` fonctionne |
| Historique/tendances par défaut | **Écart** : `{$RMON.HISTORY}` = 7 j au lieu de 31 j, car l'intervalle par défaut de 5 s stocke ~4 valeurs/s par port (~20 à 1 s) ; tendances 365 j ; les deux en macros |
| Intervalles avec suffixes | OK ; 5 s par défaut, 1 s possible sur un équipement rapide (détection des tempêtes), documenté |
| LLD : nom en « discovery », clé `.discovery`, filtres par macros utilisateur, durée de vie 7 j, heartbeat 1 h après nettoyage JavaScript | OK |
| Intervalle LLD 1 h | **Écart** : règle dépendante dont le maître alimente aussi l'état des entrées (30 s) ; le heartbeat d'1 h rend le traitement LLD aussi rare qu'une règle à 1 h |
| Déclencheurs : noms courts préfixés, détails dans le nom d'événement, pas de `{ITEM.LASTVALUE}` dans le nom, `opdata` | OK (sauf *No statistics data*, sans valeur à montrer) |
| Seuils en macros, fonctions anti-bruit, expressions de rétablissement | OK |
| Dépendances contre les alertes en double | OK |
| Tag `scope` sur chaque déclencheur | OK |
| Mode PROBLEM unique, l'OK ferme tous les problèmes | OK (défauts) |
| Fermeture manuelle seulement pour cas particuliers | OK — seulement les anomalies (évaluées chaque heure) |
| Pas de sévérité Désastre dans un template par défaut | **Écart** : un seul Désastre, la tempête qui sature le lien, exigence explicite (une boucle fait tomber le segment) ; à changer sur l'hôte si la politique l'interdit |
| Graphes préfixés | OK |
| Tableau de bord Full HD avec widget problèmes et palette des sévérités | OK (honeycomb, problèmes, 4 graphes) ; pas de jauge : aucune valeur unique pertinente pour un équipement multiport |
| Simplicité, pas de métriques propres à un projet | OK — groupe statistiques seulement |
| Dépôt communautaire : un YAML par dossier de version, README, MIT, import sur installation neuve | OK |

## Validation (CI)

`tools/run_checks.sh` (lancé par GitHub Actions à chaque push) vérifie le YAML, le format et
l'unicité des UUID, toutes les références internes et macros, les OID contre RMON-MIB, HC-RMON-MIB
et IF-MIB, exécute les scripts JavaScript dans Duktape (le moteur intégré à Zabbix) et fait passer
le template dans le **vrai code d'import de Zabbix 7.0, 7.4 et 8.0** (validateur de schéma,
convertisseurs de version, analyseur d'expressions). Le YAML est généré par
`tools/generate_template.py` (UUID déterministes) : modifier le générateur, pas le YAML.

## Macros supplémentaires

Macros du template non documentées ailleurs dans ce fichier (descriptions en anglais, telles que dans l'export) :

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$RMON.ANOMALY.BCAST.MIN}` | `50` | Broadcast anomalies are ignored below this hourly average (pps). |
| `{$RMON.ANOMALY.BITS.MIN}` | `10000000` | Traffic anomalies are ignored below this hourly average (bits per second). |
| `{$RMON.ANOMALY.ERRORS.MIN}` | `0.01` | Error anomalies are ignored below this hourly average (errors/s). |
| `{$RMON.ANOMALY.MCAST.MIN}` | `100` | Multicast anomalies are ignored below this hourly average (pps). |
| `{$RMON.ANOMALY.PKTS.MIN}` | `1000` | Packet-rate anomalies are ignored below this hourly average (pps). |
| `{$RMON.BCAST.PCT.HIGH}` | `50` | Broadcast share of all packets (%) for a HIGH storm. |
| `{$RMON.BCAST.PCT.WARN}` | `20` | Broadcast share of all packets (%) for a WARNING storm. |
| `{$RMON.BCAST.PPS.HIGH}` | `5000` | Broadcast packets per second for a HIGH storm. |
| `{$RMON.COLLISIONS.WARN}` | `0.1` | Collisions per second for a WARNING (duplex mismatch on full duplex links). |
| `{$RMON.CRC.HIGH}` | `1` | CRC/alignment errors per second (window average) for a HIGH. |
| `{$RMON.CRC.WARN}` | `0.01` | CRC/alignment errors per second (window average) for a WARNING. |
| `{$RMON.DROPS.WARN}` | `0.1` | Probe drop events per second (RMON agent out of resources) for a WARNING. |
| `{$RMON.FRAGMENTS.WARN}` | `0.01` | Fragments per second for a WARNING. |
| `{$RMON.JABBERS.WARN}` | `0.01` | Jabbers per second for a WARNING. |
| `{$RMON.MCAST.PCT.HIGH}` | `80` | Multicast share of all packets (%) for a HIGH storm. |
| `{$RMON.MCAST.PPS.HIGH}` | `20000` | Multicast packets per second for a HIGH storm. |
| `{$RMON.MCAST.PPS.WARN}` | `5000` | Multicast packets per second for a WARNING storm. |
| `{$RMON.STORM.SHARE.CRIT}` | `50` | DISASTER storm: broadcast + multicast share of all packets (%) ... |
| `{$RMON.UNDERSIZE.WARN}` | `0.01` | Undersize (runt) frames per second for a WARNING. |

