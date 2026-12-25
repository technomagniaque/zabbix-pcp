# Ubiquiti airMAX AC par SNMP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour les ponts radio Ubiquiti airMAX AC sous airOS 8 (LiteBeam 5AC, NanoBeam 5AC, PowerBeam 5AC…). Un pont coupé isole tout un
bâtiment : cette version vous dit **ce qui l'annonce**, comme une antenne qui bouge, un bruit qui monte, un lien qui décroche ou un câble qui prend l'eau, et quoi faire. C'est le
[template normal](../../zabbix-templates/ubiquiti-airmax-ac/), avec les mêmes éléments et les mêmes clés, et **18 alertes de plus**.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Sur l'appareil, activez *Services > SNMP Agent*.
2. Importez `template_ubiquiti_airmax_ac_snmp.yaml`.
3. Sur l'hôte, ajoutez une interface SNMP en **SNMPv1** (airOS 8 ne répond pas aux autres versions) et liez le template.
4. Si vous surveillez les deux extrémités du pont, réglez l'extrémité lointaine comme ci-dessous.

## Réglages à vérifier

| Votre cas | Quoi faire |
| --- | --- |
| Les deux extrémités du pont sont surveillées | Voir les trois étapes ci-dessous, sinon une coupure donne deux alertes |
| L'appareil ou son injecteur PoE ne dépasse pas 100 Mbit/s | `{$AIRMAX.IF.SPEED.MIN}` = `100`, sinon « Ethernet speed degraded » reste ouverte |
| Un deuxième port Ethernet ne sert pas | `{$AIRMAX.IFCONTROL:"eth1"}` = `0`, sinon « Link down » reste ouverte |

Toutes les autres macros : [README anglais](README.md#macros).

## Les deux extrémités d'un pont

Zabbix joint l'extrémité lointaine **à travers** le pont : quand il est coupé, elle devient muette. Sur l'hôte de l'extrémité **lointaine** :

1. `{$AIRMAX.PING.WINDOW}` = `4m` : son alerte de ping attend ainsi celle de l'extrémité proche (« Wireless link down », 2 minutes).
2. Déclencheur « Unavailable by ICMP ping » de l'hôte, onglet *Dépendances* : ajoutez « Wireless link down » **et** « Unavailable by ICMP ping » de l'extrémité proche.
3. `{$AIRMAX.LINK.CONTROL}` = `0` : seule l'extrémité proche parle alors du lien (décrochages, signal, capacité, saturation).

Donnez la même dépendance aux autres appareils du bâtiment lointain. Limites et détails : [COMPARISON.md](COMPARISON.md#both-ends-of-a-bridge).

## Bon à savoir

- Les niveaux sont négatifs : -46 dBm est 6 dB **plus faible** que -40 dBm. Les macros de baisse et de hausse sont des nombres de dB positifs.
- « Plus faible que d'habitude » compare avec la semaine finie hier, et avec celle d'il y a 4 semaines pour voir une dérive lente. Ces alertes marchent dès le lendemain de l'installation, et voient une dérive lente après 4 semaines.
- Une averse n'en ouvre aucune : il leur faut 6 à 12 heures. La neige qui reste sur l'antenne, oui.
- Après un changement voulu (canal, puissance, antenne déplacée), l'alerte reste ouverte jusqu'à ce que le nouveau niveau devienne l'habitude. Elle ne se ferme pas à la main : *supprimez son affichage* (« Suppress ») dans Zabbix, ou montez la macro.
- Aucune charge ajoutée à l'appareil. Sa température n'est pas donnée par SNMP.

## Essais

- Chaque alerte ajoutée a été déclenchée puis fermée sur un Zabbix 8.0 jetable, avec les réponses SNMP d'un appareil simulé qui a les tables d'un vrai. Le même scénario contient une averse de 20 minutes, qui n'ouvre rien.
- Essayés aussi : une extrémité station sans les valeurs facultatives, occupée et qui redémarre ; et les deux extrémités d'un pont coupé, réglées comme ci-dessus, qui donnent une seule alerte.
- **Cette version n'a pas encore été liée à un vrai appareil.** Ce qui reste à vérifier est listé [ici](COMPARISON.md#not-verified-on-a-real-device).

## Licence

MIT, voir [`LICENSE`](LICENSE).
