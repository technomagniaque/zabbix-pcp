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
