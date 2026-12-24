# MikroTik RouterOS par SNMP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour les routeurs et commutateurs MikroTik sous RouterOS 7. Il vous dit que l'accès
Internet, un port, un câble, un module, une alimentation ou le routeur lui-même a un problème, et quoi faire. C'est le
[template normal](../../zabbix-templates/mikrotik-mib/), avec les mêmes éléments et les mêmes clés, et **43 alertes de plus**.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Sur le routeur, activez SNMP pour la seule adresse du serveur Zabbix.
2. Importez `template_mikrotik_mib_snmp.yaml`.
3. Sur l'hôte, ajoutez une interface SNMP (SNMPv2, port 161, sa communauté) et liez le template.
4. Dites-lui quels ports comptent, comme ci-dessous.

## Dire quels ports comptent

Un port débranché exprès ne doit pas vous réveiller. Aucune alerte *High* de lien perdu n'existe donc tant qu'un port n'est pas déclaré, par une
macro sur l'hôte avec le nom de l'interface comme contexte :

| Macro sur l'hôte | Valeur | Effet |
| --- | --- | --- |
| `{$MIKROTIK.IF.WAN:"ether1"}` | `1` | Accès Internet : coupé, muet ou instable. Les interfaces `pppoe-out…` et `lte…` sont déjà déclarées |
| `{$MIKROTIK.IF.CRITICAL:"sfp-sfpplus1"}` | `1` | Port qui ne doit jamais tomber : lien principal, serveur, point d'accès |
| `{$MIKROTIK.IF.TUNNEL:"wg-site2"}` | `1` | Tunnel VPN qui a toujours du trafic, par exemple avec un keepalive |
| `{$MIKROTIK.IF.BANDWIDTH:"pppoe-out1"}` | `500M` | Vrai débit de la ligne. Sans lui, une interface PPPoE n'a pas de vitesse, donc pas d'alerte de saturation |
| `{$MIKROTIK.IF.SPEEDCONTROL:"ether8"}` | `0` | Ordinateur qui baisse sa vitesse quand il dort |
| `{$MIKROTIK.IFCONTROL:"ether8"}` | `0` | Aucune alerte quand ce lien tombe ou change sans cesse |

Plusieurs ports à la fois : `{$MIKROTIK.IF.CRITICAL:regex:"^(ether2|ether3)$"}`. Une interface **désactivée** dans RouterOS ne déclenche jamais
les alertes *High*. Toutes les autres macros : [README anglais](README.md#macros).

## Bon à savoir

- Les alertes qui comparent aux 7 derniers jours (température, tension, ventilateur, lumière, état, connexions) ont besoin d'un jour d'historique.
- Après un changement voulu (autre alimentation, autre module), elles se ferment seules en quelques jours.

## Essais

- Chaque alerte ajoutée a été déclenchée puis fermée sur un Zabbix 8.0 jetable, avec les réponses SNMP d'un routeur simulé.
- Les seuils des interfaces, du processeur, de la température, des connexions et des baux ont été comparés à l'historique d'un vrai routeur.
  **La lecture SNMP ajoutée n'a pas encore été essayée sur un vrai routeur.** Ventilateurs, alimentations, PoE, modules à fibre, VRRP, Netwatch, LTE et
  plages d'adresses ont seulement été simulés.

## Licence

MIT, voir [`LICENSE`](LICENSE).
