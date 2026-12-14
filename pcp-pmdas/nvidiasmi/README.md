# PMDA PCP `nvidiasmi` (domaine 240)

PMDA Python pour Performance Co-Pilot (PCP) exposant la télémétrie de tout GPU NVIDIA via `nvidia-smi`, sans aucune compilation ni dépendance aux en-têtes NVML.

## Conception

- **Collecteur persistant unique** : lance un seul processus fils `nvidia-smi --query-gpu=… --format=csv,noheader,nounits --loop-ms=1000` lu en continu sur `stdout` (aucun fork par lecture PCP), redémarré automatiquement avec backoff borné (`1s..30s`) s'il s'arrête.
- **Adaptation automatique au pilote** : interroge `nvidia-smi --help-query-gpu` au démarrage pour ne demander que les champs connus du pilote installé (y compris alias anciens/récents : `kmd_version` / `driver_version`, `clocks_event_reasons.*` / `clocks_throttle_reasons.*`, `clocks.current.*` / `clocks.*`).
- **Aucune donnée inventée** : tout champ `[N/A]`, `N/A` ou `[Not Supported]` (vieux GPU, GPU portable sans capteur mémoire/ventilateur, vGPU) est omis (`PM_ERR_VALUE` côté PCP), jamais remplacé par `0`.
- **Instance domain stable (`indom 240.0`)** : identifie chaque GPU par son UUID immuable (`GPU-…`, repli `gpu<index>` si absent) et publie également `index`, `uuid`, `name`, `pci_bus_id` en métriques et en labels PCP (`PM_LABEL_INSTANCES`).
- **Processus de calcul** : rafraîchis lentement (toutes les 30 s par défaut, configurable via `compute_apps_interval`) par `--query-compute-apps=gpu_uuid,pid`.
- **Domaine 240** : choisi dans la plage libre `166..240` de `/var/lib/pcp/pmns/stdpmid` (`CHRONY` = 165, `SCHIZO` = 241).

## Fichiers

- `pmdanvidiasmi.python` : agent PCP (`PMDA` Python)
- `nvidiasmi_collector.py` : parseur CSV, plan de requête dynamique, gestion du sous-processus persistant
- `nvidiasmi.conf` : configuration optionnelle (`loop_ms`, `stale_seconds`, `compute_apps_interval`, `instance_key`)
- `domain.h`, `pmns`, `root`, `help`, `Install`, `Remove` : fichiers standard `pmdaproc.sh`
- `test_nvidiasmi.py` : tests unitaires (`unittest`)

## Installation manuelle (sans `sudo` ici, pour référence de déploiement)

```sh
sudo cp -a pcp-pmdas/nvidiasmi /var/lib/pcp/pmdas/
cd /var/lib/pcp/pmdas/nvidiasmi && sudo ./Install
pminfo -fmdtT nvidiasmi
```

## Tests unitaires

```sh
python3 -B pcp-pmdas/nvidiasmi/test_nvidiasmi.py
```
