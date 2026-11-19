# Linux PCP Telemetry by pcp2zabbix (FR)

Template Zabbix générique (export `7.0`, compatible Zabbix **7.0**, **7.4** et **8.0**) pour la télémétrie Linux haute fréquence poussée par `pcp2zabbix` (`1 s` rapide + `30 s` lent) : ordonnanceur noyau, NUMA, mémoire/slab/zswap, TCP/softnet, journaux `jbd2` et SMART NVMe.

- **Zéro matériel codé en dur** : 3 règles LLD Trapper (`pcp.numa.discovery`, `pcp.nvme.discovery`, `pcp.jbd2.discovery`) alimentées par `files/pcp-lld-publisher`.
- **Correction à la racine** de `smart.nvme_attributes.critical_warning` (décodage JS de la chaîne hexadécimale `"0x00"` → entier `0`).
- **Santé du collecteur visible** : état `pmcd`, `pcp2zabbix@fast`, `pcp2zabbix@slow` + alerte `nodata`.
- **Rétention par macros** : `{$PCP.HISTORY.FAST}=60d`, `{$PCP.HISTORY.SLOW}=60d`, `{$PCP.TRENDS}=1095d`.
