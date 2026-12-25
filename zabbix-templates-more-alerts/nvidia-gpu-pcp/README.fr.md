# Carte NVIDIA suivie par PCP et l'agent Zabbix 2, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour les cartes graphiques NVIDIA suivies par le
[module `nvidiasmi` de PCP](../../pcp-pmdas/nvidiasmi/) et [`zabbix-agent2-plugin-pcp`](../../zabbix-agent2-plugins/). Il vous dit qu'une carte est
tombée du bus, que son ventilateur ne tourne pas, qu'elle est plus lente qu'avant, que le pilote attend un redémarrage, et quoi faire. C'est le
[template normal](../../zabbix-templates/nvidia-gpu-pcp/), avec les mêmes éléments et les mêmes clés, **13 alertes de plus** et 15 alertes corrigées.

**Un poste éteint, en veille, qui démarre, ou qui coupe sa carte pour économiser l'énergie ne déclenche rien.** Une durée se compte en valeurs vraiment
reçues, et une alerte sur des valeurs absentes exige la preuve que le poste tourne.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Installez le module, le greffon et les deux profils comme pour la [version normale](../../zabbix-templates/nvidia-gpu-pcp/README.fr.md). Les fichiers sont les mêmes dans les deux versions.
2. Importez un des deux templates et liez-le à l'hôte :
   - `template_nvidia_gpu_pcp_agent2.yaml` : Zabbix se connecte au poste (contrôles passifs) ;
   - `template_nvidia_gpu_pcp_agent2_active.yaml` : le poste se connecte à Zabbix (contrôles actifs), pour un portable qui change de réseau.
3. Sur un poste fixe ou un serveur, mettez `{$NVGPU.CARD.ALWAYS.ON}` à 1 sur l'hôte : une carte absente ou un pilote qui ne se charge pas déclenche alors une alerte *High*.

Le module lit la carte chaque seconde, ce qui peut garder éveillée la carte d'un portable et user sa batterie. Si cela compte, allongez `loop_ms` dans
`nvidiasmi.conf`, avec `{$NVGPU.FAST.INTERVAL}` et `{$NVGPU.SAMPLE.AGE.WARN}`, ou n'installez pas le module sur ce portable.

## Limites à régler d'abord

| Cas | Macro |
|---|---|
| Portable qui atteint 85 °C en jeu | `{$NVGPU.TEMP.WARN}`, `{$NVGPU.HEAT.PCT}` |
| Portable qui joue sur batterie | `{$NVGPU.CLOCK.PCT.MIN}`, plus bas ; `{$NVGPU.BRAKE.TIME}`, plus long |
| Carte qui lance son ventilateur tard | `{$NVGPU.FAN.TEMP.MIN}` |
| Mémoire vidéo remplie exprès par un modèle de langage | `{$NVGPU.VRAM.WARN}`, `{$NVGPU.VRAM.CRIT}` |
| Carte externe souvent débranchée | désactivez « GPU disappeared from nvidia-smi » pour elle |

Si vous changez un intervalle, gardez une unité (`1s`, `30s`) : les alertes s'en servent pour compter les valeurs.

Toutes les macros : [README anglais](README.md#macros).

## Essais

- Importé par le code d'import de Zabbix 7.0, 7.4 et 8.0.
- Essai réel sur un Zabbix 8.0 jetable, versions passive et active : chacune des 13 alertes ajoutées et des 15 corrigées est partie une fois puis s'est refermée.
- Avec les macros d'origine, sur un hôte neuf sans aucune valeur, puis avec 26 heures d'historique, et avec des valeurs illisibles : aucun déclencheur en état inconnu, aucun élément non pris en charge, aucun problème. L'une des cartes simulées est chaude, occupée, et ne donne ni ventilateur, ni fréquence maximale, ni lien PCIe, ni ECC.
- Une journée ordinaire d'un poste (carte chargée, arrêt, redémarrage, carte coupée pour économiser l'énergie, retour de la carte) : rien n'est parti.
- Les essais réels ont montré que cinq alertes restaient en état inconnu pour une carte qui ne donne pas toutes les valeurs : Zabbix calcule aussi l'expression de retour quand l'alerte est fermée. C'est corrigé.
- **Pas d'essai sur une vraie carte ni un vrai hôte.** Les seuils n'ont pas été comparés à un vrai historique, et les pannes ont seulement été simulées.

## Licence

MIT, voir [`LICENSE`](LICENSE).
