# Linux Workstation Hardware and AMD GPU by Zabbix agent (FR)

Template Zabbix générique (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) pour superviser le matériel d'une station ou d'un serveur Linux : GPU AMD (`amdgpu`/ROCm), fréquences et températures par cœur CPU, disques NVMe (dont alarme thermique matérielle `temp1_alarm`), capteurs thermiques `hwmon` additionnels, compteurs d'erreurs des interfaces réseau physiques, ports RDMA/InfiniBand, compteurs noyau (`/proc/vmstat`, `/proc/net/snmp`) et santé `systemd`/`libvirt`.

- **Zéro fork par seconde** : `files/linux-hw-gpu-exporter` lit `sysfs`/`procfs` en Python pur à `1 s` (remplace les scripts shell lançant 30–40 processus/s) et écrit `/run/linux-hw-gpu-exporter/state.json` lu nativement par `vfs.file.contents`.
- **Découverte LLD générique** : 6 règles LLD (`gpu`, `cpu.core`, `nvme`, `thermal`, `nic`, `rdma`), aucun matériel codé en dur.
- **Rétention par macros** : `{$LHW.HISTORY.FAST}=60d`, `{$LHW.HISTORY.SLOW}=60d`, `{$LHW.TRENDS}=1095d`.

```bash
sudo bash files/install.sh
bash tools/run_checks.sh
```

Le service tourne sous `zabbix`, l'utilisateur habituel de l'agent, pour que `systemctl` lui réponde. Si votre agent a un autre utilisateur,
changez `User=` dans `files/linux-hw-gpu-exporter.service` avant l'installation : sinon, les unités systemd en échec ne sont jamais comptées.

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$LHW.COLLECTOR.TIME}` | `2m` | Time without data from the collector while the agent answers. At least 4 times {$LHW.INTERVAL.SLOW}. |
| `{$LHW.CPU.TEMP.MAX.CRIT}` | `92` | High threshold (°C) for CPU package temperature. |
| `{$LHW.CPU.TEMP.MAX.WARN}` | `80` | Warning threshold (°C) for CPU package temperature. |
| `{$LHW.EXPORTER.FILE}` | `/run/linux-hw-gpu-exporter/state.json` | Path to the atomic JSON file written by linux-hw-gpu-exporter. |
| `{$LHW.FILE.MAX_AGE}` | `15` | Maximum age (seconds) of the exporter JSON file before raising a stale-file alert. |
| `{$LHW.GPU.TEMP.MAX.CRIT}` | `98` | High threshold (°C) for AMD GPU junction temperature. |
| `{$LHW.GPU.TEMP.MAX.WARN}` | `85` | Warning threshold (°C) for AMD GPU junction temperature. |
| `{$LHW.HEARTBEAT}` | `1m` | Discard-unchanged heartbeat for slow sensor and state items. |
| `{$LHW.HISTORY.FAST}` | `60d` | History retention period for fast (1s) items. |
| `{$LHW.HISTORY.SLOW}` | `60d` | History retention period for slow (30s) sensor and state items. |
| `{$LHW.INTERVAL.FAST}` | `1s` | Polling interval for fast hardware, GPU, CPU frequency, VM and NIC metrics. |
| `{$LHW.INTERVAL.SLOW}` | `30s` | Polling interval for exporter file freshness checks. |
| `{$LHW.LLD.HEARTBEAT}` | `1h` | Discard-unchanged heartbeat for discovery rules. |
| `{$LHW.NIC.FILTER.MATCHES}` | `.*` | Regex of physical NIC names to include in discovery. |
| `{$LHW.NIC.FILTER.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Regex of physical NIC names to exclude. |
| `{$LHW.NODATA.TIME}` | `30s` | Shortest time without sequence increments before alerting, counted from 1m after the start of the collector. |
| `{$LHW.NVME.TEMP.MAX.CRIT}` | `75` | High threshold (°C) for NVMe composite temperature. |
| `{$LHW.NVME.TEMP.MAX.WARN}` | `65` | Warning threshold (°C) for NVMe composite temperature. |
| `{$LHW.RDMA.FILTER.MATCHES}` | `.*` | Regex of RDMA/InfiniBand device:port names to include. |
| `{$LHW.RDMA.FILTER.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Regex of RDMA/InfiniBand device:port names to exclude (e.g. unplugged ports). |
| `{$LHW.THERMAL.MAX.CRIT}` | `95` | High threshold (°C) for extra hwmon thermal sensors. |
| `{$LHW.THERMAL.MAX.WARN}` | `85` | Warning threshold (°C) for extra hwmon thermal sensors (NIC/chipset). |
| `{$LHW.TRENDS}` | `1095d` | Trends retention period (default 3 years). |

