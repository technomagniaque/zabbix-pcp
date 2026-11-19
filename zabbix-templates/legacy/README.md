# Anciens templates Zabbix remplacés (`legacy/`)

Décision d'Étienne (2026-11-18, 07:29) : les anciens templates sont remplacés et conservés ici (`git mv`, historique Git gardé).
`exports-serveur/` reçoit l'export YAML de chaque ancien template tel qu'il était sur le serveur, fait par le script de migration juste avant sa suppression (`<nom>-<templateid>.yaml`, à committer après le lancement).

Une section par template, dans l'ordre alphabétique du fichier (pour fusionner sans conflit les entrées écrites en parallèle).

<!-- BEGIN linux-kernel-hardware -->
## `linux-kernel-hardware-telemetry-by-zabbix-agent.yaml` — « Linux Kernel Hardware Telemetry by Zabbix agent » (templateid `10700`)

- **Remplacé par** : `zabbix-templates/linux-kernel-hw/template_linux_kernel_hw_zabbix_agent.yaml` (« Linux Kernel and Hardware Telemetry by Zabbix agent » `7.0-1`, `templateid=10713`), le 2026-11-19.
- **Pourquoi** : appelait `/usr/local/bin/linux-telemetry.sh fast` chaque seconde (forks shell/awk/grep chaque seconde sur `pve1`, `debian13zfs1`, `agy-cli`, `ol95zabbix1`), export 8.0 non conforme aux directives officielles, `history: 365d` en dur au lieu de `{$LKH.HISTORY.FAST}=60d`. Remplacé par le plugin externe Go natif Zabbix Agent 2 `zabbix-agent2-plugin-linux-telemetry` (compilé sur Z640, 0 fork/s).
- **Fichier déplacé ici** : `linux-kernel-hardware-telemetry-by-zabbix-agent.yaml` + snapshot serveur `exports-serveur/10700-linux-kernel-hw-legacy.yaml`.
- **Migration sur le serveur** : `zabbix-setup/t3-plugins/deployer-t3-fin.sh` (`importer-t3-fin.py`).
<!-- END linux-kernel-hardware -->

<!-- BEGIN linux-nas-zfs-pcp -->
## `linux-nas-zfs-pcp-telemetry-by-pcp2zabbix.yaml` — « Linux NAS ZFS PCP Telemetry by pcp2zabbix » (templateid `10703`)

- **Remplacé par** : `zabbix-templates/linux-zfs-pcp/template_linux_zfs_pcp_agent2.yaml` (« Linux ZFS and Storage PCP Telemetry by Zabbix agent 2 » `7.0-1`, `templateid=10715`), le 2026-11-19.
- **Pourquoi** : utilisait 2 services Python `pcp2zabbix@fast` et `pcp2zabbix@slow` en Zabbix Trapper avec pool `H1`, disques `sda`–`sde`, nœuds `node0`–`node3` et préfixes `nas.pcp.*` codés en dur (`91` items figés sans LLD, `history: 365d` en dur). Remplacé par le plugin externe Go natif Zabbix Agent 2 universel `zabbix-agent2-plugin-pcp` (`libpcp.so.3`, socket Unix `local:`, `pcp.fetch[zfs-fast|zfs-slow]`, 4 règles LLD dont `pcp.pmda.list`, accepte tout PMDA présent et futur sans recompilation).
- **Fichier déplacé ici** : `linux-nas-zfs-pcp-telemetry-by-pcp2zabbix.yaml` + snapshot serveur `exports-serveur/10703-linux-nas-zfs-pcp-legacy.yaml`.
- **Migration sur le serveur** : `zabbix-setup/t3-plugins/deployer-t3-fin.sh` (`importer-t3-fin.py`).
<!-- END linux-nas-zfs-pcp -->

<!-- BEGIN linux-zfs-nas -->
## `linux-zfs-nas-telemetry-by-zabbix-agent.yaml` — « Linux ZFS NAS Telemetry by Zabbix agent » (templateid `10701`)

- **Remplacé par** : `zabbix-templates/linux-zfs-nas/template_linux_zfs_nas_zabbix_agent.yaml` (« Linux ZFS Storage and File Services by Zabbix agent » `7.0-1`, `templateid=10714`), le 2026-11-19.
- **Pourquoi** : appelait `/usr/local/bin/nas-telemetry.sh` chaque seconde, avec les noms propres `h1_*`, `rdma_iwp1s0_up`, `ksmbd_conns`, `qbt_webui_conns`, `svc_ksmbd`, `svc_qbt` codés en dur et `history: 365d` en dur. Remplacé par des clés génériques (`pool_*`, `rdma_up`, `smb_conns`, `app_webui_conns`, `svc_smb`, `svc_nfs`, `svc_app`) alimentées par le plugin Go natif `zabbix-agent2-plugin-linux-telemetry` configuré via `/etc/default/zabbix-telemetry`.
- **Fichier déplacé ici** : `linux-zfs-nas-telemetry-by-zabbix-agent.yaml` + snapshot serveur `exports-serveur/10701-linux-zfs-nas-legacy.yaml`.
- **Migration sur le serveur** : `zabbix-setup/t3-plugins/deployer-t3-fin.sh` (`importer-t3-fin.py`).
<!-- END linux-zfs-nas -->

<!-- BEGIN linux-z640-hardware-gpu -->
## `linux-z640-hardware-gpu-by-zabbix-agent.yaml` — « Linux Z640 Hardware GPU by Zabbix agent » (templateid `10698`)

- **Remplacé par** : `zabbix-templates/linux-hw-gpu/template_linux_hw_gpu_zabbix_agent.yaml` (« Linux Workstation Hardware and AMD GPU by Zabbix agent » `7.0-1`), le 2026-11-19.
- **Pourquoi** : nom/clés en dur `z640.*`, interface `ens5f4d1`, sonde `cxgb4_0000:05:00.4` et 16 cœurs codés en dur ; point S10 : `z640-telemetry.sh fast` lançait 30–40 processus par seconde ; item `z640.nvme.critical_warning` en erreur permanente (`$.nvme_critical_warning` absent du script) ; `history: 365d` en dur au lieu de `{$LHW.HISTORY.FAST}=60d`.
- **Fichier déplacé ici** : `linux-z640-hardware-gpu-by-zabbix-agent.yaml` (export Zabbix 8.0 de `10698`).
- **Migration sur le serveur** : `zabbix-setup/linux-hw-gpu/importer-template-linux-hw-gpu.py` (export `10698`, import du nouveau, macro `{$LHW.RDMA.FILTER.NOT_MATCHES}=:1$` sur `debian13z640eti`, vérification LLD, déliaison sans suppression de `10698`, synchronisation Grafana `debian13z640eti.json`).
<!-- END linux-z640-hardware-gpu -->

<!-- BEGIN linux-z640-pcp -->
## `linux-z640-pcp-telemetry-by-pcp2zabbix.yaml` — « Linux Z640 PCP Telemetry by pcp2zabbix » (templateid `10704`)

- **Remplacé par** : `zabbix-templates/linux-pcp/template_linux_pcp_pcp2zabbix.yaml` (« Linux PCP Telemetry by pcp2zabbix » `7.0-1`), le 2026-11-19.
- **Pourquoi** : préfixes `z640.pcp.*` et instances `nvme0n1p4-8`, `nvme0n1`, `node0` codées en dur ; item `pcp.smart.nvme_attributes.critical_warning` désactivé car PCP renvoie `"0x00"` en hexa (corrigé par préprocessing JS) ; `history: 365d` en dur au lieu de `{$PCP.HISTORY.FAST}=60d` ; trigger en priorité `DISASTER` ; aucune supervision de la santé de `pmcd`/`pcp2zabbix`.
- **Fichier déplacé ici** : `linux-z640-pcp-telemetry-by-pcp2zabbix.yaml` (export Zabbix 8.0 de `10704`).
- **Migration sur le serveur** : `zabbix-setup/linux-pcp/importer-template-linux-pcp.py` (export `10704`, import du nouveau, bascule sur `debian13z640eti`, LLD `pcp-lld-publisher`, synchronisation Grafana).
<!-- END linux-z640-pcp -->

<!-- BEGIN rmon-mib-by-snmp -->
## `rmon-mib-by-snmp.yaml` — « RMON-MIB by SNMP » (templateid `10706`)

- **Remplacé par** : `zabbix-templates/rmon/template_rmon_snmp.yaml`, template « RMON by SNMP » (`7.0-1`), le 2026-11-18.
- **Pourquoi** : export au format 8.0 seulement (refusé par Zabbix 7.0) ; « totaux depuis le démarrage » calculés sur des Counter32 qui reviennent à zéro tous les ~4,29 Go (S9) ; pas de compteurs 64 bits HC-RMON ; pas de nom d'interface ; aucune macro d'intervalle ni de seuil ; 9 walks dont 8 groupes RMON rarement implémentés, et les tables hosts/matrix exposaient toutes les adresses MAC du segment ; déclencheurs sans hystérésis ni dépendances ; non conforme aux directives officielles de Zabbix.
- **Fichiers déplacés ici** : `rmon-mib-by-snmp.yaml` (export Zabbix 8.0 de Gemini) et `provision-rmon-template.py` (ancien script de provisionnement, à ne plus lancer : il recréerait l'ancien template).
- **Migration sur le serveur** : `zabbix-setup/rmon/importer-template-rmon.py` (export → `exports-serveur/rmon-mib-by-snmp-10706.yaml`, import du nouveau, liaison aux mêmes hôtes, vérification de la découverte, déliaison « clear », suppression, dashboard Grafana). Journal : `docs/journal-2026-11-18-rmon-template-public.md`.
<!-- END rmon-mib-by-snmp -->

<!-- BEGIN template-nut -->
## `template_nut.yaml` — « Template_NUT » (templateid `10676`)

- **Remplacé par** : `zabbix-templates/nut/template_nut_ups_zabbix_agent.yaml` (« NUT UPS by Zabbix agent » `7.0-1`) et `zabbix-templates/nut-energy/template_nut_energy_zabbix_agent.yaml` (« NUT Energy and Cost by Zabbix agent » `7.0-1`), le 2026-11-19.
- **Pourquoi** : appelait un script Python `zabbix-nut.py` toutes les `5s` (hors règle 1 s / 30 s, fork périodique, timeouts/format cassé sur plusieurs items), export 8.0 non conforme aux directives officielles, ne couvrait pas le pilote `nut-ipmi-r710` (`r710`) ni l'énergie/coût par contrat versionné.
- **Fichier déplacé ici** : `template_nut.yaml` (export Zabbix 8.0 de `10676`).
- **Migration sur le serveur** : `zabbix-setup/nut/importer-template-nut.py` (export → `exports-serveur/template_nut-10676.yaml`, import des 2 nouveaux templates, liaison sur `nut`, vérification de la découverte, déliaison sans suppression de `10676`, désactivation `status=1` des items `/api/status` d'`idrac6`).
<!-- END template-nut -->

<!-- BEGIN zabbix-server-db-web-extra -->
## `zabbix-server-db-web-extra-by-zabbix-agent.yaml` — « Zabbix Server DB Web Extra by Zabbix agent » (templateid `10702`)

- **Remplacé par** : `zabbix-templates/zabbix-server-pg-web/template_zabbix_server_pg_web_zabbix_agent.yaml` (« Zabbix Server PostgreSQL and Web by Zabbix agent » `7.0-1`), le 2026-11-19.
- **Pourquoi** : export 8.0 en retard de 8 items par rapport au serveur ; appelait `zbxhost-telemetry.sh fast` toutes les `1s` (3 forks/s : `sh` + `date` + `awk`) ; noms de services du lab codés en dur ; `history: 365d` en dur au lieu de `{$ZBXPG.HISTORY.FAST}=60d` ; déclencheur en priorité `DISASTER` (non conforme aux directives officielles) ; pas de détection de fichier figé ni de boucle gelée.
- **Fichier déplacé ici** : `zabbix-server-db-web-extra-by-zabbix-agent.yaml` (export Zabbix 8.0 du dépôt, 17 items ; l'export serveur complet à 25 items est sauvegardé dans `exports-serveur/zabbix-server-db-web-extra-10702.yaml`).
- **Migration sur le serveur** : `zabbix-setup/zabbix-server-pg-web/importer-template-zabbix-server-pg-web.py` (export `10702`, import du nouveau, liaison sur `Zabbix server`, vérification découverte services+TCP, déliaison sans suppression de `10702`, synchronisation Grafana `zabbix-server.json`).
<!-- END zabbix-server-db-web-extra -->
