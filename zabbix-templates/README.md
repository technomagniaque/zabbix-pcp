# Templates Zabbix créés pour le homelab (`apart-lab`)

Exports YAML natifs Zabbix 8.0 (`configuration.export`, réimportables directement dans *Data collection → Templates → Import*) :

| Fichier | TemplateID | Nom du template | Rôle |
| --- | --- | --- | --- |
| `linux-kernel-hardware-telemetry-by-zabbix-agent.yaml` | `10700` | `Linux Kernel Hardware Telemetry by Zabbix agent` | Télémétrie noyau Linux / matériel générique |
| `linux-zfs-nas-telemetry-by-zabbix-agent.yaml` | `10701` | `Linux ZFS NAS Telemetry by Zabbix agent` | Télémétrie ZFS / iWARP / ksmbd NAS VM 101 |
| `linux-nas-zfs-pcp-telemetry-by-pcp2zabbix.yaml` | `10703` | `Linux NAS ZFS PCP Telemetry by pcp2zabbix` | Métriques `pcp2zabbix` haute fréquence NAS VM 101 |

## `rmon/` — template public « RMON by SNMP » (2026-11-18, décision Q17)

Template RMON générique de production (RFC 2819 + RFC 3273), export **7.0** importable en 7.0, 7.4 et 8.0,
indépendant du lab : c'est le contenu du futur dépôt public `technomagniaque/zabbix-template-rmon`.
Le YAML est **généré** par `rmon/tools/generate_template.py` (ne pas l'éditer à la main) et validé par
`rmon/tools/run_checks.sh`. Import et bascule dans le Zabbix du lab : `zabbix-setup/rmon/importer-template-rmon.py`. L'ancien `RMON-MIB by SNMP` (10706) est dans `legacy/` (voir `legacy/README.md`).
Journal : `docs/journal-2026-11-18-rmon-template-public.md`.

## `nut/` et `nut-energy/` — templates publics « NUT UPS by Zabbix agent » & « NUT Energy and Cost by Zabbix agent » (2026-11-19)

- **`nut/`** : template générique NUT (export **7.0**, compatible 7.0/7.4/8.0), exportateur Python persistant TCP 3493 (`files/zabbix-nut-exporter`) lu via `vfs.file.contents` sans fork/s, LLD serveurs + appareils (`ups`, `psu`, `pdu` sans batterie) + PSU/ventilateurs/capteurs IPMI étendus (`nut/pilote-ipmi-r710/VARIABLES.md`).
- **`nut-energy/`** : template énergie, calibration et coût (tarif à deux tranches) lisant le contrat JSON versionné `/run/nut-ipmi-web/energie.json` via `vfs.file.contents` + `vfs.file.time`.
- Import et bascule : `zabbix-setup/nut/importer-template-nut.py`. L'ancien `Template_NUT` (`10676`) est dans `legacy/`.

## `zabbix-server-pg-web/` — template public « Zabbix Server PostgreSQL and Web by Zabbix agent » (2026-11-19)

- Export **7.0** (compatible 7.0/7.4/8.0), 100 % générique (services systemd et ports TCP découverts par LLD depuis `/etc/zabbix-server-extra-exporter.conf`), exporteur Python persistant (`files/zabbix-server-extra-exporter`, 0 fork/s, compatible SELinux via `/run/zabbix/zabbix-server-extra.json` lu par `vfs.file.contents`), rétention `{$ZBXPG.HISTORY.FAST}=60d` / `{$ZBXPG.TRENDS}=1095d`.
- Import et bascule : `zabbix-setup/zabbix-server-pg-web/importer-template-zabbix-server-pg-web.py`. L'ancien `Zabbix Server DB Web Extra by Zabbix agent` (`10702`) est dans `legacy/`.

## `linux-hw-gpu/` — template public « Linux Workstation Hardware and AMD GPU by Zabbix agent » (2026-11-19)

- Export **7.0** (compatible 7.0/7.4/8.0), 100 % générique par LLD (GPU AMD, cœurs CPU, NVMe avec `temp1_alarm`, capteurs thermiques `hwmon`, NIC physiques, ports RDMA), exporteur Python persistant (`files/linux-hw-gpu-exporter`, **0 fork/s** en remplacement de `z640-telemetry.sh fast` / S10), rétention `{$LHW.HISTORY.FAST}=60d` / `{$LHW.TRENDS}=1095d`.
- Import et bascule : `zabbix-setup/linux-hw-gpu/importer-template-linux-hw-gpu.py`. L'ancien `Linux Z640 Hardware GPU by Zabbix agent` (`10698`) est dans `legacy/`.

## `linux-pcp/` — template public « Linux PCP Telemetry by pcp2zabbix » (2026-11-19)

- Export **7.0** (compatible 7.0/7.4/8.0), 100 % générique (`linux.pcp.*`, 3 règles LLD Trapper pour NUMA / NVMe SMART / jbd2 alimentées par `files/pcp-lld-publisher`), décodage JS hexadécimal de `nvme_attributes.critical_warning`, santé `pmcd`/`pcp2zabbix@fast`/`pcp2zabbix@slow`, rétention `{$PCP.HISTORY.FAST}=60d` / `{$PCP.TRENDS}=1095d`.
- Import et bascule : `zabbix-setup/linux-pcp/importer-template-linux-pcp.py`. L'ancien `Linux Z640 PCP Telemetry by pcp2zabbix` (`10704`) est dans `legacy/`.
