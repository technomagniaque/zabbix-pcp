# Poste Linux suivi par PCP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour un poste de travail Linux suivi par Performance Co-Pilot (PCP) et
[`zabbix-agent2-plugin-pcp`](../../zabbix-agent2-plugins/). Il vous dit qu'un disque est en train de lâcher, qu'un partage NFS refuse vos fichiers ou
devient lent, que la collecte elle-même s'est arrêtée, et quoi faire. C'est le [template normal](../../zabbix-templates/linux-workstation-pcp/), avec
les mêmes éléments et les mêmes clés, et **20 alertes de plus**.

**Un poste éteint, en veille ou qui démarre ne déclenche rien.** Une durée se compte en valeurs vraiment reçues, et une alerte sur des valeurs absentes
exige la preuve que le poste tourne.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Installez le greffon et ses deux profils comme pour la [version normale](../../zabbix-templates/linux-workstation-pcp/README.fr.md#déploiement). Les fichiers sont les mêmes dans les deux versions.
2. Importez un des deux templates et liez-le à l'hôte :
   - `template_linux_workstation_pcp_agent2.yaml` : Zabbix se connecte au poste (contrôles passifs) ;
   - `template_linux_workstation_pcp_agent2_active.yaml` : le poste se connecte à Zabbix (contrôles actifs), pour un portable qui change de réseau.
3. Les alertes sur les disques demandent le module `smart` de PCP, et celles sur les partages NFS le module `nfsclient` : lancez `./Install` en root
   dans `/var/lib/pcp/pmdas/smart/` et `/var/lib/pcp/pmdas/nfsclient/`. Sans eux, ces alertes n'existent pas et rien n'est en erreur.

Pour suivre aussi la mémoire, les services, la carte graphique et le réseau, ajoutez [`linux-kernel-hw`](../linux-kernel-hw/) et
[`linux-hw-gpu`](../linux-hw-gpu/). Rien n'est annoncé deux fois, sauf un processus tué par manque de mémoire.

## Limites à régler d'abord

| Cas | Macro |
|---|---|
| SSD qui accepte 70 °C | `{$PCPWS.SMART.TEMP.WARN:"sda"}`, `{$PCPWS.SMART.TEMP.HIGH:"sda"}` |
| Vieux disque dont les secteurs remplacés n'augmentent plus | `{$PCPWS.SMART.REALLOC.WARN:"sda"}`, juste au-dessus du nombre actuel |
| Disque USB souvent débranché | désactivez « Disk no longer gives any value » pour lui, ou fermez le problème à la main |
| Partage derrière un lien lent ou un VPN | `{$PCPWS.NFS.READ.MS.MAX:"/point/de/montage"}`, `{$PCPWS.NFS.WRITE.MS.MAX:"/point/de/montage"}` |

Si vous changez un intervalle, gardez une unité (`1s`, `30s`) : les alertes s'en servent pour compter les valeurs.

Toutes les macros : [README anglais](README.md#macros).

## Essais

- Importé par le code d'import de Zabbix 7.0, 7.4 et 8.0.
- Essai réel sur un Zabbix 8.0 jetable, versions passive et active : chacune des 20 alertes ajoutées et « pmcd unreachable » sont parties une fois, puis se sont refermées. Rien n'est parti pendant que le poste était éteint ou démarrait.
- Avec les macros d'origine, sur un hôte neuf sans aucune valeur, puis avec des valeurs normales : aucun déclencheur en état inconnu, aucun élément non pris en charge, aucun problème.
- L'essai réel a montré que « Slow values stopped arriving » pouvait partir au retour du module linux de pmcd. C'est corrigé.
- Le sens des valeurs NFS, SMART et de l'état des modules a été vérifié dans le code source de PCP.
- **Pas d'essai sur un vrai hôte.** Les seuils n'ont pas été comparés à un vrai historique, et les pannes elles-mêmes ont seulement été simulées.

## Licence

MIT, voir [`LICENSE`](LICENSE).
