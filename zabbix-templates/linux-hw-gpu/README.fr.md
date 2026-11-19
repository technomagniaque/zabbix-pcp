# Linux Workstation Hardware and AMD GPU by Zabbix agent (FR)

Template Zabbix générique (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) pour superviser le matériel d'une station ou d'un serveur Linux : GPU AMD (`amdgpu`/ROCm), fréquences et températures par cœur CPU, disques NVMe (dont alarme thermique matérielle `temp1_alarm`), capteurs thermiques `hwmon` additionnels, compteurs d'erreurs des interfaces réseau physiques, ports RDMA/InfiniBand, compteurs noyau (`/proc/vmstat`, `/proc/net/snmp`) et santé `systemd`/`libvirt`.

- **Zéro fork par seconde** : `files/linux-hw-gpu-exporter` lit `sysfs`/`procfs` en Python pur à `1 s` (remplace les scripts shell lançant 30–40 processus/s) et écrit `/run/linux-hw-gpu-exporter/state.json` lu nativement par `vfs.file.contents`.
- **Découverte LLD générique** : 6 règles LLD (`gpu`, `cpu.core`, `nvme`, `thermal`, `nic`, `rdma`), aucun matériel codé en dur.
- **Rétention par macros** : `{$LHW.HISTORY.FAST}=60d`, `{$LHW.HISTORY.SLOW}=60d`, `{$LHW.TRENDS}=1095d`.

```bash
sudo bash files/install.sh
bash tools/run_checks.sh
```
