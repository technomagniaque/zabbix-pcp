# QNAP QTS par SNMP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour les NAS QNAP sous QTS. Il vous dit qu'un disque, un groupe RAID, un volume, un ventilateur ou le
NAS lui-même a un problème, et quoi faire, **avant de perdre des données ou des sauvegardes**. C'est le [template normal](../../zabbix-templates/qnap-qts/), avec les
mêmes éléments et les mêmes clés, et **37 alertes de plus**.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Sur le NAS : *Panneau de configuration > Services réseau et de fichiers > SNMP*. Activez le service pour la seule adresse du serveur Zabbix, en SNMPv3 si possible.
2. Importez `template_qnap_qts_snmp.yaml`.
3. Sur l'hôte, ajoutez une interface SNMP et liez le template. Un modèle sans seconde alimentation, sans pool ou sans données SMART ne demande aucun réglage.

Cette version n'envoie **aucune requête de plus au NAS** que la version normale.

## L'adapter à votre NAS

| Votre cas | Macro sur l'hôte |
| --- | --- |
| Le pool est entièrement donné à des volumes épais : il n'a jamais d'espace libre, c'est voulu | `{$QNAP.POOL.FREE.WARN}` et `{$QNAP.POOL.FREE.CRIT}` = `0` |
| QTS a le droit d'arrêter un ventilateur quand le NAS est froid | `{$QNAP.FAN.STOP.CONTROL:"1"}` = `0` (numéro du ventilateur) |
| Un volume reçoit de grosses copies chaque jour | `{$QNAP.VOLUME.GROWTH.MAX:"DataVol1"}` = `30` (nom du volume) |
| Un port est souvent débranché | `{$QNAP.IFCONTROL:"eth1"}` = `0` |
| Très gros disques : une reconstruction dure des jours | `{$QNAP.RAID.SYNC.MAX}` = `96h` |

Toutes les autres macros : [README anglais](README.md#macros-added-by-this-version). Alertes possibles sans panne :
[liste](COMPARISON.md#alerts-that-can-open-without-a-fault) (en anglais).

## Bon à savoir

- **Une sauvegarde qui échoue ne se voit pas** : QTS ne le dit pas par SNMP. Surveillez aussi le logiciel de sauvegarde.
- Les alertes qui comparent aux 7 derniers jours demandent deux jours d'historique ; la date où un volume sera plein en demande un.
- Après une très grosse copie, « Will be full within weeks » peut s'ouvrir quelques jours : le rythme calculé contient cette copie.
- Le NAS numérote à la suite les attributs SMART de tous ses disques. Après l'ajout ou le retrait d'un disque, fermez à la main les alertes SMART qui n'ont pas de sens.

## Essais

- Chaque alerte ajoutée a été ouverte puis fermée sur un Zabbix 8.0 jetable, avec les réponses SNMP d'un NAS simulé. Les disques, volumes et ports sains, à côté des
  pièces en panne, n'ont rien ouvert.
- Un petit modèle a aussi été joué : un seul volume plein à 70 %, un ventilateur illisible, aucune donnée SMART, chaud, chargé, et qui redémarre.
- **Cette version n'a pas encore été liée à un vrai NAS.** Ce qui n'a jamais été vu sur un vrai : [liste](COMPARISON.md#not-verified-on-a-real-nas).

## Licence

MIT, voir [`LICENSE`](LICENSE).
