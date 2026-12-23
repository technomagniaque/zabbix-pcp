# Linux PCP Telemetry by pcp2zabbix (FR)

Template Zabbix générique (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) pour la télémétrie Linux haute fréquence poussée par `pcp2zabbix` (`1 s` rapide + `30 s` lent) : ordonnanceur noyau, NUMA, mémoire/slab/zswap, TCP/softnet, journaux `jbd2` et SMART NVMe.

- **Zéro matériel codé en dur** : 3 règles LLD Trapper (`pcp.numa.discovery`, `pcp.nvme.discovery`, `pcp.jbd2.discovery`) alimentées par `files/pcp-lld-publisher`.
- **Correction à la racine** de `smart.nvme_attributes.critical_warning` (décodage JS de la chaîne hexadécimale `"0x00"` → entier `0`).
- **Santé du collecteur visible** : état `pmcd`, `pcp2zabbix@fast`, `pcp2zabbix@slow` + alerte `nodata`.
- **Rétention par macros** : `{$PCP.HISTORY.FAST}=60d`, `{$PCP.HISTORY.SLOW}=60d`, `{$PCP.TRENDS}=1095d`.

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$PCP.HISTORY.FAST}` | `60d` | History retention period for fast (1s) PCP trapper items. |
| `{$PCP.HISTORY.SLOW}` | `60d` | History retention period for slow (30s) PCP trapper items. |
| `{$PCP.NODATA.FAST}` | `60s` | Window without fast PCP metrics before raising a collector-down alert. |
| `{$PCP.NODATA.SLOW}` | `5m` | Window without exporter health heartbeat before alerting. |
| `{$PCP.NVME.SPARE.MIN.WARN}` | `15` | Warning threshold (%) for NVMe SMART available spare. |
| `{$PCP.NVME.TEMP.MAX.WARN}` | `65` | Warning threshold (°C) for NVMe SMART composite temperature. |
| `{$PCP.NVME.WEAR.MAX.WARN}` | `90` | Warning threshold (%) for NVMe SMART percentage used. |
| `{$PCP.SOFTNET.DROPS.MAX.WARN}` | `1` | Warning threshold (/s) for kernel softnet packet drops. |
| `{$PCP.TCP.LISTENDROPS.MAX.WARN}` | `1` | Warning threshold (/s) for TCP listen drops. |
| `{$PCP.TRENDS}` | `1095d` | Trends retention period (default 3 years). |

