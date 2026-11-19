# Templates Zabbix créés pour le homelab (`apart-lab`)

Exports YAML natifs Zabbix 8.0 (`configuration.export`, réimportables directement dans *Data collection → Templates → Import*) :

| Fichier | TemplateID | Nom du template | Rôle |
| --- | --- | --- | --- |
| `template_nut.yaml` | `10676` | `Template_NUT` | Onduleur CyberPower + PSU1/PSU2 Dell iDRAC6 (`nut` CT 106) |
| `linux-z640-hardware-gpu-by-zabbix-agent.yaml` | `10698` | `Linux Z640 Hardware GPU by Zabbix agent` | Télémétrie GPU AMD ROCm / NVMe / CPU Z640 |
| `linux-kernel-hardware-telemetry-by-zabbix-agent.yaml` | `10700` | `Linux Kernel Hardware Telemetry by Zabbix agent` | Télémétrie noyau Linux / matériel générique |
| `linux-zfs-nas-telemetry-by-zabbix-agent.yaml` | `10701` | `Linux ZFS NAS Telemetry by Zabbix agent` | Télémétrie ZFS / iWARP / ksmbd NAS VM 101 |
| `zabbix-server-db-web-extra-by-zabbix-agent.yaml` | `10702` | `Zabbix Server DB Web Extra by Zabbix agent` | Supervision PostgreSQL / PHP-FPM / Zabbix `ol95zabbix1` |
| `linux-nas-zfs-pcp-telemetry-by-pcp2zabbix.yaml` | `10703` | `Linux NAS ZFS PCP Telemetry by pcp2zabbix` | Métriques `pcp2zabbix` haute fréquence NAS VM 101 |
| `linux-z640-pcp-telemetry-by-pcp2zabbix.yaml` | `10704` | `Linux Z640 PCP Telemetry by pcp2zabbix` | Métriques `pcp2zabbix` Z640 |

## `rmon/` — template public « RMON by SNMP » (2026-11-18, décision Q17)

Template RMON générique de production (RFC 2819 + RFC 3273), export **7.0** importable en 7.0, 7.4 et 8.0,
indépendant du lab : c'est le contenu du futur dépôt public `technomagniaque/zabbix-template-rmon`.
Le YAML est **généré** par `rmon/tools/generate_template.py` (ne pas l'éditer à la main) et validé par
`rmon/tools/run_checks.sh`. Import et bascule dans le Zabbix du lab : `zabbix-setup/rmon/importer-template-rmon.py`. L'ancien `RMON-MIB by SNMP` (10706) est dans `legacy/` (voir `legacy/README.md`).
Journal : `docs/journal-2026-11-18-rmon-template-public.md`.
