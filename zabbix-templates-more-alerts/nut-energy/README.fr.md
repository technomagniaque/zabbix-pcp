# Énergie et coût derrière un onduleur (NUT), plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour la puissance, l'énergie et le coût de ce qui passe par un onduleur, lus dans un
fichier JSON par l'agent Zabbix. Il vous dit quand les chiffres ne sont plus complets ou justes, et quand la consommation change. C'est le
[template normal](../../zabbix-templates/nut-energy/), avec les mêmes éléments et les mêmes clés, et **12 alertes de plus**.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. L'hôte doit avoir un programme qui écrit le fichier JSON décrit dans le [contrat](../../zabbix-templates/nut-energy/CONTRAT.md).
   Il ne faut rien de plus que pour la version normale.
2. Importez `template_nut_energy_zabbix_agent.yaml` et liez-le à l'hôte.
3. Pour une alerte sur votre budget, réglez `{$NUT.ENERGY.COST.PROJECTED.MAX}`.

Ce template ne protège pas l'onduleur. La surcharge, la batterie et les pannes de courant sont suivies par [`nut`](../nut/) : utilisez les deux.

## Limites à régler d'abord

| Situation | Macro |
|---|---|
| Budget du mois | `{$NUT.ENERGY.COST.PROJECTED.MAX}` |
| Serveur qui travaille fort pendant des heures, par exemple la nuit | `{$NUT.ENERGY.POWER.RISE.MAX}` |
| Appareil derrière l'onduleur qui ne sert que par moments | `{$NUT.ENERGY.OTHERS.RISE.MAX}` et `{$NUT.ENERGY.OTHERS.DROP.MAX}` |
| Serveur dont la charge est toujours la même | désactivez « Figures are not calibrated » sur l'hôte |

Toutes les macros : [README anglais](README.md#macros).

## Essais

- Chaque alerte ajoutée a été déclenchée puis fermée sur un Zabbix 8.0 jetable, avec des valeurs simulées et les vraies durées des longues fenêtres.
- Un hôte neuf, ou sans serveur de référence, ne déclenche aucune alerte.
- **Pas essayé sur un vrai hôte.** Les seuils de consommation n'ont pas été comparés à un vrai historique.

Licence MIT : [`LICENSE`](LICENSE).
