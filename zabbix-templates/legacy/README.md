# Anciens templates Zabbix remplacés (`legacy/`)

Décision d'Étienne (2026-11-18, 07:29) : les anciens templates sont remplacés et conservés ici (`git mv`, historique Git gardé).
`exports-serveur/` reçoit l'export YAML de chaque ancien template tel qu'il était sur le serveur, fait par le script de migration juste avant sa suppression (`<nom>-<templateid>.yaml`, à committer après le lancement).

Une section par template, dans l'ordre alphabétique du fichier (pour fusionner sans conflit les entrées écrites en parallèle).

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
