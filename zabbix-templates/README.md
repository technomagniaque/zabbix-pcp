# Templates Zabbix créés pour le homelab (`apart-lab`)

Exports YAML natifs Zabbix 8.0 (`configuration.export`, réimportables directement dans *Data collection → Templates → Import*) :

| Fichier | TemplateID | Nom du template | Rôle |
| --- | --- | --- | --- |
| `rmon-mib-by-snmp.yaml` | `10706` | `RMON-MIB by SNMP` | Template générique RFC 2819 (9 groupes RMON + 11 LLD SNMP) |
| `template_nut.yaml` | `10676` | `Template_NUT` | Onduleur CyberPower + PSU1/PSU2 Dell iDRAC6 (`nut` CT 106) |
| `linux-z640-hardware-gpu-by-zabbix-agent.yaml` | `10698` | `Linux Z640 Hardware GPU by Zabbix agent` | Télémétrie GPU AMD ROCm / NVMe / CPU Z640 |
| `linux-kernel-hardware-telemetry-by-zabbix-agent.yaml` | `10700` | `Linux Kernel Hardware Telemetry by Zabbix agent` | Télémétrie noyau Linux / matériel générique |
| `linux-zfs-nas-telemetry-by-zabbix-agent.yaml` | `10701` | `Linux ZFS NAS Telemetry by Zabbix agent` | Télémétrie ZFS / iWARP / ksmbd NAS VM 101 |
| `zabbix-server-db-web-extra-by-zabbix-agent.yaml` | `10702` | `Zabbix Server DB Web Extra by Zabbix agent` | Supervision PostgreSQL / PHP-FPM / Zabbix `ol95zabbix1` |
| `linux-nas-zfs-pcp-telemetry-by-pcp2zabbix.yaml` | `10703` | `Linux NAS ZFS PCP Telemetry by pcp2zabbix` | Métriques `pcp2zabbix` haute fréquence NAS VM 101 |
| `linux-z640-pcp-telemetry-by-pcp2zabbix.yaml` | `10704` | `Linux Z640 PCP Telemetry by pcp2zabbix` | Métriques `pcp2zabbix` Z640 |
