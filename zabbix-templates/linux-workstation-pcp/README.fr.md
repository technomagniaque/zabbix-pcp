# Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2

Template Zabbix prêt pour la production (**7.0 / 7.4 / 8.0**) pour la supervision de postes Linux via Performance Co-Pilot (PCP) et le plugin Go natif Zabbix Agent 2 (`zabbix-agent2-plugin-pcp`).

## Points forts

- **Collecte libpcp persistante (`0` fork/s)** : connexion permanente à `pmcd` via le socket Unix `local:` et appel atomique `pmFetchHighRes()`.
- **Profil rapide 1 s** (`pcp.fetch[workstation-fast]`) : ordonnanceur, mémoire dirty/writeback, états et drops TCP, CPU par nœud NUMA, et **découverte à la demande des montages clients NFSv4/RDMA** (0 erreur lorsqu'aucun montage n'est actif).
- **Profil lent 30 s** (`pcp.fetch[workstation-slow]`) : slab/pagetables/anon/shmem, mémoire ECC corrompue (`DISASTER`), déclenchements OOM (`HIGH`), zswap, SMART SATA/SAS et état de tous les PMDA actifs (`pcp.pmda.list`).

## Déploiement

1. Copier `files/workstation-fast.metrics` et `files/workstation-slow.metrics` dans `/etc/zabbix/pcp-profiles/`.
2. Installer le binaire `zabbix-agent2-plugin-pcp` et `pcp.conf`, puis redémarrer `zabbix-agent2`.
3. Importer `template_linux_workstation_pcp_agent2.yaml` (contrôles passifs) ou `template_linux_workstation_pcp_agent2_active.yaml` (contrôles actifs, pour les hôtes derrière NAT/VPN sans port `10050/tcp` joignable ; requiert `ServerActive=` et `Hostname=` dans `zabbix_agent2.conf`) dans Zabbix.

## Validation

```bash
python3 -B tools/generate_template.py --all --check
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```
