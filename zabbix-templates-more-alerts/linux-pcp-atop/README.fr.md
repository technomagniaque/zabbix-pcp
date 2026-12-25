# Performances Linux à la façon d'atop par PCP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour un serveur ou un poste Linux suivi par Performance Co-Pilot (PCP) et
[`zabbix-agent2-plugin-pcp`](../../zabbix-agent2-plugins/). Il vous dit **pourquoi une machine est lente ou figée** : disque qui ne répond plus, volume qui
retient ses écritures, cœur bloqué dans une boucle, programme qui prend toute la mémoire, serveur NFS disparu, lien réseau plein. C'est le
[template normal](../../zabbix-templates/linux-pcp-atop/), avec les mêmes éléments et les mêmes clés, **35 alertes de plus** et un élément de plus.

**Une machine éteinte, en veille ou qui démarre ne déclenche rien.** Une durée se compte en valeurs vraiment reçues (rien pendant les 4 premières minutes), et une alerte sur des valeurs
absentes exige la preuve que la machine tourne.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Installez le greffon et copiez les deux profils de `files/` dans `/etc/zabbix/pcp-profiles/`, comme pour la [version normale](../../zabbix-templates/linux-pcp-atop/README.fr.md). Les fichiers sont les mêmes dans les deux versions.
2. Importez un des deux templates et liez-le à l'hôte :
   - `template_linux_pcp_atop_agent2.yaml` : Zabbix se connecte à la machine (contrôles passifs) ;
   - `template_linux_pcp_atop_agent2_active.yaml` : la machine se connecte à Zabbix (contrôles actifs), pour un portable ou un hôte derrière un NAT.
3. Si [`linux-workstation-pcp`](../linux-workstation-pcp/) est lié au même hôte, mettez-y `{$ATOP.COLLECTOR.ALERTS}` à `0` : une panne de pmcd ouvre alors une alerte, pas deux.
   Pour les autres templates, voir [le tableau](COMPARISON.md#with-other-templates-on-the-same-host).

Les alertes de pression (PSI) demandent un noyau qui les fournit (`/proc/pressure`), et celles sur les processus le module `proc` de PCP, présent d'origine.
Sans eux, ces alertes attendent des valeurs et ne s'ouvrent jamais.

## Limites à régler d'abord

| Cas | Macro |
|---|---|
| Cœur réservé à une machine virtuelle, toujours occupé | `{$ATOP.CORE.IDLE.MIN:"cpu5"}` = `0` |
| Base de données ou machine virtuelle prévue pour prendre presque toute la mémoire | `{$ATOP.HOG.MEM.PCT.WARN}` |
| Serveur dont les disques ne s'arrêtent jamais, ou pilote qui garde toujours un processus bloqué | `{$ATOP.PROC.STUCK.MIN}` |
| Disque USB, disque dur à pistes superposées (SMR) | `{$ATOP.DISK.READ.MS.WARN:"sdc"}`, `{$ATOP.DISK.WRITE.MS.WARN:"sdc"}` |
| Baie rapide qui travaille avec de longues files | `{$ATOP.DISK.QUEUE.WARN:"nvme0n1"}`, `{$ATOP.DM.QUEUE.WARN:"vg-data"}` |
| Hôte avec des conteneurs | `{$ATOP.NET.FILTER.NOT_MATCHES}` = `^(lo\|veth.*)$` |

Si vous changez un intervalle, gardez une unité (`1s`, `30s`) : les alertes s'en servent pour compter les valeurs.

Toutes les macros : [README anglais](README.md#macros).

## Essais

- Importé par le code d'import de Zabbix 7.0, 7.4 et 8.0.
- Les expressions ont été calculées hors de Zabbix avec les valeurs de `tools/live_scenarios.py` : chacune des 35 alertes ajoutées et des 15 corrigées s'est ouverte une fois puis refermée, et rien ne s'est ouvert pendant que la machine était éteinte ou démarrait. Elles ont aussi été calculées sans les métriques que certaines machines n'ont pas (vitesse d'un lien Wi-Fi, swap, PSI, NFS, device mapper) : aucune alerte ne reste à l'état inconnu. Cela ne remplace pas l'essai ci-dessous.
- **Pas encore fait** : essai réel sur un Zabbix jetable, et évaluation avec les macros d'origine.
- **Pas d'essai sur un vrai hôte.** Les seuils n'ont pas été comparés à un vrai historique. Le sens et l'unité des valeurs principales ont été lus avec `pminfo` sur une machine.

## Licence

MIT, voir [`LICENSE`](LICENSE).
