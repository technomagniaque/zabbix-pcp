# Linux ZFS Storage and File Services by Zabbix agent, plus d'alertes (FR)

Template Zabbix (export `7.0`) pour un serveur de stockage ZFS sous Linux, qui prévient quand un disque, le pool, un scrub, l'espace
libre, NFS ou SMB pose problème. C'est le [template normal](../../zabbix-templates/linux-zfs-nas/), avec les mêmes éléments et les mêmes
clés, et **32 alertes de plus**.

> Un hôte prend cette version **ou** la version normale, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique : [guide (anglais)](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (anglais).

## Ce qui marche sans le nouveau script, et ce qui le demande

| | Hôte prêt pour la version normale | Avec `nas.zpool.status` en plus |
|---|---|---|
| Alertes de la version normale | oui | oui |
| Pool suspendu, dégradé ou disparu, pour **tous** les pools | oui | oui |
| NFS, NFS sur RDMA ou SMB qui n'écoute plus, clients disparus | oui | oui |
| Manque de mémoire, cache écrasé, `zed` arrêté | oui | oui |
| Croissance anormale, fragmentation | oui | oui |
| Date estimée de remplissage | oui, d'après l'espace **brut** (trop optimiste) | oui, d'après l'espace **utilisable** |
| Espace utilisable presque épuisé | non | oui |
| Disque, disque de secours, journal ou cache en panne ou absent, **avec son nom** | non | oui |
| Erreurs de lecture, d'écriture et de somme de contrôle, disques lents, fichiers abîmés | non | oui |
| Scrub trop vieux, en échec, bloqué, en pause ou annulé ; resilver | non | oui |
| Total des alertes ajoutées | **16** | **32** |

Sans le script, l'élément « ZFS pool: Get detailed status » est non pris en charge, et une alerte *Information* dit ce qui n'est pas surveillé.

## Prérequis

- Serveur Zabbix 7.0 ou plus récent ; agent Zabbix ou agent 2 (6.0 ou plus récent) sur un hôte Linux avec OpenZFS.
- Le collecteur de la version normale (`files/nas-telemetry.sh`, inchangé).
- Clés natives `vfs.file.contents`, `vfs.file.regexp`, `vfs.dir.get`, `net.tcp.listen` et `proc.num` autorisées par l'agent.
- Pour `nas.zpool.status` : **OpenZFS 2.3 ou plus récent** (`zpool status -j`) et `flock` (util-linux). Rien ne tourne en root, rien n'est écrit.

## Installation

1. Installer le collecteur et sa configuration comme pour la [version normale](../../zabbix-templates/linux-zfs-nas/README.fr.md).
2. Conseillé : ajouter l'état détaillé du pool.

```bash
sudo install -m 0755 -o root -g root files/nas-zpool-status.sh /usr/local/bin/nas-zpool-status.sh
# Agent 2 (agent de première génération : /etc/zabbix/zabbix_agentd.d/, puis redémarrer zabbix-agent)
sudo install -m 0644 -o root -g root files/21-nas-zpool-status.conf /etc/zabbix/zabbix_agent2.d/21-nas-zpool-status.conf
sudo -u zabbix /usr/local/bin/nas-zpool-status.sh
sudo systemctl restart zabbix-agent2
```

3. Importer `template_linux_zfs_nas_zabbix_agent.yaml` et le lier à l'hôte.

Retour arrière : retirer ces deux fichiers et redémarrer l'agent ; les autres alertes continuent de marcher.

La réponse de `zpool status` contient les numéros de série des disques. Zabbix la réduit à l'arrivée et ne garde que des compteurs, des états
et le nom des périphériques en défaut.

## Macros

Celles de la version normale ne changent pas. Les macros ajoutées et leurs valeurs sont dans le [README anglais](README.md#macros).

La date estimée de remplissage commence après un jour de données. Elle suit le rythme des 7 derniers jours **et** celui des 2 derniers ; il faut
les deux pour une alerte. Après une grosse libération, l'alerte se ferme en 3 heures environ ; si le remplissage s'arrête sans rien libérer, en
2 jours au plus ; après une petite libération sans effet réel, elle reste ouverte. Si le remplissage reprend, elle repart.

## Licence

MIT — voir [`LICENSE`](LICENSE).
