# Linux suivi par PCP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour un hôte Linux dont les valeurs du noyau, de la mémoire, de TCP, d'ext4 et des disques
NVMe sont envoyées par Performance Co-Pilot (`pcp2zabbix`). Il vous dit que la collecte elle-même a des trous, que la mémoire s'épuise, qu'un système
de fichiers ou un disque a disparu ou s'use, et quoi faire. C'est le [template normal](../../zabbix-templates/linux-pcp/), avec les mêmes éléments et
les mêmes clés, et **27 alertes de plus**.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Sur l'hôte, si la version normale n'est pas encore installée : `sudo bash files/install.sh`. Les fichiers sont les mêmes dans les deux versions.
2. Importez `template_linux_pcp_pcp2zabbix.yaml` et liez-le à l'hôte.
3. Si `pcp2zabbix@fast` n'envoie pas ses valeurs chaque seconde, mettez son intervalle en secondes dans `{$PCP.INTERVAL.FAST}`. Sinon,
   « PCP fast telemetry has holes » reste ouverte.

Pour suivre aussi les processeurs, le swap, la mémoire de chaque nœud NUMA et les températures, ajoutez [`linux-kernel-hw`](../linux-kernel-hw/).
Les deux templates se complètent. Un processus tué par manque de mémoire et les paquets réseau perdus sont annoncés par les deux.

## Limites à régler d'abord

| Hôte | Macro |
|---|---|
| Base de données avec une grande mémoire partagée | `{$PCP.SHMEM.MAX}` |
| Machine qui compile des logiciels | `{$PCP.FORKS.MAX}` |
| Base de données sur ext4 | `{$PCP.JBD2.COMMITS.MAX:"nom du journal"}` |
| Volume monté seulement pour une sauvegarde | `{$PCP.JBD2.NODATA:"nom du journal"}`, plus long que la durée où il est démonté, ou fermez le problème à la main |

Toutes les macros : [README anglais](README.md#macros).

## Essais

- Chaque alerte ajoutée a été déclenchée puis fermée sur un Zabbix 8.0 jetable, avec des valeurs simulées.
- `../tools/live_defaults.py` a aussi évalué chaque alerte avec les macros **d'origine** : aucune n'est dans un état inconnu, et les deux alertes qui lisent les tendances se déclenchent.
- Le sens des valeurs NVMe (totaux, et non débits) a été vérifié dans le code source de PCP.
- **Pas d'essai sur un vrai hôte.** Les seuils n'ont pas été comparés à un vrai historique, et les pannes elles-mêmes ont seulement été simulées.

## Licence

MIT, voir [`LICENSE`](LICENSE).
