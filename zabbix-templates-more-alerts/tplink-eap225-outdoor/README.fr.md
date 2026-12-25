# TP-Link EAP225-Outdoor par SNMP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour le point d'accès TP-Link EAP225-Outdoor. Il vous dit que le Wi-Fi est arrêté, que plus
personne ne peut s'y connecter, que le point d'accès redémarre sans cesse ou que son câble extérieur s'abîme, et quoi faire. C'est le
[template normal](../../zabbix-templates/tplink-eap225-outdoor/), avec les mêmes éléments et les mêmes clés, et **16 alertes de plus**.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Sur le point d'accès, activez SNMP pour la seule adresse du serveur Zabbix.
2. Importez `template_tplink_eap225_outdoor_snmp.yaml`.
3. Sur l'hôte, ajoutez une interface SNMP et liez le template.

## Deux réglages à vérifier

| Votre cas | Macro sur l'hôte |
| --- | --- |
| L'injecteur PoE ou le port du commutateur ne dépasse pas 100 Mbit/s | `{$EAP225.IF.SPEED.MIN}` = `100`, sinon « Ethernet speed degraded » reste ouverte |
| Le Wi-Fi est coupé à heures fixes, par exemple la nuit | `{$EAP225.WIFI.CONTROL}` = `0`, sinon une alerte s'ouvre chaque soir |

Toutes les autres macros : [README anglais](README.md#macros).

## Bon à savoir

- « Aucun client, contrairement aux 3 dernières semaines à cette heure » a besoin de 3 semaines d'historique. Elle ne s'ouvre que pour une heure où quelqu'un était
  toujours connecté, chacune de ces semaines : une nuit vide n'ouvre rien.
- Avec moins de 5 clients d'habitude, « Tous les clients sont partis en même temps » ne s'ouvre jamais : l'alerte précédente fait ce travail, une heure plus tard.
- Un point d'accès revenu à ses réglages d'usine ne répond plus en SNMP : « SNMP muet alors que le ping répond » est alors le seul signe.
- Gardez `{$EAP225.INTERVAL.FAST}` à `1s` si possible : les débits sont stockés en nombres entiers, et avec un intervalle plus long, une trame abîmée de temps en temps compte pour zéro.
- Charge ajoutée au point d'accès : une lecture de deux valeurs par interface, une fois par minute.
- Le processeur, la mémoire, la température, le canal et le signal ne sont pas donnés par SNMP : ce template ne peut pas les surveiller.

## Essais

- Chaque alerte ajoutée a été déclenchée puis fermée sur un Zabbix 8.0 jetable, avec les réponses SNMP d'un point d'accès simulé qui a la table d'interfaces d'un vrai,
  puis d'un point d'accès sans les valeurs facultatives, inondé, qui perd des paquets et qui redémarre.
- **Cette version n'a pas encore été liée à un vrai point d'accès.** Ce qui reste à vérifier est listé [ici](COMPARISON.md#not-verified-on-a-real-access-point).

## Licence

MIT, voir [`LICENSE`](LICENSE).
