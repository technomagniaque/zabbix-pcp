# Conteneurs Docker par le PMDA PCP `docker` et Zabbix Agent 2

Template Zabbix prêt pour la production (**7.0 / 7.4 / 8.0**) pour superviser le démon et les conteneurs Docker via le PMDA PCP `docker` fourni avec PCP (`/usr/lib/pcp/pmdas/docker`) et le plugin Go natif `zabbix-agent2-plugin-pcp`.

## Pourquoi le PMDA PCP `docker` plutôt qu'un accès direct au socket Docker ?

| Critère | Plugin officiel *Docker by Zabbix agent 2* | **PMDA PCP `docker` + plugin `pcp`** |
| --- | --- | --- |
| Accès au socket Docker | L'utilisateur `zabbix` doit accéder à `/var/run/docker.sock` (équivalent root) | **Zabbix Agent 2 ne touche jamais `/var/run/docker.sock`** (lit `pmcd` local uniquement) |
| Collecte | Plugin Go dédié interrogeant l'API Docker | **PMDA PCP amont `docker` via le pont universel `libpcp` (`0` fork/s côté Agent 2)** |
| Découverte & profils | Appels séparés | **2 appels atomiques `pcp.fetch` (`1s` rapide + `30s` lent)**, qui servent aussi à la découverte |
| Conteneurs arrêtés / cgroup v2 | Gestion spécifique | **Renvoie `0` si arrêté ; limite `0` ou `> 2^62` / métriques absentes écartées sans erreur (`0` exception JS)** |

## Notes cgroup v2 et conteneurs arrêtés

- **Conteneur supprimé** : `docker.cpu_stats.host_pct` n'écrit plus rien. Ses éléments sont désactivés tout de suite, puis supprimés avec leur historique après `{$DOCKER.LLD.LIFETIME}` (1 jour) : même désactivés, ils occupent jusque-là 38 à 50 Kio du cache de configuration du serveur par conteneur retiré (mesuré). Pour ignorer des conteneurs éphémères (compilations, essais) par leur nom, réglez `{$DOCKER.NAME.NOT_MATCHES}`, par exemple `^(build-|[a-z]+_[a-z]+[0-9]?$)`.
- **Conteneur arrêté (`docker.running = 0`)** : le PMDA renvoie `0` ou omet les métriques ; le prétraitement JS de `docker.cpu_stats.host_pct` et `docker.memory_stats.usage.pct` renvoie `0` sans jamais lever d'exception.
- **Conteneur en marche sans limite mémoire (`limit = 0` ou `limit > 2^62`) ou métrique mémoire absente** : `docker.memory_stats.usage.pct` renvoie une chaîne vide écartée proprement par `MATCHES_REGEX` (`DISCARD_VALUE`), laissant le pourcentage absent sans erreur Zabbix.
- **cgroup v2 (Docker `29.10.2`, API `1.57`)** : `memory_stats.usage`, `memory_stats.limit` et `cpu_stats.cpu_usage.total_usage` fonctionnent normalement, mais **`memory_stats.stats.rss` et `memory_stats.stats.cache` valent toujours `0`** — ne pas les utiliser pour des calculs ni des déclencheurs (conservés uniquement pour compatibilité cgroup v1).

- **Docker arrêté** : le PMDA répète ses dernières valeurs. Une alerte part quand aucun compteur ne bouge pendant `{$DOCKER.FROZEN.TIME}`.
- **Limites du PMDA (PCP 6.3.8 à 7.2.4)** : il ne garde que 32 bits des nombres de Docker. Les valeurs de processeur sont trop basses ou fausses ; celles de mémoire sont fausses au-delà de 4 Gio, donc les alertes de mémoire peuvent être fausses pour un conteneur sans limite ou avec une limite de plus de 4 Gio. Le bridage du processeur vaut toujours 0 (champ mal écrit).

## Déploiement et vérification

1. Installer le PMDA PCP `docker` (en mode daemon `pipe`) : `cd /var/lib/pcp/pmdas/docker && sudo ./Install </dev/null`.
2. Copier `files/docker-fast.metrics` et `files/docker-slow.metrics` dans `/etc/zabbix/pcp-profiles/`.
3. Vérifier `zabbix-agent2-plugin-pcp` et importer `template_docker_pcp_agent2.yaml` (contrôles passifs) ou `template_docker_pcp_agent2_active.yaml` (contrôles actifs, pour les hôtes derrière NAT/VPN sans port `10050/tcp` joignable ; requiert `ServerActive=` et `Hostname=` dans `zabbix_agent2.conf`).

```bash
python3 -B tools/generate_template.py --all --check
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$DOCKER.CONTAINER.FILTER.MATCHES}` | `.*` | Regex of container instance IDs to discover. |
| `{$DOCKER.CONTAINER.FILTER.NOT_MATCHES}` | `^$` | Regex of container instance IDs to exclude. |
| `{$DOCKER.CPU.WARN}` | `90` | Warning threshold (%) for container share of total host CPU over 3 minutes. |
| `{$DOCKER.FAST.INTERVAL}` | `1s` | Polling interval for fast (1s) Docker metrics. |
| `{$DOCKER.FROZEN.TIME}` | `5m` | Time during which no counter moves before Docker is said not to answer. The PMDA needs 1 to 2 seconds per container to read them all: raise it above 100 containers. |
| `{$DOCKER.HISTORY.FAST}` | `60d` | History retention for fast (1s) metrics. |
| `{$DOCKER.HISTORY.SLOW}` | `60d` | History retention for slow (30s) metrics. |
| `{$DOCKER.LLD.HEARTBEAT}` | `1h` | Discard-unchanged heartbeat for discovery and static metadata. |
| `{$DOCKER.LLD.LIFETIME}` | `1d` | Time before the items of a removed container are deleted with their history. They are disabled at once, but use the configuration cache of the server until then: 38 to 50 KiB for each removed container (measured). |
| `{$DOCKER.NAME.NOT_MATCHES}` | `^$` | Regex of container names to ignore, such as short-lived build containers. The default ignores nothing. Never leave it empty: an empty regex matches every name. |
| `{$DOCKER.MEM.CRIT}` | `90` | High threshold (%) for container memory usage relative to cgroup limit. |
| `{$DOCKER.MEM.WARN}` | `80` | Warning threshold (%) for container memory usage relative to cgroup limit. |
| `{$DOCKER.NODATA.TIME}` | `30s` | Window before triggering collector stalled, PMDA absent, or container missing alerts. |
| `{$DOCKER.RESTART.WINDOW}` | `5m` | Window for detecting container restarts (PID changes or restarting state). |
| `{$DOCKER.SLOW.INTERVAL}` | `30s` | Polling interval for slow (30s) Docker daemon metadata and memory breakdown. |
| `{$DOCKER.SLOW.NODATA.TIME}` | `90s` | Window before triggering Docker daemon unreachable on slow metadata. |
| `{$DOCKER.STOPPED.TIME}` | `30s` | Duration before alerting that a container is stopped or paused. |
| `{$DOCKER.TRENDS}` | `1095d` | Trends retention period (3 years). |

