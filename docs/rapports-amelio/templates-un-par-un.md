# Relecture des templates Zabbix, un par un

Branche `campagne/templates-un-par-un` (départ : `origin/reveil/amelio-2026-12-22-zabbix-descriptions`).
Rapport **en cours** : mis à jour à chaque template. Correction faite dans le générateur (`tools/generate_template.py`) puis YAML régénéré, jamais dans le YAML seul.

## Corrigé

| Template | Gravité | Fichier:ligne | Problème | Correction |
| --- | --- | --- | --- | --- |
| dell-idrac6 | moyenne | `tools/generate_template.py:178,191,247,305` | La macro `{$IDRAC6.TRENDS}` (1095d) était déclarée et documentée (README) mais utilisée par aucun item ; quatre items numériques (2 uptimes, état global, disponibilité SNMP) avaient `trends: '0'` : aucune tendance sur 3 ans malgré la règle de rétention | `trends: '{$IDRAC6.TRENDS}'` sur ces 4 items ; l'item de pièges (LOG) garde `0` (un item LOG n'a pas de tendances) |
| rmon | basse | `README.md:238`, `README.fr.md:193-194` | La doc disait que l'intervalle par défaut est 1 s (~20 valeurs/s par port) alors que `{$RMON.INTERVAL.FAST}` vaut 5 s depuis 7.0-2 ; la version française citait « la règle d'intervalle d'Étienne » (mention personnelle dans un document public) | Texte aligné sur 5 s (~4 valeurs/s, ~20 à 1 s) ; mention retirée |
| nut-energy | moyenne | `README.md` (tableau des macros) | Le tableau annonçait 5 macros fausses : `STALE.MAX`=120 (réel 30), `NODATA`=5m (réel `NODATA.TIME`=1m), `HISTORY`=30d et `TRENDS`=365d (n'existent pas), et omettait `INTERVAL.FAST/SLOW`, `HEARTBEAT`, `CURRENCY` | Tableau réécrit d'après le générateur (7 macros) + phrase précisant que l'historique/tendances sont ceux par défaut du serveur |
| 18 dossiers (dell-idrac6 FR, docker-pcp, linux-hw-gpu, linux-kernel-hw FR, linux-pcp, linux-pcp-atop, linux-workstation-pcp FR, linux-zfs-nas FR, linux-zfs-pcp, mikrotik-mib, nut FR, nut-energy FR, nvidia-gpu-pcp FR, qnap-qts, rmon FR, tplink-eap225-outdoor FR, ubiquiti-airmax-ac FR, zabbix-server-pg-web) | **haute** (règle de publication « macros documentées ») | `README.md` / `README.fr.md` de chaque dossier (section « Macros » ou « Additional macros / Macros supplémentaires » ajoutée avant la licence) | Comparaison automatique macros du YAML / macros citées dans les README : de 1 à 41 macros du template absentes du README (ex. mikrotik : 28 sur 29 ; linux-pcp-atop : 25 sur 25 ; nut FR : 41). Le README mikrotik annonçait « 29 documented macros » sans en lister aucune | Section générée d'après le YAML (macro, valeur par défaut, description anglaise de l'export) ; 25 fichiers modifiés, YAML inchangés. Les descriptions restent en anglais dans les README français |

## Proposé à Étienne

| Template | Proposition | Raison |
| --- | --- | --- |
| nut-energy | **Publiabilité** : le template lit un fichier JSON privé (`/run/nut-ipmi-web/energie.json`, clés en français) produit par un script maison (`vms/106-nut/energie.py`). C'est contraire à la règle « jamais de supervision branchée sur le JSON privé d'une page web (NUT, SNMP, agent seulement) » et un utilisateur public ne peut pas le produire. Choisir : le garder hors publication, ou publier aussi le producteur et le contrat (`CONTRAT.md`) | Décision d'architecture, pas une correction sûre |
| nut-energy | Historique/tendances laissés aux défauts Zabbix (31 j / 365 j) : pour appliquer la règle 60 j / 3 ans, ajouter des macros `{$NUT.ENERGY.HISTORY}` / `{$NUT.ENERGY.TRENDS}` (la doc d'origine les annonçait déjà) | Changement de comportement, à valider |
| tous (SG300, EAP225, AirMax, SKS8300, NUT, ...) | Beaucoup d'items d'état/énumération ont `trends: '0'` (ex. `*.if.status`, `*.if.admin`, `*.psu.status`) ; c'est la pratique courante de Zabbix pour les énumérations. Mais des valeurs numériques comme `sg300.poe.pse.power` (W), `sg300.poe.pse.threshold` (%), `*.if.speed`, `rmon.ether.counter.bits` n'ont pas de tendances : à trancher, template par template | Règle « tendances 3 ans sauf raison écrite » : aucune raison écrite trouvée |
| rmon | `{$RMON.HISTORY}` = 7 j et `{$RMON.INTERVAL.FAST}` = 5 s (au lieu de 60 j et 1 s) : écart **documenté** (README, mesure sur SG300 : 1 s saturait le processeur du switch). Non modifié | Choix déjà argumenté, à confirmer |
| dell-idrac6 | Rien de bloquant. Note : la dépendance Avertissement → Critique est redondante (les deux expressions sont exclusives, `=4` / `=5`) mais inoffensive | Aucune alerte en double possible |

## Essais

| Template | Contrôleur (`generate_template.py --check` + `validate_template.py`) | Import réel PHP 7.0 / 7.4 / 8.0 |
| --- | --- | --- |
| dell-idrac6 | OK (27 UUIDv4, 15 items, 7 macros) — hôte, `--static-only` | OK ×3 (Podman `php:8.3-cli`, `--network=none`, cache copié dans `/tmp`) |
| 18 dossiers ci-dessus | `check_conformity.py zabbix-templates` : 0 erreur ; `run_checks.sh --static-only` de chaque dossier modifié : ALL CHECKS PASSED ; nouvelle comparaison README/macros : plus aucune macro manquante (restent des faux positifs d'échappement `\|` du Markdown, et `{$SNMP_COMMUNITY}`, macro intégrée) | YAML inchangés sauf dell-idrac6 (déjà importé ×3) |
| rmon | statique OK (`--static-only`) ; doc seulement, YAML inchangé | non relancé (YAML identique) |
| nut-energy | générateur à jour + `run_checks.sh --static-only` OK ; doc seulement, YAML inchangé | non relancé (YAML identique) |

Contrôle transversal (script jetable, hors dépôt) : sur les 25 YAML hors `legacy`, **tous les graphiques font référence à des items ou prototypes existants** (0 manquant). Les widgets de tableau de bord n'ont pas été vérifiés finement.

Remarque d'environnement : `run_checks.sh` complet ne peut pas tourner dans l'image `php:8.3-cli` (pas de `python3`) et Podman ne démarre pas avec réseau (`/dev/net/tun` absent). Contournement d'essai seulement : contrôle statique sur l'hôte + `zabbix_import_check.php` dans le conteneur sans réseau.

## Non vérifié

- **Seuls 3 templates sur 22 ont été relus en profondeur** (dell-idrac6, rmon, nut-energy). Les 19 autres n'ont eu que les contrôles automatiques transversaux (graphiques, macros/README, comptage des `trends: 0`, drapeaux sur les seuils). **Arrêt volontaire** : la relecture des ~35 000 lignes de YAML restantes dépasse ce que le quota permet ; la reprise est à planifier.
- Pas relu : intervalles 1 s / 30 s des autres templates (les intervalles sont tous des macros ; valeurs non comparées une à une), hystérésis et dépendances des déclencheurs, divisions par zéro, découvertes (filtres, durée de conservation).
- Les widgets de tableau de bord ne sont pas vérifiés.
- Les READMEs ajoutés contiennent des descriptions de macros en anglais même dans les fichiers français.
- Essai réel d'import 7.0/7.4/8.0 : seulement pour dell-idrac6 (seul YAML modifié).

## Fichiers

| Fichier | Lu en entier |
| --- | --- |
| dell-idrac6/template_dell_idrac6_snmp.yaml | oui |
| dell-idrac6/README.md | oui |
| dell-idrac6/README.fr.md | non (seules les lignes macros/rétention vérifiées) |
| dell-idrac6/tools/generate_template.py | non (seules les sections items/trends) |
| rmon/template_rmon_snmp.yaml | non : vue condensée (clés, intervalles, prétraitements, expressions de déclencheurs, dépendances, filtres LLD, graphiques) ; expressions d'anomalie tronquées à l'affichage |
| rmon/README.md, README.fr.md | non (sections macros, rétention, intervalles, conformité) |
| nut-energy/template_nut_energy_zabbix_agent.yaml | oui (vue condensée complète de tous les items et déclencheurs) |
| nut-energy/README.md | oui |
| nut-energy/README.fr.md | non (début seulement) |
| nut-energy/CONTRAT.md | non (début) |
| README (EN/FR) des 18 dossiers listés ci-dessus | non (seule la section macros a été comparée au YAML puis complétée) |
| **Tous les autres dossiers** (cisco-sg300, docker-pcp, linux-hw-gpu, linux-kernel-hw, linux-pcp, linux-pcp-atop, linux-workstation-pcp, linux-zfs-nas, linux-zfs-pcp, mikrotik-mib, nut, nvidia-gpu-pcp, qnap-qts, tplink-eap225-outdoor, ubiquiti-airmax-ac, xikestor-sks8300, zabbix-server-pg-web) | **non** : seulement le contrôle automatique transversal ci-dessus (graphiques, comptage des `trends: 0`) |
