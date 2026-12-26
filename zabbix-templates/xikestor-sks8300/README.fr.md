# XikeStor SKS8300 by SNMP — template Zabbix

Template Zabbix pour la famille de commutateurs administrables **XikeStor SKS8300-8X**
(8 × SFP+ 10G) et ses jumeaux vendus sous d'autres marques (voir *Modèles concernés*). Il surveille
la disponibilité, le système et l'inventaire du châssis, **l'utilisation du CPU, de la mémoire et de
la flash** (OID privés du firmware UNIPOE, aucune MIB publique n'existe) ainsi que **l'état du lien,
l'état administratif, la vitesse et le duplex** de chaque port.

C'est un **complément du template « RMON by SNMP »**, pas un remplaçant : il ne collecte **aucun
compteur de trafic, de paquets ni d'erreurs**. Liez les deux templates au commutateur.

- Auteur : technomagniaque
- Licence : MIT
- Version du template : `7.0-2` (format d'export 7.0)
- English version: [README.md](README.md)

## À utiliser avec « RMON by SNMP »

Ce firmware implémente le groupe statistiques de RMON-MIB (`etherStatsTable`). Le template générique
**RMON by SNMP** (version 7.0-2 ou ultérieure) en tire déjà, par port, le trafic, les paquets, le
broadcast/multicast et les erreurs de trame, avec des déclencheurs de tempête et d'anomalie. Ce
template ne reprend donc rien de tout cela et n'ajoute que ce que RMON ne voit pas.

1. Importez `template_rmon_snmp.yaml` et `template_xikestor_sks8300_snmp.yaml`.
2. Liez **les deux** templates à l'hôte du commutateur (une seule interface SNMP). Ce template ne lie
   pas RMON by SNMP lui-même : chacun se met à jour indépendamment.
3. Avec les deux templates, le commutateur reçoit trois walks SNMP par minute (états des interfaces,
   scalaires UNIPOE, et `etherStatsTable` au rythme de RMON), voir *Charge SNMP*.

| Donnée | RMON by SNMP | XikeStor SKS8300 by SNMP |
| --- | :---: | :---: |
| Trafic (bit/s), paquets, broadcast, multicast par port | **oui** | non |
| Erreurs CRC/alignement, trames trop courtes/trop longues, fragments, jabbers, collisions, pertes | **oui** | non |
| Répartition des tailles de trame, déclencheurs de tempête et d'anomalie | **oui** | non |
| Disponibilité ICMP, pertes, latence ; disponibilité de l'agent SNMP | non | **oui** |
| Uptime et détection de redémarrage, sysName / sysDescr / sysContact / sysLocation | non | **oui** |
| Inventaire du châssis (ENTITY-MIB : modèle, n° de série, BootRom, version logicielle, alerte de mise à jour) | non | **oui** |
| Utilisation CPU (moyennes 5 s, 30 s, 1 min, 5 min) | non | **oui** |
| Mémoire totale / utilisée / taux d'utilisation | non | **oui** |
| Système de fichiers flash : taille / utilisé / libre / taux d'utilisation | non | **oui** |
| État opérationnel et administratif, vitesse, duplex par port ; déclencheurs *Link down* et *half-duplex* | non | **oui** |
| Température, ventilateurs, alimentation, PoE | non | non (non exposés par le firmware) |

## Modèles concernés

Le même matériel et le même firmware sont vendus sous plusieurs marques. Tous sont des
reconditionnements du modèle Hicomdata et utilisent le firmware OEM de
**Guangdong UNIPOE IoT Technology Co., Ltd.** (numéro d'entreprise privée IANA **52208**) :

| Marque | Modèle |
| --- | --- |
| XikeStor | **SKS8300-8X** |
| ONTi | ONT-S508CL-8S |
| JT-COM | JT-FG6700-8TFM |
| Hicomdata | HK-ES3058-8P-L |

Matériel (fiche OpenWrt `xikestor/sks8300-8x`) : SoC Realtek **RTL9303** (1 cœur, 800 MHz),
512 Mo de RAM, 32 Mo de flash, 8 × SFP+ 10G et un port console.

Identité SNMP : `sysObjectID` = `1.3.6.1.4.1.52208.1.1.1.1024`, `sysDescr` et `sysName` = `Switch`
(tant que le nom d'hôte n'est pas changé). Conçu et vérifié avec le firmware `V300SP10250312`
(2025-03-12, BootRom `V2.00`). Les autres versions de firmware de la même famille devraient
fonctionner ; signalez celles qui ne fonctionnent pas, avec un walk SNMP de `1.3.6.1.4.1.52208`.

## Prérequis

| | |
| --- | --- |
| Zabbix | **7.0 ou plus récent** (l'export s'importe en 7.0, 7.4 et 8.0). Les éléments `walk[]` et les prétraitements *SNMP walk* existent depuis la 6.4. |
| Équipement | SNMP v1/v2c/v3 activé sur le commutateur. |
| Hôte | Une **interface SNMP**. La communauté ou les identifiants SNMPv3 se règlent sur l'interface (en général `{$SNMP_COMMUNITY}` au niveau de l'hôte ou global ; le template ne la définit pas, aucun identifiant n'est livré). Préférez SNMPv3 `authPriv`, jamais `public`. Les éléments ICMP nécessitent `fping` sur le serveur ou le proxy Zabbix. |

Vérifiez que le commutateur répond avant de lier le template :

```bash
snmpget  -v2c -c "$COMMUNITY" -On <switch> 1.3.6.1.2.1.1.2.0           # sysObjectID : .1.3.6.1.4.1.52208.1.1.1.1024
snmpwalk -v2c -c "$COMMUNITY" -On <switch> 1.3.6.1.4.1.52208.100.1.11  # scalaires UNIPOE : CPU, mémoire, flash
```

## Installation

1. *Collecte de données → Templates → Importer*, choisissez `template_xikestor_sks8300_snmp.yaml`
   (et `template_rmon_snmp.yaml` s'il n'est pas encore importé).
2. Liez **XikeStor SKS8300 by SNMP** et **RMON by SNMP** à l'hôte du commutateur.
3. Facultatif : rendez muet *Link down* sur les ports autorisés à tomber avec
   `{$SKS8300.IFCONTROL:"Ethernet1/0/8"}` = `0`.

## Fonctionnement

- **Un walk par groupe de données.** `sks8300.if.walk` parcourt les noms et états IF-MIB et le duplex
  EtherLike-MIB toutes les `{$SKS8300.INTERVAL.SLOW}` (1 min) ; `sks8300.unipoe.walk` parcourt la
  sous-arborescence privée UNIPOE `1.3.6.1.4.1.52208.100.1.11` (environ 17 scalaires) toutes les
  `{$SKS8300.INTERVAL.PERF}` (1 min) ; `sks8300.entity.walk` parcourt ENTITY-MIB toutes les
  `{$SKS8300.INTERVAL.INVENTORY}` (1 h). Toutes les métriques sont des éléments dépendants de ces walks.
- **Interfaces.** La découverte garde l'`ifType` 6 (`Ethernet1/0/1` … `Ethernet1/0/8`) ; l'interface
  `Vlan1` (type 136) est ignorée. La vitesse vient de `ifHighSpeed` (10000 Mbit/s sur un lien 10G,
  0 sans lien).
- **CPU.** Le firmware calcule le pourcentage d'occupation sur 5 s, 30 s, 1 min et 5 min ; le template
  les stocke tels quels. Le déclencheur utilise la valeur 1 min maintenue pendant 5 minutes.
- **Mémoire.** La mémoire totale et utilisée sont lues en octets ; *Memory utilization* est tirée du
  même walk (`utilisée × 100 / totale`), n'a pas de valeur quand le walk échoue, et donne le même pourcentage que la CLI.
- **Flash.** Le firmware expose la sortie de son listage du répertoire flash sous forme d'une chaîne
  multiligne, par exemple `Size:30.0M  Used:14.9M  Available:15.1M  Use:50%`. Des prétraitements par
  expression régulière en extraient le pourcentage et les trois tailles (affichées en M avec une
  décimale, converties en octets, 1 M = 1 048 576 octets).
- **Inventaire.** Le nom, la description, le contact et l'emplacement du système remplissent
  l'inventaire de l'hôte. Le modèle du châssis, le numéro de série, la BootRom
  (`entPhysicalFirmwareRev`) et la version logicielle (`entPhysicalSoftwareRev`, date de build du
  firmware, par exemple `250312`) sont découverts via ENTITY-MIB ; un changement de version logicielle
  génère un événement INFO.

### Charge SNMP

Le CPU de gestion est un unique cœur à 800 MHz qui montre déjà de courts pics vers 40 % d'occupation.
Les valeurs par défaut sont volontairement prudentes : deux petits walks par minute (environ 63 et
17 valeurs), un `get` de l'uptime par minute et l'inventaire une fois par heure. Ne descendez pas
`{$SKS8300.INTERVAL.PERF}` ni `{$SKS8300.INTERVAL.SLOW}` sous 30 s. Le plus gros consommateur sur ce
commutateur est RMON by SNMP : gardez son `{$RMON.INTERVAL.FAST}` à 5 s (valeur par défaut) ou plus
(un walk d'`etherStatsTable` pour 8 ports) et surveillez *CPU utilization* après l'avoir lié.

## Identification des OID privés

Le constructeur ne publie pas de MIB pour l'entreprise 52208. La sous-arborescence
`1.3.6.1.4.1.52208.100.1.11` a été parcourue trois fois, chaque fois juste après la lecture de la
sortie CLI correspondante (CPU, mémoire, flash), et les valeurs ont été appariées :

| OID (`1.3.6.1.4.1.52208.100.1.11.`…) | Signification | Utilisé | Preuve |
| --- | --- | :---: | --- |
| `.1.0` | Chaîne de puce, vaut `RTL8390` (le SoC réel est un RTL9303) | oui (info) | chaîne constante |
| `.2.0` … `.5.0` | CPU **libre** % sur 5 s, 30 s, 5 min, depuis le démarrage | non (redondant) | égal aux valeurs « idle » de la CLI |
| `.6.0` | Mémoire totale, octets (536870912) | oui | CLI « total 512 MB » |
| `.7.0` | Mémoire utilisée, octets | oui | égale au total − octets « free » de la CLI (usage 43,67 %) |
| `.8.0`, `.9.0` | Inconnu (constantes 30 et 0) | **non** | aucun équivalent CLI |
| `.10.0` (= `.13.0`) | CPU **occupé** % sur 5 s | oui | 100 − idle 5 s de la CLI, trois relevés |
| `.12.0` | Listage du répertoire flash (texte multiligne) | oui | même texte que la CLI |
| `.14.0`, `.15.0`, `.16.0`, `.17.0` | CPU occupé % sur 30 s, 1 min, 5 min, depuis le démarrage | oui (sauf `.17`) | 100 − idle CLI (30 s, 5 min, depuis le démarrage) |

Les colonnes occupé et libre sont cohérentes dans les trois relevés (par exemple 59 + 41, 21 + 79,
17 + 83, 11 + 89), ce qui confirme la correspondance. La valeur sur 1 minute n'a pas d'équivalent
« idle » dans la CLI ; elle se situe entre les valeurs 30 s et 5 min dans chaque relevé.
`tests/test_preprocessing.py` rejoue les prétraitements du template sur ces relevés.

## Macros

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$SKS8300.CPU.UTIL.CRIT}` | `90` | Seuil d'utilisation CPU (%), moyenne 1 min, maintenu 5 minutes. |
| `{$SKS8300.FLASH.UTIL.WARN}` | `90` | Seuil d'utilisation de la flash (%). Une mise à jour du firmware exige de la place libre. |
| `{$SKS8300.HISTORY}` | `7d` | Durée de conservation de l'historique. |
| `{$SKS8300.ICMP.LOSS.WARN}` | `20` | Seuil d'avertissement des pertes ICMP, en %. |
| `{$SKS8300.ICMP.RESPONSE.TIME.WARN}` | `0.15` | Seuil d'avertissement du temps de réponse ICMP, en secondes. |
| `{$SKS8300.IF.NAME.MATCHES}` | `^.*$` | Noms d'interfaces à découvrir. |
| `{$SKS8300.IF.NAME.NOT_MATCHES}` | `^$` | Noms d'interfaces à ignorer. |
| `{$SKS8300.IF.TYPE.MATCHES}` | `^6$` | Valeurs d'ifType à découvrir (6 = ethernetCsmacd). |
| `{$SKS8300.IFCONTROL}` | `1` | Active le déclencheur Link down : 1 = actif, 0 = inactif. À utiliser avec le contexte d'interface. |
| `{$SKS8300.INTERVAL.INVENTORY}` | `1h` | Intervalle de collecte de l'inventaire (chaînes système, ENTITY-MIB). |
| `{$SKS8300.INTERVAL.PERF}` | `1m` | Intervalle du walk privé UNIPOE (CPU, mémoire, flash). Le CPU de gestion est un seul cœur à 800 MHz : évitez de descendre sous 30s. |
| `{$SKS8300.INTERVAL.SLOW}` | `1m` | Intervalle des données d'état (états des interfaces, uptime, disponibilité). |
| `{$SKS8300.LLD.HEARTBEAT}` | `1h` | Les données de découverte ne sont traitées que si elles changent, ou au moins une fois par période. |
| `{$SKS8300.MEMORY.UTIL.MAX}` | `90` | Seuil d'utilisation mémoire (%), maintenu 5 minutes. |
| `{$SKS8300.SNMP.TIMEOUT}` | `5m` | Fenêtre du déclencheur « No SNMP data collection ». |
| `{$SKS8300.TRENDS}` | `365d` | Durée de conservation des tendances des éléments numériques. |

(Les descriptions du template sont en anglais ; tableau d'origine : `python3 tools/generate_template.py --macros-md`.)

## Éléments

| Nom | Clé | Intervalle / source |
| --- | --- | --- |
| ICMP ping, ICMP loss, ICMP response time | `icmpping`, `icmppingloss`, `icmppingsec` | `{$SKS8300.INTERVAL.SLOW}` |
| SNMP agent availability | `zabbix[host,snmp,available]` | `{$SKS8300.INTERVAL.SLOW}` |
| System uptime | `sks8300.system.uptime` | `{$SKS8300.INTERVAL.SLOW}` |
| System name, description, object ID, contact, location | `sks8300.system.*` | `{$SKS8300.INTERVAL.INVENTORY}` |
| Get UNIPOE system data (maître) | `sks8300.unipoe.walk` | `{$SKS8300.INTERVAL.PERF}` |
| CPU utilization (moyennes 5 s, 30 s, 1 min, 5 min) | `sks8300.cpu.util[5s\|30s\|1m\|5m]` | walk UNIPOE |
| Total memory, Used memory | `sks8300.memory.total`, `sks8300.memory.used` | walk UNIPOE |
| Memory utilization (utilisée × 100 / totale) | `sks8300.memory.util` | walk UNIPOE |
| Flash total size, used space, free space, utilization | `sks8300.flash.total\|used\|free\|util` | walk UNIPOE |
| Switch chip (reported by the firmware) | `sks8300.chip.name` | walk UNIPOE |
| Get ENTITY-MIB data (maître) | `sks8300.entity.walk` | `{$SKS8300.INTERVAL.INVENTORY}` |
| Get interface state data (maître) | `sks8300.if.walk` | `{$SKS8300.INTERVAL.SLOW}` |

## Règles de découverte

| Nom | Clé | Prototypes d'éléments |
| --- | --- | --- |
| Chassis discovery (ENTITY-MIB), classe chassis(3) | `sks8300.chassis.discovery` | Model, Serial number, Hardware revision, Boot / firmware revision, Software version |
| Network interfaces discovery, `ifType` 6 | `sks8300.if.discovery` | Operational status, Admin status, Speed, Duplex status |

## Déclencheurs

| Nom | Sévérité | Expression (résumé) |
| --- | --- | --- |
| Unavailable by ICMP ping | Haute | 3 pings échoués de suite |
| High ICMP ping loss | Avertissement | pertes > `{$SKS8300.ICMP.LOSS.WARN}` % pendant 5 min (dépend du précédent) |
| High ICMP ping response time | Avertissement | moyenne > `{$SKS8300.ICMP.RESPONSE.TIME.WARN}` s pendant 5 min |
| No SNMP data collection | Avertissement | agent SNMP indisponible pendant `{$SKS8300.SNMP.TIMEOUT}` (dépend de l'ICMP) |
| Device has been restarted | Info | uptime < 10 min |
| High CPU utilization | Avertissement | CPU 1 min > `{$SKS8300.CPU.UTIL.CRIT}` % pendant 5 min |
| High memory utilization | Moyenne | mémoire > `{$SKS8300.MEMORY.UTIL.MAX}` % pendant 5 min |
| High flash utilization | Avertissement | flash > `{$SKS8300.FLASH.UTIL.WARN}` % |
| Chassis {#ENT.NAME}: Software version has changed | Info | nouveau build du firmware (fermeture manuelle) |
| Interface {#IFNAME}: Link down | Moyenne | le port est tombé (sur changement d'état, les ports inutilisés restent silencieux) ; muet avec `{$SKS8300.IFCONTROL:"<port>"}` = 0 |
| Interface {#IFNAME}: In half-duplex mode | Avertissement | half duplex pendant 5 min, avec un lien actif tout ce temps. Demande `{$SKS8300.INTERVAL.SLOW}` à 90 s ou moins. Fermée à la main, elle se rouvre à la lecture suivante : la désactiver sur l'hôte si le half duplex y est normal |

Chaque nom de déclencheur commence par `XikeStor SKS8300: `. Les déclencheurs de disponibilité gardent
le libellé habituel de Zabbix (*Unavailable by ICMP ping*, *No SNMP data collection*) pour que les
cartes et actions écrites pour les templates officiels les reconnaissent.

## Graphiques

*CPU utilization* (4 moyennes), *Memory usage* (totale, utilisée), *Flash usage* (totale, utilisée).

## Limites connues

- **Pas de données d'environnement.** Le firmware n'a ni HOST-RESOURCES-MIB, ni ENTITY-SENSOR-MIB, ni
  UCD-SNMP-MIB, ni POWER-ETHERNET-MIB ; la CLI répond « This model does not support temperature
  reading! » et rien ne concerne les ventilateurs ou l'alimentation dans SNMP. Température,
  ventilateurs, alimentation et PoE ne sont donc pas surveillés.
- **Duplex des ports sans lien.** `dot3StatsDuplexStatus` vaut `halfDuplex` sur les ports sans lien
  (et `unknown` sur `Vlan1`). L'élément *Duplex status* l'affiche tel quel ; le déclencheur
  half-duplex ne se déclenche qu'après 5 minutes avec un lien.
- **Half duplex sur des ports SFP+.** Une fibre, un DAC et un lien 10G sont toujours en full duplex : seul un module cuivre à 10 ou
  100 Mbit/s pourrait négocier le half duplex. L'alerte reste pour ce cas ; il n'a jamais été vu en vrai sur ce commutateur.
- **Ce qui n'est pas couvert par une alerte** : un lien plus lent qu'avant (10 Gbit/s retombé à 1 Gbit/s), et un walk SNMP qui s'arrête
  alors que le commutateur répond encore. La [version « plus d'alertes »](https://github.com/technomagniaque/zabbix-pcp/tree/feat/more-alerts/zabbix-templates-more-alerts/xikestor-sks8300)
  a une alerte pour chacun. Rien sur les modules optiques (type, température, puissance optique) n'a été trouvé dans SNMP.
- **Tailles de la flash** extraites d'un texte avec une résolution de 0,1 M. Si un firmware affiche une
  autre unité (K ou G), les éléments de taille passent en *non supporté* (le pourcentage fonctionne
  toujours).
- La chaîne de puce `RTL8390` est celle que rapporte le firmware ; le matériel est un RTL9303.
- Les champs ENTITY-MIB sont génériques sur ce firmware (modèle `Switch`, révision matérielle `N/A`).

## Validation

```bash
bash tools/run_checks.sh --static-only             # générateur à jour, contrôles statiques, tests unitaires
bash tools/run_checks.sh --versions "7.0 7.4 8.0"  # + vrai pipeline d'import Zabbix (php-cli requis)
```

`tools/validate_template.py` impose aussi la règle de complément : le template ne doit interroger
aucun compteur de trafic IF-MIB, aucun objet RMON-MIB ou HC-RMON-MIB, ni les deux scalaires privés
inconnus. Le fichier YAML est généré : modifiez `tools/generate_template.py` (partie propre à
l'équipement) ou `tools/switch_common.py` (partie partagée avec d'autres templates de commutateurs),
puis relancez le générateur.

## Licence

MIT — voir [`LICENSE`](LICENSE).

## Historique

Voir [`CHANGELOG.md`](CHANGELOG.md).
