# Conteneurs Docker par le PMDA PCP `docker` et Zabbix Agent 2

Template Zabbix prêt pour la production (**7.0 / 7.4 / 8.0**) pour superviser le démon et les conteneurs Docker via le PMDA PCP `docker` fourni avec PCP (`/usr/lib/pcp/pmdas/docker`) et le plugin Go natif `zabbix-agent2-plugin-pcp`.

## Pourquoi le PMDA PCP `docker` plutôt qu'un accès direct au socket Docker ?

| Critère | Plugin officiel *Docker by Zabbix agent 2* | **PMDA PCP `docker` + plugin `pcp`** |
| --- | --- | --- |
| Accès au socket Docker | L'utilisateur `zabbix` doit accéder à `/var/run/docker.sock` (équivalent root) | **Zabbix Agent 2 ne touche jamais `/var/run/docker.sock`** (lit `pmcd` local uniquement) |
| Collecte | Plugin Go dédié interrogeant l'API Docker | **PMDA PCP amont `docker` via le pont universel `libpcp` (`0` fork/s côté Agent 2)** |
| Découverte & profils | Appels séparés | **2 appels atomiques `pcp.fetch` (`1s` rapide + `30s` lent)** + `pcp.discovery[docker.name]` |
| Conteneurs arrêtés / cgroup v2 | Gestion spécifique | **Champs absents ignorés proprement (`DISCARD_VALUE`, 0 erreur)** |

## Déploiement et vérification

1. Installer le PMDA PCP `docker` (en mode daemon `pipe`) : `cd /var/lib/pcp/pmdas/docker && sudo ./Install </dev/null`.
2. Copier `files/docker-fast.metrics` et `files/docker-slow.metrics` dans `/etc/zabbix/pcp-profiles/`.
3. Vérifier `zabbix-agent2-plugin-pcp` et importer `template_docker_pcp_agent2.yaml`.

```bash
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```
