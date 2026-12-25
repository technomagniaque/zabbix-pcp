# XikeStor SKS8300 par SNMP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour les commutateurs 10G XikeStor SKS8300-8X et leurs jumeaux (ONTi ONT-S508CL-8S, JT-COM JT-FG6700-8TFM,
Hicomdata HK-ES3058-8P-L). Il vous dit que le commutateur, sa mémoire, sa configuration enregistrée ou un de ses liens importants a un problème, et quoi faire. C'est le
[template normal](../../zabbix-templates/xikestor-sks8300/), avec les mêmes éléments et les mêmes clés, et **24 alertes de plus**.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

Le trafic, les trames abîmées et les tempêtes sont laissés à [RMON par SNMP](../rmon/) : **liez les deux templates au commutateur**, puis voyez
[quoi laisser à qui](COMPARISON.md#with-rmon-by-snmp-on-the-same-switch), pour ne pas recevoir deux alertes pour une seule cause.

**Ce micrologiciel ne donne par SNMP ni température, ni puissance optique des modules** : aucune alerte ne les lit. Un module qui faiblit se voit d'abord dans les
trames abîmées de RMON, puis dans « Important port is unstable ».

## Installation

1. Sur le commutateur, activez SNMP pour la seule adresse du serveur Zabbix, puis **enregistrez sa configuration**.
2. Importez `template_xikestor_sks8300_snmp.yaml`.
3. Sur l'hôte, ajoutez une interface SNMP (SNMPv3 si possible) et liez le template.
4. Dites-lui quels ports comptent, comme ci-dessous.

## Dire quels ports comptent

Un ordinateur éteint le soir ne doit pas vous réveiller. Un lien qui tombe n'ouvre donc qu'une alerte *Information*, sauf sur les ports déclarés, par une
macro sur l'hôte avec le nom de l'interface comme contexte :

| Macro sur l'hôte | Valeur | Effet |
| --- | --- | --- |
| `{$SKS8300.IF.CRITICAL:"Ethernet1/0/1"}` | `1` | Port qui ne doit jamais tomber : alertes s'il est coupé, désactivé, instable ou plus lent qu'avant |
| `{$SKS8300.IF.SPEED.MIN:"Ethernet1/0/1"}` | `10000` | Vitesse normale la plus basse du port, en Mbit/s : l'alerte reste ouverte tant que le lien est plus lent |
| `{$SKS8300.IF.SPEEDCONTROL:"Ethernet1/0/5"}` | `1` | Port qui doit garder sa vitesse, sans être important |
| `{$SKS8300.IFCONTROL:"Ethernet1/0/8"}` | `0` | Port dont les coupures ne comptent pas |

Plusieurs ports à la fois : `{$SKS8300.IF.CRITICAL:regex:"^Ethernet1/0/(1|2)$"}`. Toutes les autres macros : [README anglais](README.md#macros).

## Bon à savoir

- Les deux alertes « bien plus haut que les 7 derniers jours » ont besoin de deux jours d'historique, « grandit semaine après semaine » de quatre semaines.
- Aucune charge ajoutée au commutateur : les trois éléments ajoutés sont calculés à partir de ce que la version normale lit déjà.

## Essais

- Chaque alerte ajoutée a été déclenchée puis fermée sur un Zabbix 8.0 jetable, avec les réponses SNMP d'un commutateur simulé, puis d'un commutateur qui ne donne
  que les valeurs de base, chargé, à la mémoire pleine, et qui redémarre.
- **Cette version n'a pas encore été liée à un vrai commutateur.** Les états jamais vus sur un vrai sont listés
  [ici](COMPARISON.md#not-verified-on-a-real-switch).

## Licence

MIT, voir [`LICENSE`](LICENSE).
