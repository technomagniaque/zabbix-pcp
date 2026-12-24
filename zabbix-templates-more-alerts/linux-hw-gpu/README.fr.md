# Linux Workstation Hardware and AMD GPU by Zabbix agent, plus d'alertes (FR)

Template Zabbix (export `7.0`) pour le matériel d'un poste de travail ou d'un serveur de calcul sous Linux : cartes graphiques AMD,
processeur, disques NVMe, interfaces réseau, ports RDMA. C'est le [template normal](../../zabbix-templates/linux-hw-gpu/), avec les mêmes éléments et
les mêmes clés, et **35 alertes de plus**.

> Un hôte prend cette version **ou** la version normale, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique : [guide (anglais)](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (anglais).

## Poste de travail ou serveur : un seul réglage

| Votre machine | `{$LHW.ALWAYS.ON}` | Quand elle ne répond plus |
|---|---|---|
| **Poste, portable** : éteint la nuit, ou en veille | `0` (défaut) | Rien : aucune alerte, de jour comme de nuit |
| **Serveur** : toujours allumé | `1` | Alerte *High* après `{$LHW.SILENT.TIME}` (5 min) |

Tant que la machine tourne, les alertes sont les mêmes. *Linux by Zabbix agent* a sa propre alerte quand l'agent ne répond pas, quel que soit
ce réglage : sur un poste, la désactiver sur l'hôte.

Pour n'être réveillé que par ce qui ne peut pas attendre, envoyer au téléphone *High* et plus. Ici, *High* veut dire : carte, disque ou serveur
perdu, résultats faux, température dangereuse, ou collecteur arrêté alors que la machine tourne.

## Ce qui marche sans le nouveau collecteur, et ce qui le demande

| | Collecteur de la version normale (1.0) | Collecteur de ce dossier (1.1.0) |
|---|---|---|
| Alertes de la version normale | oui, sauf les unités systemd en échec | oui |
| Carte, pilote, disque, interface ou port RDMA perdu | oui | oui |
| Températures, ventilateur arrêté, mémoire vidéo, fréquence bloquée | oui | oui |
| Lien perdu ou instable, trames en erreur, lien NVMe | oui | oui |
| **Réinitialisations du pilote, bridage par la chaleur ou la puissance, lien PCIe et mémoire ECC de la carte** | non | oui |
| **Vitesse d'interface plus basse, vitesse et erreurs d'un port RDMA** | non | oui |

Le nouveau collecteur ne lance toujours aucun processus chaque seconde, ne demande aucun privilège et ne fait que lire `/sys` et `/proc`. Il tourne
sous l'utilisateur de l'agent, `zabbix`.

## Installation

1. Installer ou mettre à jour le collecteur (la configuration est gardée) :

```bash
sudo bash files/install.sh
```

2. Importer `template_linux_hw_gpu_zabbix_agent.yaml` et le lier à l'hôte.
3. Pour un serveur, mettre `{$LHW.ALWAYS.ON}` à `1` sur l'hôte.

Retour arrière : lancer `files/install.sh` de la version normale, puis lier de nouveau le template normal.

## Bon à savoir

- Les alertes « than before » comparent avec les 30 derniers jours, et demandent au moins 24 heures de mesures les jours précédents. Après un
  changement voulu (commutateur plus lent, autre emplacement), elles se ferment quand les anciennes valeurs ont 30 jours ; d'ici là,
  désactiver l'alerte.
- Une carte, un disque ou une interface retirés exprès gardent leur alerte ouverte 7 jours au plus.
- Laisser `{$LHW.HEARTBEAT}` à `1m` : plusieurs fenêtres comptent dessus.
- Les macros ajoutées sont décrites dans le [README anglais](README.md#macros) ; celles de la version normale ne changent pas.

## Licence

MIT, voir [`LICENSE`](LICENSE).
