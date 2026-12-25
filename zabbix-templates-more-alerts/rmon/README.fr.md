# RMON par SNMP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour les commutateurs, routeurs et sondes qui ont le groupe « statistics » de RMON
(RFC 2819, et RFC 3273 pour les compteurs 64 bits). Il vous dit qu'une boucle, un câble, un réglage de duplex, un lien saturé ou les statistiques
elles-mêmes ont un problème, et quoi faire. C'est le [template normal](../../zabbix-templates/rmon/), avec les mêmes éléments et les mêmes clés,
et **16 alertes de plus**. Cinq alertes qui ne pouvaient pas partir sont [corrigées](COMPARISON.md#changed-alerts).

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Sur l'appareil, activez SNMP pour la seule adresse du serveur Zabbix, et les statistiques RMON des ports si elles ne le sont pas d'origine
   (par exemple `rmon collection stats 1`), puis enregistrez sa configuration.
2. Importez `template_rmon_snmp.yaml`.
3. Sur l'hôte, ajoutez une interface SNMP (SNMPv3 si possible) et liez le template.
4. Réglez `{$RMON.INTERVAL.FAST}` selon l'appareil : un petit commutateur peut mettre plus de 2 secondes à répondre.
5. Dites-lui quels ports comptent, comme ci-dessous.

## Dire quels ports comptent

Un port sans appareil ne doit pas vous réveiller. Les alertes de port muet n'existent donc que pour les ports déclarés, par une macro sur l'hôte
avec le nom de l'interface comme contexte :

| Macro sur l'hôte | Valeur | Effet |
| --- | --- | --- |
| `{$RMON.IF.CRITICAL:"Gi1/0/1"}` | `1` | Port qui a toujours du trafic : alerte s'il n'en a plus, ou beaucoup moins que d'habitude |
| `{$RMON.UTIL.WARN:"Gi1/0/1"}` | `180` | Port dont l'appareil compte les deux sens ensemble |
| `{$RMON.ERRORS.PCT.WARN:"Gi1/0/8"}` | `5` | Vieux lien dont les erreurs sont connues |

Plusieurs ports à la fois : `{$RMON.IF.CRITICAL:regex:"^Gi1/0/(1|2)$"}`. Toutes les autres macros : [README anglais](README.md#macros).

**Un autre template surveille déjà les ports de cet appareil ?** Voyez [quoi laisser à qui](COMPARISON.md#with-another-template-on-the-same-device),
pour ne pas recevoir deux alertes pour une seule cause.

## Bon à savoir

- « Diffusion plus haute que les 7 derniers jours » a besoin de deux jours d'historique, « beaucoup moins de trafic que d'habitude » de deux
  semaines, « erreurs à chaque heure » de trois heures, et les alertes « Abnormal… » de
  quatre semaines. Une grosse copie ou un nouvel appareil peut les déclencher sans panne : `{$RMON.ANOMALY.CONTROL}` à `0` les coupe pour un port.
- La charge pour l'appareil est presque la même qu'avec la version normale : une petite requête de plus par minute.
- Un appareil qui n'a que la table etherStats (ni compteurs 64 bits, ni nom, ni vitesse, ni tailles de trames) fonctionne.

## Essais

- Chaque alerte ajoutée ou corrigée a été déclenchée puis fermée sur un Zabbix 8.0 jetable, avec les réponses SNMP d'un commutateur simulé, puis d'un appareil
  sans les parties facultatives.
- **Cette version n'a pas encore été liée à un vrai appareil**, et ses seuils n'ont pas été comparés à l'historique d'un vrai commutateur.

## Licence

MIT, voir [`LICENSE`](LICENSE).
