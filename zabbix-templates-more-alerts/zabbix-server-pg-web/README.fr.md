# Zabbix Server PostgreSQL and Web by Zabbix agent, plus d'alertes (FR)

Template Zabbix (export `7.0`) pour l'hôte d'un serveur Zabbix. Il prévient quand Zabbix, sa base PostgreSQL / TimescaleDB, son disque, son
interface web ou ses sauvegardes posent problème, si possible **avant** l'arrêt de la surveillance. C'est le
[template normal](../../zabbix-templates/zabbix-server-pg-web/), avec les mêmes éléments et les mêmes clés, et **44 alertes de plus**.

> Un hôte prend cette version **ou** la version normale, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique : [guide (anglais)](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (anglais).

## À lire d'abord : Zabbix ne peut pas annoncer sa propre panne

Un serveur Zabbix arrêté n'évalue rien et n'envoie rien. C'est pareil quand sa base est arrêtée. Ce template aide de trois façons, et aucune
ne remplace un veilleur extérieur :

| Moment | Ce que fait ce template |
|---|---|
| **Avant** la panne | Caches, disque, connexions, transactions : dates estimées et seuils, pendant que Zabbix marche encore |
| **Pendant** la panne | **Rien**, si le serveur se surveille lui-même |
| **Après** la panne | Dit que rien n'a été enregistré, pendant combien de temps, et si le serveur ou PostgreSQL a été tué ou relancé en boucle |

### Surveiller le serveur de l'extérieur

Au moins un de ces moyens, sur **une autre machine** (si possible pas une machine virtuelle du même hyperviseur) :

- **Un second serveur Zabbix**, même petit, qui surveille cet hôte avec ce template : mettre l'adresse du serveur surveillé dans
  `{$ZBXPG.SERVER.HOST}`, et autoriser le second serveur dans `StatsAllowedIP` (serveur surveillé) et dans `Server` (son agent). « No internal
  statistics », « Service ... is down » et « PostgreSQL collector connection failed » sonnent alors pendant la panne.
- **Un petit script** lancé chaque minute par une minuterie, qui envoie la requête `zabbix.stats` au port 10051 et prévient par un autre chemin
  (courriel, notification) quand rien ne répond ou quand le nombre de valeurs traitées n'augmente plus.

Tester seulement la page web ne suffit pas : elle répond encore quand le serveur est arrêté.

Vérifier aussi que les alertes arrivent : une action désactivée, ou un utilisateur sans média, rend toutes les alertes muettes.

## Ce qui marche sans le nouveau collecteur, et ce qui le demande

| | Hôte prêt pour la version normale | Avec le collecteur de ce dossier |
|---|---|---|
| Alertes de la version normale | oui | oui |
| Caches de Zabbix presque pleins, et date estimée | oui | oui |
| Rien d'enregistré, relances, éléments en retard, processus saturés, nombre d'éléments anormal | oui | oui |
| Disque de la base presque plein, et date estimée | oui | oui |
| Page de connexion de l'interface web, certificat | oui | oui |
| PostgreSQL tué ou relancé, connexions, verrous, transactions longues, bouclage des identifiants | non | oui |
| TimescaleDB : tâches, compression, rétention | non | oui |
| Service relancé en boucle | non | oui |
| Sauvegarde ou archive en échec ou trop vieille | non | oui, une fois `JOBS` rempli |

Sans le nouveau collecteur, une alerte *Information* dit ce qui n'est pas surveillé.

## Prérequis

- Serveur Zabbix 7.0 ou plus récent ; agent Zabbix ou agent 2 sur l'hôte. Le certificat demande l'agent 2.
- `StatsAllowedIP=127.0.0.1` dans `zabbix_server.conf`. Il est dans le fichier des paquets, **pas** dans les images de conteneur officielles : y
  mettre `ZBX_STATSALLOWEDIP=127.0.0.1`. Sinon l'état interne est refusé (« Permission denied ») et une alerte le dit.
- Clés `vfs.file.contents`, `vfs.file.time`, `vfs.fs.size`, `web.page.regexp` et `web.certificate.get` autorisées par l'agent.
- Pour le collecteur : Python 3.9 ou plus récent avec `psycopg` ou `psycopg2`, systemd, PostgreSQL 13 ou plus récent, et le rôle `pg_monitor`.

## Installation

1. Autoriser le compte du collecteur à voir l'état du serveur (lecture seule), en administrateur PostgreSQL : `GRANT pg_monitor TO zabbix;`
2. Installer le collecteur. Il remplace celui de la version normale et marche avec les deux templates. Une configuration existante est gardée.

```bash
sudo SERVICES="zabbix-server!,postgresql!,nginx!,php-fpm!" JOBS="zabbix-backup:26h" bash files/install.sh
```

Si la configuration existe déjà, compléter `/etc/zabbix-server-extra-exporter.conf`, puis redémarrer le service :

| Réglage | Sens |
|---|---|
| `SERVICES` | Ajouter `zabbix-server!`, pour voir une boucle de relances une fois le serveur revenu |
| `JOBS` | Unités systemd des sauvegardes et archives, avec l'âge maximal de leur dernière réussite : `unite:26h`, `unite:32d` |

3. Importer `template_zabbix_server_pg_web_zabbix_agent.yaml` et le lier à l'hôte.
4. Régler les macros propres à l'hôte : `{$ZBXPG.WEB.URL}` (par exemple `http://127.0.0.1/zabbix/`), `{$ZBXPG.DATA.PATH}` si PostgreSQL a son propre
   système de fichiers, `{$ZBXPG.CERT.HOST}` si le site est en HTTPS.

Retour arrière : réinstaller le collecteur de la version normale ; les éléments ajoutés cessent seulement de recevoir des valeurs.

## Macros

Celles de la version normale ne changent pas. Les macros ajoutées et leurs valeurs sont dans le [README anglais](README.md#macros).
Les estimations commencent après un jour de données. Après un redémarrage, systemd ne connaît plus la dernière sauvegarde : Zabbix garde la
valeur qu'il avait.

## Licence

MIT — voir [`LICENSE`](LICENSE).
