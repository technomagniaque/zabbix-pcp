# Cisco SG300 par SNMP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour les commutateurs Cisco Small Business SG300 / Sx300. Il vous dit que le commutateur,
ses ventilateurs, ses alimentations, son PoE, sa configuration ou un de ses liens importants a un problème, et quoi faire. C'est le
[template normal](../../zabbix-templates/cisco-sg300/), avec les mêmes éléments et les mêmes clés, et **34 alertes de plus**.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

Le trafic, les trames abîmées, les tempêtes et les boucles sont laissés à [RMON par SNMP](../rmon/) : **liez les deux templates au commutateur**, puis voyez
[quoi laisser à qui](COMPARISON.md#with-rmon-by-snmp-on-the-same-switch), pour ne pas recevoir deux alertes pour une seule cause.

## Installation

1. Sur le commutateur, activez SNMP pour la seule adresse du serveur Zabbix, puis **enregistrez sa configuration**.
2. Importez `template_cisco_sg300_snmp.yaml`.
3. Sur l'hôte, ajoutez une interface SNMP (SNMPv3 si possible) et liez le template. Un modèle sans PoE, sans ventilateur ou sans seconde alimentation ne demande aucun réglage.
4. Dites-lui quels ports comptent, comme ci-dessous.

## Dire quels ports comptent

Un ordinateur éteint le soir ne doit pas vous réveiller. Un lien qui tombe n'ouvre donc qu'une alerte *Information*, sauf sur les ports déclarés, par une
macro sur l'hôte avec le nom de l'interface comme contexte :

| Macro sur l'hôte | Valeur | Effet |
| --- | --- | --- |
| `{$SG300.IF.CRITICAL:"gi1"}` | `1` | Port qui ne doit jamais tomber : alertes s'il est coupé, désactivé, instable ou plus lent qu'avant |
| `{$SG300.POE.CRITICAL:"gi3"}` | `1` | Port qui alimente un appareil important : alerte s'il ne donne plus de courant. Déclarez le port ici **ou** dans `{$SG300.IF.CRITICAL}`, pas dans les deux |
| `{$SG300.IF.SPEEDCONTROL:"gi5"}` | `1` | Port qui doit garder sa vitesse, sans être important |
| `{$SG300.IFCONTROL:"gi8"}` | `0` | Port dont les coupures ne comptent pas |
| `{$SG300.POE.CONTROL:"gi8"}` | `0` | Port dont l'appareil alimenté est souvent débranché |

Plusieurs ports à la fois : `{$SG300.IF.CRITICAL:regex:"^gi(1|2)$"}`. Toutes les autres macros : [README anglais](README.md#macros).

## Bon à savoir

- « CPU bien plus haut que les 7 derniers jours » et « l'appareil alimenté ne consomme presque rien » ont besoin de deux jours d'historique,
  « configuration non enregistrée » d'un jour.
- Charge ajoutée au commutateur : une valeur par port et par minute, quatre par port PoE toutes les 5 minutes, et une toutes les 10 minutes.
- Si « Running configuration is not saved » s'ouvre alors que tout est enregistré, mettez `{$SG300.CONFIG.UNSAVED}` à `1` : le fichier MIB se contredit sur cette valeur.
- La mémoire et la température ne sont pas lues : aucun objet fiable n'est connu sur ces commutateurs.

## Essais

- Chaque alerte ajoutée a été déclenchée puis fermée sur un Zabbix 8.0 jetable, avec les réponses SNMP d'un commutateur simulé, puis d'un petit modèle
  sans PoE, sans ventilateur ni table d'alimentations, chargé et qui redémarre.
- **Cette version n'a pas encore été liée à un vrai commutateur.** Les objets qu'elle lit en plus de la version normale sont listés
  [ici](COMPARISON.md#not-verified-on-a-real-switch).

## Licence

MIT, voir [`LICENSE`](LICENSE).
