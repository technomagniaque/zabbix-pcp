# Docker par le PMDA docker de PCP et Zabbix agent 2, plus d'alertes (FR)

Template Zabbix (export `7.0`) qui surveille Docker et ses conteneurs par PCP, et prévient quand quelque chose ne va pas.
C'est le [template normal](../../zabbix-templates/docker-pcp/), avec les mêmes éléments et les mêmes clés, et **16 alertes de plus**.

> Un hôte prend cette version **ou** la version normale, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique : [guide (anglais)](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (anglais).

## Ce qu'il signale

- **Services** : conteneur attendu qui ne tourne pas, plus aucun conteneur, moins de conteneurs que d'habitude, redémarrages en boucle, pause oubliée.
- **Docker** : démon qui ne répond plus (valeurs figées), moteur mis à jour.
- **Mémoire** : utilisation qui monte sans arrêt, mémoire relue depuis le disque.
- **Encombrement** : conteneurs arrêtés qui s'accumulent, conteneurs éphémères qui remplissent le serveur Zabbix.
- **Collecte** : données lentes ou irrégulières, PMDA qui tombe, statistiques absentes.

Un conteneur qui se termine et est retiré ne déclenche **aucune** alerte, et ses éléments sont désactivés tout de suite, puis
supprimés après un jour (`{$DOCKER.LLD.LIFETIME}`, 7 jours dans la version normale) : même désactivés, ils occupent le cache du serveur.

## Installation

Comme la [version normale](../../zabbix-templates/docker-pcp/README.fr.md) ; les deux profils de `files/` sont identiques.
Importer `template_docker_pcp_agent2.yaml` (le serveur interroge l'agent) ou `template_docker_pcp_agent2_active.yaml` (l'agent envoie au serveur).

## Deux macros à régler sur chaque hôte

| Macro | Exemple | Effet |
|---|---|---|
| `{$DOCKER.EXPECTED}` | `web,db` | Noms exacts des conteneurs qui doivent toujours tourner. Sans elle, un conteneur perdu ne donne que l'avertissement « Fewer containers run than usual » |
| `{$DOCKER.NAME.NOT_MATCHES}` | `^(build-\|[a-z]+_[a-z]+[0-9]?$)` | Conteneurs éphémères à ignorer : ils n'ajoutent aucun élément au serveur |

Dans `{$DOCKER.NAME.NOT_MATCHES}`, ne pas utiliser `/` ni `(?i)` : un script la lit aussi. Les autres macros sont dans le
[README anglais](README.md#added-macros).

## Limites

Le PMDA coupe les compteurs de Docker à 32 bits : les valeurs de processeur et de mémoire au-delà de 4 Gio sont fausses, donc aucune alerte
de processeur n'a été ajoutée. Détails dans [COMPARISON.md](COMPARISON.md#what-this-template-cannot-see).

## Licence

MIT — voir [`LICENSE`](LICENSE).
