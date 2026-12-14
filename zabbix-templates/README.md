# Templates Zabbix publics de niveau production (`apart-lab/zabbix-templates`)

Tous les templates de ce répertoire suivent les directives officielles de Zabbix (format d'export **7.0**, importables en **7.0 / 7.4 / 8.0**, UUIDv4 RFC 4122 déterministes, zéro donnée propre au homelab vérifié par `tools/run_checks.sh`, licence MIT auteur `technomagniaque`, macros documentées, rétention 3 niveaux `60d` à `1s`/`30s` + `1095d` trends).
Les anciens exports serveur Zabbix 8.0 sont archivés dans `legacy/` (et leurs snapshots serveur avant migration dans `legacy/exports-serveur/`).

| Répertoire | TemplateID | Nom du template | Collecteur | Hôtes liés |
| --- | --- | --- | --- | --- |
| `rmon/` | `10707` (ol95) / `10840` (ffjd) | `RMON by SNMP` | SNMPv2/v3 (RFC 2819 + HC-RMON RFC 3273) | `ONT-s508cl-8s` (ol95), `sg300-10p` (ffjd) |
| `nut/` | `10708` | `NUT UPS by Zabbix agent` | `zabbix-nut-exporter` (Python persistant TCP 3493, 0 fork/s) | `nut` |
| `nut-energy/` | `10709` | `NUT Energy and Cost by Zabbix agent` | Contrat JSON versionné `/run/nut-ipmi-web/energie.json` | `nut` |
| `zabbix-server-pg-web/` | `10710` | `Zabbix Server PostgreSQL and Web by Zabbix agent` | `zabbix-server-extra-exporter` (Python persistant, 0 fork/s) | `Zabbix server` |
| `linux-hw-gpu/` | `10711` | `Linux Workstation Hardware and AMD GPU by Zabbix agent` | `linux-hw-gpu-exporter` (Python persistant, 0 fork/s) | `debian13z640eti` |
| `linux-pcp/` | `10712` | `Linux PCP Telemetry by pcp2zabbix` | `pcp2zabbix` + `pcp-lld-publisher` | `debian13z640eti` |
| `linux-kernel-hw/` | `10713` | `Linux Kernel and Hardware Telemetry by Zabbix agent` | Plugin Go natif Agent 2 `zabbix-agent2-plugin-linux-telemetry` (0 fork/s) | `Zabbix server`, `pve1`, `debian13zfs1`, `agy-cli` |
| `linux-zfs-nas/` | `10714` | `Linux ZFS Storage and File Services by Zabbix agent` | Plugin Go natif Agent 2 `zabbix-agent2-plugin-linux-telemetry` | `debian13zfs1` |
| `linux-zfs-pcp/` | `10715` | `Linux ZFS and Storage PCP Telemetry by Zabbix agent 2` | Plugin Go natif Agent 2 universel `zabbix-agent2-plugin-pcp` (`libpcp.so.3`, socket Unix `local:`, tout PMDA présent/futur) | `debian13zfs1` |
| `linux-workstation-pcp/` | `10716` | `Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2` | Plugin Go natif Agent 2 `zabbix-agent2-plugin-pcp` (`libpcp.so.3`, profils `workstation-fast`/`slow`, LLD NFSv4/RDMA client à la demande) | `debian13z640eti` |
| `dell-idrac6/` | `10717` | `Dell iDRAC6 by SNMP` | SNMPv2 (`Dell-RAC-MIB` `.10892.2.*` + `SNMPv2-MIB`, `30s`) | `idrac6` |
| `tplink-eap225-outdoor/` | `10718` | `TP-Link EAP225-Outdoor by SNMP` | SNMPv2 (`1.3.6.1.4.1.11863.10.*`, `IP/TCP/UDP`, `IF-MIB::ifTable`, `1s`/`30s` en `walk[...]`) | `my-eap225` (ol95), `eap225-ferme`, `eap225-maison` (ffjd, `10834`) |
| `mikrotik-mib/` | `10719` (ol95) / `10832` (ffjd) | `MikroTik RouterOS by SNMP (MIKROTIK-MIB)` | SNMPv2 (`MIKROTIK-MIB` `.14988` + IF-MIB 64 bits + HOST-RESOURCES, 4 `walk[...]` `1s`/`30s`) | `RB5009UG` (ol95), `router.ffjd.lan` (ffjd) |
| `qnap-qts/` | `10833` (ffjd) | `QNAP QTS-MIB by SNMP` | SNMPv2 (`QTS-MIB` `.55062` + `NAS-MIB` `.24681`, 3 `walk[...]` `10s`/`30s`/`5m`) | `qnap` / `ffjdqnap` (ffjd) |
| `ubiquiti-airmax-ac/` | `10837` (ffjd) | `Ubiquiti airMAX AC by SNMP` | SNMPv1/v2 (`UBNT-AirMAX-MIB` `.41112` + IF-MIB, `1s`/`30s` en `walk[...]`) | `airmax-maison`, `airmax-ferme` (ffjd) |
| `cisco-sg300/` | `10841` (ffjd) | `Cisco SG300 by SNMP` | SNMPv2 (`CISCOSB` CPU/environnement/PoE + POWER-ETHERNET-MIB + IF/EtherLike + ENTITY-MIB, `1m`/`1h`) — **complément de `RMON by SNMP`** (remplace `Cisco IOS by SNMP`) | `sg300-10p` (ffjd) |
| `xikestor-sks8300/` | `10720` (ol95) | `XikeStor SKS8300 by SNMP` | SNMPv2 (OID privés UNIPOE `.52208` CPU/mémoire/flash + IF/EtherLike + ENTITY-MIB, `1m`/`1h`) — **complément de `RMON by SNMP`** | `ONT-s508cl-8s` (ol95) |
| `nvidia-gpu-pcp/` | `(à attribuer)` | `NVIDIA GPU by PCP nvidia-smi PMDA and Zabbix agent 2` | Plugin Go natif Agent 2 `zabbix-agent2-plugin-pcp` + PMDA Python `nvidiasmi` (`nvidia-smi --loop-ms=1000`, 0 fork/s) | — |
| `linux-pcp-atop/` | `(à attribuer)` | `Linux atop-style Performance by PCP and Zabbix agent 2` | Plugin Go natif Agent 2 `zabbix-agent2-plugin-pcp` (profils `atop-fast`/`atop-slow`, CPU/cœur, PSI, disques/DM, NIC, états processus + Top 5) | — |
| `docker-pcp/` | `(à attribuer)` | `Docker containers by PCP docker PMDA and Zabbix agent 2` | Plugin Go natif Agent 2 `zabbix-agent2-plugin-pcp` + PMDA amont `docker` (0 fork/s côté Agent 2, sans accès au socket Docker) | — |
