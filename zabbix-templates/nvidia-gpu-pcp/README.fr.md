# NVIDIA GPU par le PMDA PCP `nvidiasmi` et Zabbix Agent 2

Template Zabbix prêt pour la production (**7.0 / 7.4 / 8.0**) pour superviser n'importe quel GPU NVIDIA via le PMDA PCP Python `nvidiasmi` et le plugin Go natif `zabbix-agent2-plugin-pcp`.

## Pourquoi le PMDA `nvidiasmi` plutôt que les collecteurs NVML officiels ?

| Critère | Plugin officiel *Nvidia by Zabbix agent 2* | PMDA C `nvidia` livré avec PCP | **PMDA Python `nvidiasmi` + plugin `pcp`** |
| --- | --- | --- | --- |
| Compilation | Plugin Go CGo + en-têtes NVML | DSO C + en-têtes NVML | **Aucune (Python pur + `nvidia-smi`)** |
| Exécution | Plugin persistant | PMDA persistant | **1 seul `nvidia-smi --loop-ms=1000` persistant (0 fork/s)** |
| Compatibilité | Lié à la version NVML compilée | Jeu réduit de métriques | **Interroge `--help-query-gpu` au démarrage ; omet `[N/A]` proprement** |
| Couverture | Sous-ensemble NVML | Charge, temp, VRAM, watts de base | **Temp GPU+VRAM, fréquences+max, limites W, PCIe gen/largeur, causes de bridage, ECC, processus compute** |

## Déploiement et vérification

1. Installer `pcp-pmdas/nvidiasmi` dans `/var/lib/pcp/pmdas/nvidiasmi/` et exécuter `./Install`.
2. Copier `files/nvidiasmi-fast.metrics` et `files/nvidiasmi-slow.metrics` dans `/etc/zabbix/pcp-profiles/`.
3. Vérifier `zabbix-agent2-plugin-pcp` et importer `template_nvidia_gpu_pcp_agent2.yaml` (contrôles passifs) ou `template_nvidia_gpu_pcp_agent2_active.yaml` (contrôles actifs, pour les hôtes derrière NAT/VPN sans port `10050/tcp` joignable ; requiert `ServerActive=` et `Hostname=` dans `zabbix_agent2.conf`).

```bash
python3 -B tools/generate_template.py --all --check
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```
