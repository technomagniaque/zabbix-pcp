# Stockage Linux et ZFS par PCP, plus d'alertes

Template Zabbix (export `7.0`, pour Zabbix 7.0, 7.4 et 8.0) pour un serveur de stockage Linux suivi par Performance Co-Pilot (PCP) et
[`zabbix-agent2-plugin-pcp`](../../zabbix-agent2-plugins/). Il vous dit que la collecte elle-même a des trous, qu'un disque ralentit les autres, ou que
le cache ZFS, la mémoire ou le réseau a un problème, et quoi faire. C'est le [template normal](../../zabbix-templates/linux-zfs-pcp/), avec les
mêmes éléments et les mêmes clés, et **29 alertes de plus**.

> Liez cette version **ou** la normale à un hôte, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique, lisez le [guide](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (en anglais).

## Installation

1. Installez le plugin et ses deux profils comme pour la [version normale](../../zabbix-templates/linux-zfs-pcp/README.fr.md).
2. Ajoutez le troisième profil. Aucun redémarrage n'est nécessaire :

   ```bash
   install -m 0644 files/zfs-extra.metrics /etc/zabbix/pcp-profiles/
   ```

3. Importez `template_linux_zfs_pcp_agent2.yaml` et liez-le à l'hôte.

Sans l'étape 2, les alertes sur les disques, le verdict SMART, le réseau, le cache, la mémoire disponible et les redémarrages restent muettes ;
« Extra profile cannot be read » vous le dit.

## Quand la collecte a des trous

`pmcd` sert une demande à la fois. Pendant qu'il attend un module lent, jusqu'à 5 secondes, tout le monde attend, et Zabbix abandonne après son
propre délai (3 secondes par défaut). `pmlogger` lit bien plus de modules que ce template : un module que Zabbix ne demande jamais peut donc causer des trous.

1. Regardez à quelle seconde de la minute les valeurs se perdent. La même seconde chaque minute désigne `pmlogger`.
2. Trouvez le module qui a pris le plus de temps de processeur : `ps -eo time,rss,args | grep pmda`.
3. `systemctl restart pmcd` rend une vitesse normale.
4. Pour l'éviter, retirez les lignes de ce module de la configuration de `pmlogger`, ou le module lui-même (`./Remove` dans son dossier de `/var/lib/pcp/pmdas/`).

Constaté avec PCP 6.3.8 : le module `sockets` répond en 0,2 seconde au début et en plus de 5 secondes un jour plus tard, avec un nombre de sockets
constant. `pmlogger` le lit toutes les 60 secondes par défaut (`network.persocket`). On ne sait pas pourquoi il ralentit.

## Valeurs qui restent à 0

Avec PCP 6.3.8 et OpenZFS 2.4, les opérations, le débit et la latence **du pool** (`pcp.zfs.pool.*` et `pcp.zfs.pcp.pool.*`) valent toujours 0 :
le module `zfs` attend un fichier du noyau qui n'existe plus. Utilisez la latence de chaque disque, ajoutée ici.

Toutes les macros : [README anglais](README.md#macros).

## Essais

- Chaque alerte ajoutée a été déclenchée puis fermée sur un Zabbix 8.0 jetable, avec des réponses simulées du plugin.
- Les seuils ont été comparés à 30 jours d'historique et à un jour d'archives PCP d'un vrai serveur. **Le profil supplémentaire n'a pas encore été lu
  par un vrai agent.** Les pannes elles-mêmes (disque lent, demandes refusées, paquets perdus…) ont seulement été simulées.

## Licence

MIT, voir [`LICENSE`](LICENSE).
