# Linux Kernel and Hardware Telemetry by Zabbix agent, plus d'alertes (FR)

Template Zabbix (export `7.0`) qui surveille le noyau Linux, systemd et le matériel, et prévient quand quelque chose ne va pas.
C'est le [template normal](../../zabbix-templates/linux-kernel-hw/), avec les mêmes éléments et les mêmes clés, et **34 alertes de plus**.

> Un hôte prend cette version **ou** la version normale, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique : [guide (anglais)](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (anglais).

## Ce qu'il signale

- **Mémoire** : processus tués par le noyau, nœud NUMA plein, attente de mémoire, swap plein, échanges continus avec le swap.
- **Stockage et noyau** : tâches bloquées sur un disque ou un partage réseau, erreur grave ou avertissement du noyau.
- **Services** : plusieurs unités en échec ensemble, redémarrages en boucle, unités disparues.
- **Matériel** : erreurs du processeur, mémoire ECC, erreurs PCIe, disque NVMe qui disparaît, chaleur.
- **Réseau** : table des connexions suivies, retransmissions TCP, datagrammes UDP perdus, traitement des paquets à bout de temps.
- **Collecte** : données absentes ou irrégulières.

## Prérequis

- Serveur Zabbix 7.0 ou plus récent ; agent Zabbix ou agent 2 (6.0 ou plus récent) sur un hôte Linux.
- Les éléments ajoutés lisent `/proc` et `/sys` par les clés natives `vfs.file.contents`, `vfs.file.regexp` et `vfs.dir.get`, avec
  l'utilisateur de l'agent, jamais en root. Si l'agent utilise `AllowKey` / `DenyKey`, il faut les autoriser.
- Un hôte sans le matériel ou la fonction du noyau (swap, ECC, NUMA, PSI, suivi des connexions) n'a simplement pas de valeur.

## Installation

```bash
sudo install -m 0755 -o root -g root files/linux-telemetry.sh /usr/local/bin/linux-telemetry.sh
# Agent 2 (agent de première génération : /etc/zabbix/zabbix_agentd.d/, puis redémarrer zabbix-agent)
sudo install -m 0644 -o root -g root files/20-linux-telemetry.conf /etc/zabbix/zabbix_agent2.d/20-linux-telemetry.conf
sudo systemctl restart zabbix-agent2
zabbix_agent2 -t 'linux.telemetry[slow]'
```

Importer ensuite **un** des deux fichiers et lier le template à l'hôte : `template_linux_kernel_hw_zabbix_agent.yaml` (le serveur
interroge l'agent) ou `template_linux_kernel_hw_zabbix_agent_active.yaml` (l'agent envoie au serveur).

Avec le collecteur de la version normale ou le plugin Go, tout marche sauf les alertes de redémarrage en boucle ; une alerte
*Information* le signale.

## Dans un conteneur

Un conteneur (LXC, Docker) voit les processus tués, les nœuds NUMA et les compteurs matériels de **son hôte**. Mettre cette version sur
l'hôte et la version normale dans le conteneur, sinon la même panne alerte deux fois.

## Macros

Celles de la version normale ne changent pas. Les macros ajoutées et leurs valeurs sont dans le [README anglais](README.md#macros).
Garder chaque fenêtre `{$LKH.*NODATA*}` au moins deux fois plus longue que `{$LKH.HEARTBEAT}` : une valeur inchangée n'est enregistrée
qu'une fois par battement, une fenêtre plus courte donne donc de fausses alertes d'absence de données.
Pour changer un seuil sur un seul objet, ajouter son nom en contexte, par exemple `{$LKH.NUMA.AVAIL.MIN.WARN:"0"}`.

## Licence

MIT — voir [`LICENSE`](LICENSE).
