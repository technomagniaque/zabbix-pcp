# Linux ZFS Storage and File Services by Zabbix agent (FR)

Template Zabbix public (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) pour superviser un serveur de stockage Linux ZFS (ARC, L2ARC, capacité/santé/débits du pool, lien RDMA, connexions SMB / NFS-RDMA / WebUI applicative et unités systemd) sans ajouter aucun nouveau démon sur le NAS.

## Points clés

- **Zéro nouveau démon sur le NAS** : s'appuie sur deux items maîtres `UserParameter` légers (`nas.telemetry[fast]` à `1 s` et `nas.telemetry[slow]` à `30 s`) exécutant un script POSIX `sh` + `awk` portable (`files/nas-telemetry.sh`).
- **Configuration générique** : nom du pool ZFS, interface RDMA, ports TCP/RDMA et unités systemd sont définis dans `/etc/default/zabbix-telemetry` (modèle fourni dans `files/zabbix-telemetry.default.example`).
- **26 items dépendants** : ARC/L2ARC, débits et IOPS ARC/direct du pool, taille/alloué/libre/fragmentation/capacité/santé du pool, connexions actives SMB / NFS-RDMA / WebUI applicative, état du port RDMA et des services SMB, NFS et applicatif.
- **Stockage maîtrisé** : `DISCARD_UNCHANGED_HEARTBEAT` (`{$LZFS.HEARTBEAT}=1m`) sur tous les items lents et rétention pilotée par macros (`{$LZFS.HISTORY.FAST}=60d`, `{$LZFS.HISTORY.SLOW}=60d`, `{$LZFS.TRENDS}=1095d`).
- **Alertes propres** : déclencheurs `nodata` sur les deux collectes avec dépendances pour éviter les cascades d'alertes ; sévérité maximale `HIGH`.

## Installation rapide

```bash
sudo install -m 0755 files/nas-telemetry.sh /usr/local/bin/nas-telemetry.sh
sudo install -m 0644 files/20-nas-telemetry.conf /etc/zabbix/zabbix_agent2.d/20-nas-telemetry.conf
sudo cp files/zabbix-telemetry.default.example /etc/default/zabbix-telemetry
sudo nano /etc/default/zabbix-telemetry
sudo systemctl restart zabbix-agent2
```

Importer ensuite `template_linux_zfs_nas_zabbix_agent.yaml` dans Zabbix (*Collecte de données -> Modèles -> Importer*) et l'associer à l'hôte.

## Validation

```bash
bash tools/run_checks.sh
```

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$LZFS.ARC.HIT.MIN.WARN}` | `80` | Warning threshold (%) for ZFS ARC hit ratio over 15 minutes. |
| `{$LZFS.HEARTBEAT}` | `1m` | Discard-unchanged heartbeat period for slow (30s) items. |
| `{$LZFS.HISTORY.FAST}` | `60d` | History retention period for fast (1s) items. |
| `{$LZFS.HISTORY.SLOW}` | `60d` | History retention period for slow (30s) items. |
| `{$LZFS.INTERVAL.FAST}` | `1s` | Polling interval for fast ZFS ARC, pool I/O and active connection counters. |
| `{$LZFS.INTERVAL.SLOW}` | `30s` | Polling interval for slow ZFS pool capacity/health, RDMA link and service states. |
| `{$LZFS.NODATA.FAST}` | `30s` | Period without fast telemetry before raising a nodata trigger. |
| `{$LZFS.NODATA.SLOW}` | `3m` | Period without slow telemetry before raising a nodata trigger. |
| `{$LZFS.POOL.CAP.CRIT}` | `90` | High threshold (%) for ZFS pool capacity used. |
| `{$LZFS.POOL.CAP.WARN}` | `80` | Warning threshold (%) for ZFS pool capacity used. |
| `{$LZFS.TRENDS}` | `1095d` | Trends retention period (default 3 years). |

