# Dell iDRAC6 by SNMP, plus d'alertes (FR)

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour l'iDRAC6 des serveurs Dell PowerEdge de 11e génération. Il prévient quand le
matériel a un problème, dit **quelle pièce est en cause**, et signale quand l'iDRAC6 lui-même n'est plus fiable. C'est le
[template normal](../../zabbix-templates/dell-idrac6/), avec les mêmes éléments et les mêmes clés, et **34 alertes de plus**.

> Un hôte prend cette version **ou** la version normale, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique : [guide (anglais)](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (anglais).

## Ce qui marche sans les traps, et ce qui les demande

Un iDRAC6 ne répond qu'un seul état de santé pour tout le serveur. Le nom de la pièce en panne n'est que dans les traps qu'il envoie.

| | Rien à configurer | Avec les traps |
|---|---|---|
| Alertes de la version normale | oui | oui |
| État critique qui dure, état instable, inconnu ou absent | oui | oui |
| iDRAC6 muet ou qui redémarre, adresse changée, demandes SNMP refusées | oui | oui |
| **Ventilateur, alimentation, redondance, température, tension, pile, capot, processeur, journal plein, chien de garde, puissance, carte SD** | non, ces alertes restent muettes | oui |

## Installation

1. Importer `template_dell_idrac6_snmp.yaml`.
2. Sur l'hôte, ajouter une interface SNMP (SNMPv2, adresse de l'iDRAC6, port 161, sa communauté) et lier le template.
3. Configurer les traps, ci-dessous.

## Configurer les traps

**Sur le serveur Zabbix**, suivre le [manuel de Zabbix](https://www.zabbix.com/documentation/current/en/manual/config/items/itemtypes/snmptrap) :
`snmptrapd` avec un récepteur, et `StartSNMPTrapper=1`. Le récepteur doit écrire le numéro du trap, comme le fait `zabbix_trap_receiver.pl`.
L'interface SNMP de l'hôte doit porter l'adresse de l'iDRAC6 : c'est elle qui sert à retrouver l'hôte.

**Sur l'iDRAC6**, dans sa page web (noms du micrologiciel 1.95 et suivants) :

1. *System > Alerts > Platform Events* : cocher *Enable Platform Event Filter Alerts*, puis *Generate Alert* pour chaque événement. Laisser
   l'*action* sur *None*, sauf si l'iDRAC6 doit arrêter ou redémarrer le serveur.
2. *System > Alerts > Traps Settings* : entrer l'adresse du serveur Zabbix, l'activer, et entrer la communauté. Dell demande la même que pour la lecture.
3. Cliquer sur *Send* sous *Test Trap*. L'élément « Last platform event » doit montrer `[test] info: Test trap (1001)`. Si le texte n'arrive que
   dans « SNMP traps (fallback) », votre micrologiciel donne un autre numéro à ce test ; si rien n'arrive, vérifier le pare-feu (UDP 162).

Un trap circule en clair, communauté comprise : le garder sur un réseau d'administration.

## Macros

Celles de la version normale ne changent pas. Les macros ajoutées et leurs valeurs sont dans le [README anglais](README.md#macros).

- Une alerte née d'un trap se ferme quand l'événement de fin est arrivé et que l'état global est bon. Sinon, elle se ferme après
  `{$IDRAC6.TRAP.KEEP}` si l'état global est bon, ou à la main (attendre 2 minutes, sinon elle se rouvre une fois). « System event log is full » attend que le journal soit vidé.
- Un iDRAC6 est lent. S'il répond tard, monter `{$IDRAC6.INTERVAL.SLOW}` à `1m` ou `2m` ; aucune alerte n'a besoin de 30 secondes.

**Essais** : chaque alerte ajoutée est partie puis retombée sur un serveur Zabbix 8.0 jetable. Les valeurs lues ont été vérifiées sur un vrai iDRAC6
(2.92), **mais pas les traps** : leurs numéros viennent de la MIB de Dell et la liste des événements, de son guide.

## Licence

MIT — voir [`LICENSE`](LICENSE).
