# Conteneurs Docker par le PMDA PCP `docker` et Zabbix Agent 2

Template Zabbix prêt pour la production (**7.0 / 7.4 / 8.0**) pour superviser le démon et les conteneurs Docker via le PMDA PCP `docker` fourni avec PCP (`/usr/lib/pcp/pmdas/docker`) et le plugin Go natif `zabbix-agent2-plugin-pcp`.

## Pourquoi le PMDA PCP `docker` plutôt qu'un accès direct au socket Docker ?

| Critère | Plugin officiel *Docker by Zabbix agent 2* | **PMDA PCP `docker` + plugin `pcp`** |
| --- | --- | --- |
| Accès au socket Docker | L'utilisateur `zabbix` doit accéder à `/var/run/docker.sock` (équivalent root) | **Zabbix Agent 2 ne touche jamais `/var/run/docker.sock`** (lit `pmcd` local uniquement) |
| Collecte | Plugin Go dédié interrogeant l'API Docker | **PMDA PCP amont `docker` via le pont universel `libpcp` (`0` fork/s côté Agent 2)** |
| Découverte & profils | Appels séparés | **2 appels atomiques `pcp.fetch` (`1s` rapide + `30s` lent)** + `pcp.discovery[docker.name]` |
| Conteneurs arrêtés / cgroup v2 | Gestion spécifique | **Renvoie `0` si arrêté ; limite `0` ou `> 2^62` / métriques absentes écartées sans erreur (`0` exception JS)** |

## Notes cgroup v2 et conteneurs arrêtés

- **Conteneur arrêté (`docker.running = 0`) ou métrique CPU absente** : le PMDA renvoie `0` ou omet les métriques ; le prétraitement JS de `docker.cpu_stats.host_pct` et `docker.memory_stats.usage.pct` renvoie `0` sans jamais lever d'exception.
- **Conteneur en marche sans limite mémoire (`limit = 0` ou `limit > 2^62`) ou métrique mémoire absente** : `docker.memory_stats.usage.pct` renvoie une chaîne vide écartée proprement par `MATCHES_REGEX` (`DISCARD_VALUE`), laissant le pourcentage absent sans erreur Zabbix.
- **cgroup v2 (Docker `29.10.2`, API `1.57`)** : `memory_stats.usage`, `memory_stats.limit` et `cpu_stats.cpu_usage.total_usage` fonctionnent normalement, mais **`memory_stats.stats.rss` et `memory_stats.stats.cache` valent toujours `0`** — ne pas les utiliser pour des calculs ni des déclencheurs (conservés uniquement pour compatibilité cgroup v1).

## Déploiement et vérification

1. Installer le PMDA PCP `docker` (en mode daemon `pipe`) : `cd /var/lib/pcp/pmdas/docker && sudo ./Install </dev/null`.
2. Copier `files/docker-fast.metrics` et `files/docker-slow.metrics` dans `/etc/zabbix/pcp-profiles/`.
3. Vérifier `zabbix-agent2-plugin-pcp` et importer `template_docker_pcp_agent2.yaml` (contrôles passifs) ou `template_docker_pcp_agent2_active.yaml` (contrôles actifs, pour les hôtes derrière NAT/VPN sans port `10050/tcp` joignable ; requiert `ServerActive=` et `Hostname=` dans `zabbix_agent2.conf`).

```bash
python3 -B tools/generate_template.py --all --check
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```
