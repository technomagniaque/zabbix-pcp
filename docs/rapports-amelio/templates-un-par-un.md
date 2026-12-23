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

# Passe 2 (consigne du coordinateur : générateur identique au YAML, lecture condensée du YAML)

Méthode : `generate_template.py --check` (YAML versionné = sortie du générateur) puis lecture d'une vue condensée complète du YAML (tous les items, prétraitements, déclencheurs, dépendances, filtres de découverte, graphiques). Le générateur lui-même est lu seulement aux endroits utiles (je ne l'ai pas relu en entier).

## mikrotik-mib

- Générateur = YAML : oui. Lecture : vue condensée complète du YAML (88 items, 21 déclencheurs).
- **Corrigé** (`tools/generate_template.py` ~l.721 et ~l.878) : les paires de déclencheurs « WARNING / HIGH » du stockage (`{#STORAGE.DESCR}: High utilization` / `Critical utilization`) et de la température (`{#GAUGE.NAME}: High temperature` / `Critical temperature`) n'avaient aucune dépendance : au-delà du seuil critique, deux problèmes s'ouvraient à la fois (alerte en double). Dépendance « avertissement → critique » ajoutée (UUID, clés et noms inchangés).
- **Proposé** :
  - `mikrotik.vrrp.state` : « state=3 » (HIGH) et `change()<>0` (WARNING) se déclenchent ensemble lors du passage à l'état 3 ; dépendance du second sur le premier à valider (valeurs d'état VRRP à vérifier dans la MIB).
  - Aucun déclencheur à seuil n'a d'expression de rétablissement (hystérésis) ; seul `min(…,5m)` amortit. Proposition : `recovery_expression` avec seuil − marge (macro).
  - Tendances : `mikrotik.net.if.speed`, `mikrotik.license.level`, `mikrotik.partition.running` (valeurs quasi fixes) pourraient passer à `0` ; gardées car le gain est faible.
  - Intervalle : compteurs d'interface à `{$MIKROTIK.INTERVAL.FAST}` = 1 s, le reste 30 s : conforme à la règle ; `IFSTATS` 30 s (documenté).
- **Essais** : `run_checks.sh --static-only` OK ; import réel PHP 7.0 / 7.4 / 8.0 OK (22 expressions, 15 prototypes de déclencheurs). L'import ne contrôle pas que les dépendances de prototypes se résolvent à l'import réel dans un serveur Zabbix (non testé sur un serveur).

## qnap-qts

- Générateur = YAML : oui. Lecture : vue condensée complète du YAML (60 items, 24 déclencheurs).
- **Corrigé** (`tools/generate_template.py`, nouvelle fonction `add_severity_dependencies`, appelée dans `render_yaml`) : 6 paires avertissement/critique sans dépendance (utilisation mémoire, température des baies, température des disques, espace libre des pools, espace libre des volumes — 5 prototypes ou items + mémoire) : l'avertissement dépend maintenant du critique, donc plus d'alerte en double. Aucun UUID, clé ni nom modifié.
- **Proposé** :
  - `qnap.cpu.util` et la mémoire sont interrogés à `{$QNAP.INTERVAL.FAST}` = 10 s ; la règle d'intervalle demande 1 s pour le CPU et le réseau. Écart non modifié (charge SNMP du NAS à mesurer d'abord) ; la macro permet de le changer.
  - Aucune hystérésis (`recovery_expression`) sur les seuils.
  - Éléments calculés (`qnap.memory.util`, `*.freepct`) : divisent par la capacité ; capacité 0 → item « non pris en charge » (comportement standard Zabbix, pas de garde).
  - Tendances : `qnap.net.if.speed`, `qnap.disk.capacity`, `qnap.raid.capacity` (quasi fixes) pourraient passer à `0`.
- **Essais** : statique OK, conformité 0 erreur, import réel PHP 7.0 / 7.4 / 8.0 OK (24 expressions, 16 prototypes de déclencheurs).

## cisco-sg300 (et correction commune à xikestor-sks8300)

- Générateur = YAML : oui. Lecture : vue condensée du YAML (43 items, 19 déclencheurs, 8 découvertes), partie CPU/PoE/ventilateurs/alimentations/interfaces complète ; les items texte d'inventaire seulement survolés.
- **Corrigé** (`tools/switch_common.py:122`, fichier commun identique dans cisco-sg300 et xikestor-sks8300) : l'item `icmpping` (0/1) avait `trends: 0` alors que `icmppingloss` et `icmppingsec` utilisent `{$…TRENDS}` : plus de statistique de disponibilité à long terme. Il utilise maintenant la macro de tendances du template.
- **Vu et correct** : déclencheur CPU avec hystérésis (`recovery_expression` sur `max(...)<=seuil`) ; PoE avec hystérésis ; états ventilateur/alimentation mutuellement exclusifs (pas de doublon) ; filtres de découverte avec macros, durée de conservation 7 j.
- **Rectificatif à ma première passe** : j'avais signalé `sg300.poe.pse.power` (budget PoE) et `sg300.poe.pse.threshold` comme « sans tendances » ; ce sont des valeurs de configuration quasi fixes, `0` est le bon choix. Idem pour `*.if.speed`.
- **Proposé** : `{$SG300.HISTORY}` = 7 j (écart documenté dans le README, ligne 228) au lieu de 60 j ; pas de dépendance entre « duplex à moitié » et l'état du lien (inutile).
- **Essais** : statique OK ; import réel 7.0 / 7.4 / 8.0 OK pour cisco-sg300. xikestor-sks8300 régénéré avec la même modification (même fichier), import réel à faire avec sa relecture.

## ubiquiti-airmax-ac

- Générateur = YAML : oui. Lecture : vue condensée du YAML (71 items, 15 déclencheurs ; items texte survolés).
- **Corrigé** (`tools/generate_template.py:337`) : `icmpping` avait `trends: 0` (alors que perte et temps de réponse utilisent `{$AIRMAX.TRENDS}`) ; passe à la macro.
- **Vu et correct** : seuil de signal et nombre de stations avec dépendance sur « No SNMP data collection » ; déclencheur d'état d'interface avec rétablissement et opt-in (`{$AIRMAX.IFCONTROL}`) ; tendances à `0` sur les valeurs quasi fixes (mode radio, fréquence, largeur de canal, vitesse nominale, MTU).
- **Proposé** : les compteurs d'interface utilisent `ifInOctets`/`ifOutOctets` 32 bits (`1.3.6.1.2.1.2.2.1.10/16`), non les compteurs 64 bits `ifHC*` : sûr tant que `{$AIRMAX.INTERVAL.FAST}` reste de l'ordre de la seconde, à documenter ou à passer en 64 bits si l'équipement les expose (non vérifié, pas d'accès à un équipement). Pas d'hystérésis sur CPU, mémoire, signal, erreurs.
- **Essais** : statique OK ; import réel 7.0 / 7.4 / 8.0 OK.

## nut

- Générateur = YAML : oui. Lecture : tous les déclencheurs et prototypes (55) et les 5 découvertes, en vue condensée ; les items (89) seulement comptés et leurs intervalles/tendances.
- **Corrigé** : rien. Le template est le mieux construit des relus : hystérésis (`recovery_expression` avec macros `*.HYSTERESIS`) sur températures, charge, batterie, humidité ; dépendances en cascade (communication → exporteur → fichier) sur presque tous les déclencheurs ; état `OB` avec temps de rétablissement ; contrôle des valeurs nulles (`>0 and …`) pour éviter les fausses alertes de tension/fréquence quand l'onduleur ne répond pas ; l'exporteur est livré dans `files/` (installation + service), donc le template est publiable en l'état.
- **Proposé** : (1) `{$NUT.USERNAME}` et `{$NUT.PASSWORD}` ont une valeur vide : à vérifier qu'elles sont bien de type « secret » ou documentées « laisser vide » (non contrôlable dans l'export YAML) ; (2) le dernier déclencheur de limites BMC `Real power exceeds BMC warning` n'a pas de dépendance directe vers `Real power exceeds BMC failure` dans le YAML (la dépendance existe seulement vers `Device is overloaded`) : alerte en double possible ; non corrigé car le prototype dépend de valeurs lues dynamiquement (`last(...)`), à valider avec Étienne.
- **Essais** : générateur à jour ; aucune modification, donc pas de nouvel import.

## nut-energy : ce qu'il faudrait pour le publier (sans rien refaire)

Le template lit `/run/nut-ipmi-web/energie.json`, produit par `energie.py` (dossier `vms/106-nut/` du dépôt apart-lab) : clés JSON en français, calcul d'énergie et de coût à deux tranches propre au contrat d'électricité d'Étienne, serveur « de référence » et « autres appareils » (notion du homelab). Sans le producteur, le template est inutilisable ; avec, il impose un format privé. Options :

| Option | Contenu | Effort estimé | Risque / limite |
| --- | --- | --- | --- |
| A. Ne pas le publier | Le garder dans le dépôt privé, hors `zabbix-templates` publiés | nul | Perte d'un template utile ; règle « tous les templates seront publiés » à lever pour celui-ci |
| B. Publier template + producteur | Livrer un `energie.py` générique dans `files/` (comme `nut`), clés JSON en anglais, tranches/tarifs et appareil de référence en paramètres, service systemd, documentation | moyen : ~1 jour (réécriture du producteur, test, README, contrat v2) | Un second exporteur à maintenir à côté de `zabbix-nut-exporter` |
| C. Intégrer dans l'exporteur NUT existant | Ajouter l'intégration kWh et le coût au `zabbix-nut-exporter` du template `nut`, supprimer le fichier séparé | moyen à élevé : ~1 à 2 jours | Un seul collecteur, mais le template `nut` grossit |
| D. 100 % Zabbix, sans producteur | Éléments calculés/agrégés Zabbix sur `ups.realpower` (`avg()`, `trendsum`) pour kWh, macros de tarif pour le coût | élevé : 2 jours ou plus ; le coût par tranches horaires est difficile à exprimer | Aucun script à installer, mais moins précis (lacunes, dérive) et logique tarifaire limitée |

Recommandation : B si le calcul fin (lacunes, incertitude, étalonnage) a de la valeur pour d'autres ; D si l'objectif est un template simple sans fichier privé. Décision à Étienne.

## linux-pcp-atop (passif et actif)

- Générateur = YAML : oui (les deux variantes). Lecture : vue condensée du YAML passif (90 items, 15 déclencheurs, 4 découvertes). Variante active : après normalisation (UUID, noms, `ZABBIX_PASSIVE`/`ZABBIX_ACTIVE`), **aucune différence de structure** ; les écarts restants sont des artefacts d'expression qui citent le nom de la variante.
- **Corrigé** : rien. Tous les déclencheurs dépendent de « pmcd unreachable » ; fenêtres `min()` de 1 à 5 min ; macros partout.
- **Proposé** : pas d'hystérésis (`recovery_expression`) ; `net.in.errors`/`net.out.errors` sont comparés à `0` en dur (`min(...,1m)>0`), à remplacer par une macro `{$ATOP.NET.ERRORS.WARN}` si on veut un seuil réglable.

## linux-zfs-pcp

- Générateur = YAML : oui. Lecture : vue condensée du YAML (86 items, 14 déclencheurs, 4 découvertes ; seuls les items ZFS/ARC/pool/SMART regardés de près).
- **Corrigé** (`tools/generate_template.py`, nouvelle fonction `add_collector_dependencies`, appelée par `render_yaml`) : aucun des 12 déclencheurs métier n'avait de dépendance sur la santé du collecteur, contrairement à `linux-pcp-atop`. Quand `pmcd` ou le plugin tombe, les problèmes à `last()` (état du pool, SMART, OOM…) restaient ouverts à côté des deux alertes du collecteur. Ils dépendent maintenant de « PCP collector cannot reach pmcd » et « PCP fast collector: no data received ». Clés, UUID, noms inchangés.
- **Proposé** : pas d'hystérésis (température SMART, ARC) ; `pcp.rpc.server.th_fullcnt` comparé à `0` en dur.
- **Essais** : statique OK ; import réel 7.0 / 7.4 / 8.0 OK ; le test de résolution des dépendances dans un vrai serveur n'a pas été fait.

## docker-pcp (passif et actif) et nvidia-gpu-pcp (passif et actif)

- Générateur = YAML : oui. Lecture : vue condensée de tous les déclencheurs et découvertes ; items vus par familles (intervalles, tendances, unités). Variantes actives : mêmes écarts normalisés que `linux-pcp-atop` (aucune différence de structure).
- **Corrigé** : rien. Structure exemplaire : les déclencheurs « PMDA/collecteur » dépendent en cascade de « pmcd unreachable », les paires avertissement/critique (mémoire, température GPU, VRAM, température mémoire) se suivent par dépendance, `nodata` et état de service gardés par `last(pmcd.ok)=1`.
- **Proposé** : pas d'hystérésis ; `change(docker.memory_stats.failcnt)>0` et `change(...ecc.corrected_volatile)>{$NVGPU.ECC.CORR.WARN}` : un redémarrage du compteur ne déclenche rien (correct) ; rien à changer.

## tplink-eap225-outdoor

- Générateur = YAML : oui. Lecture : vue condensée (44 items, 11 déclencheurs) ; items texte survolés.
- **Corrigé** (`tools/generate_template.py`) : `icmpping` avait `trends: 0` ; passe à `{$EAP225.TRENDS}` (comme perte et temps de réponse).
- **Proposé** : compteurs d'interface en 32 bits (`ifInOctets`), voir `ubiquiti-airmax-ac` ; README (`README.md:35`) parle de « operator policy » (formulation à neutraliser avant publication, non critique).
- **Essais** : statique OK ; import réel 7.0 / 7.4 / 8.0 OK.

## xikestor-sks8300

- Générateur = YAML : oui. Lecture : tous les déclencheurs et découvertes (11 déclencheurs) ; items vus par famille.
- **Corrigé** : `icmpping` trends via la macro (fichier commun `tools/switch_common.py`, voir plus haut).
- **Proposé** : le déclencheur CPU utilise la macro `{$SKS8300.CPU.UTIL.CRIT}` mais est de gravité WARNING (même chose dans cisco-sg300) : nom trompeur, à renommer seulement avec une période de transition (macros publiées) ; le déclencheur CPU n'a pas d'hystérésis alors que celui du SG300 en a ; `README.md` cite `{$RMON.INTERVAL.FAST}` (macro d'un autre template, voulu).
- **Essais** : statique OK ; import réel 7.0 / 7.4 / 8.0 : voir sortie plus haut.

## zabbix-server-pg-web, linux-kernel-hw, linux-hw-gpu, linux-zfs-nas

- Générateur = YAML : oui (les quatre). Lecture : vue condensée de tous les déclencheurs et des items (clés, intervalles, tendances, unités) ; variantes actives de linux-kernel-hw : seul écart, `type: ZABBIX_ACTIVE` (le passif omet `type`, c'est le défaut).
- **Corrigé** : rien. Hystérésis et dépendances en cascade (communication → fichier de l'exporteur → collecteur) présentes ; l'exporteur est livré dans `files/` pour zabbix-server-pg-web.
- **Proposé** : pas d'hystérésis sur température et hits ARC ; dans linux-zfs-nas, « No slow data » (`nas.telemetry[slow]`) n'a pas de dépendance sur « No fast data », contrairement à linux-kernel-hw ; `zbxpg.pg.deadlocks.rate` sans unité.

## linux-pcp et linux-workstation-pcp (passif et actif)

- Générateur = YAML : oui. Lecture : tous les déclencheurs (8 + 5 prototypes ; 3).
- **Corrigé** (`tools/generate_template.py` des deux dossiers, fonction `add_collector_dependencies`) : mêmes défauts que `linux-zfs-pcp` : les déclencheurs métier (mémoire corrompue, OOM, pertes softnet, NVMe…) ne dépendaient pas du déclencheur « pmcd en panne » ; ils en dépendent maintenant. Pour linux-workstation-pcp, les deux variantes (passif, actif) régénérées.
- **Essais** : statique OK ; import réel 7.0 / 7.4 / 8.0 OK pour les 3 YAML modifiés ; `check_conformity.py` : 0 erreur.
- Point à valider : « corruption matérielle de mémoire » (DISASTER) dépend maintenant du déclencheur pmcd comme les autres ; un problème déjà ouvert reste ouvert, seul un nouveau problème pendant une panne pmcd est retenu. Si Étienne veut l'exclure, c'est une ligne dans la liste des exceptions.

## Tableau récapitulatif de lecture (passe 2)

| Dossier | Générateur = YAML | Lu en entier |
| --- | --- | --- |
| mikrotik-mib, qnap-qts, cisco-sg300, ubiquiti-airmax-ac, tplink-eap225-outdoor, xikestor-sks8300 | oui | **non** : vue condensée complète des items et déclencheurs, items texte survolés ; générateur lu seulement aux endroits corrigés |
| nut | oui | **non** : déclencheurs et découvertes complets, items comptés |
| linux-pcp-atop, docker-pcp, nvidia-gpu-pcp (+ actifs) | oui | **non** : déclencheurs et découvertes complets, items par familles ; variantes actives comparées au passif |
| linux-zfs-pcp, linux-pcp, linux-workstation-pcp, linux-kernel-hw, linux-hw-gpu, linux-zfs-nas, zabbix-server-pg-web | oui | **non** : déclencheurs complets, items par familles |
| `README`, `README.fr`, `CHANGELOG` de ces dossiers | n/a | **non** (seulement macros, rétention, intervalles, sections de conformité) |

Aucun fichier n'a été lu en entier ligne à ligne (générateur compris) : la lecture porte sur la vue condensée du YAML, qui contient tous les items et déclencheurs mais pas leurs descriptions ni leurs scripts JavaScript complets.

## Ce qui reste à examiner (non vérifié)

- Descriptions d'items/déclencheurs, scripts JavaScript de prétraitement, tags, dashboards (widgets), valuemaps.
- Intervalles de chaque template comparés un à un à la règle 1 s / 30 s : qnap-qts utilise 10 s pour le CPU, rmon 5 s, SG300/SKS8300 30 s (documenté) ; les autres suivent 1 s / 30 s.
- Résolution des dépendances de prototypes de déclencheurs sur un vrai serveur Zabbix (l'import PHP contrôle la structure, pas la résolution).
- Octets d'interface en 32 bits (airmax, eap225) : dépend des OID exposés par l'équipement.


## Passe 3 — correction de la régression « dépendances sur le collecteur » (2026-12-23)

**Règle retenue** : un déclencheur de données (gravité AVERAGE ou plus) ne dépend d'un déclencheur du collecteur que si les deux ont la **même source** (même élément racine en suivant `master_item`). Sinon une alerte matérielle serait réduite au silence alors que sa donnée arrive encore (collecteur lent vs rapide).

| Template | Correction | Commit |
|---|---|---|
| linux-zfs-pcp | Dépendance gardée pour les 3 alertes de source rapide (pertes d'écoute TCP, limitation ARC, threads/rpc NFS) ; retirée pour ECC, OOM, pool non ONLINE, SMART, PMDA (source `pcp.fetch[zfs-slow]`) | `bacc0bc` |
| linux-workstation-pcp (passif + actif) | Retour à l'état d'avant `a25ffef` : aucune dépendance (ECC et OOM viennent de `workstation-slow`) ; inclus dans `bacc0bc` | `bacc0bc` |
| linux-pcp | Dépendance seulement pour l'arrêt de la télémétrie rapide ; états de service `fast`/`slow` inchangés ; retirée des alertes de données (SMART, mémoire corrompue, OOM, TCP) | `0b34fba` |
| nvidia-gpu-pcp (2 variantes) | ECC non corrigible : dépendance retirée (défaut ancien, source `nvidiasmi-slow`) | `442763c` |

**Contrôle permanent** : `check_conformity.py` (`check_dependency_sources`) vérifie la règle pour AVERAGE et plus. Exceptions écrites avec leur raison dans le script : `ubiquiti-airmax-ac` (toute la collecte passe par SNMP), `linux-hw-gpu` et `zabbix-server-pg-web` (un seul fichier lu par `vfs.file.contents`, daté par `vfs.file.time`), `nut` (un seul fichier d'exporteur ; `nut.exporter.config` signale son état), et deux déclencheurs de service de `linux-pcp`. Sur `a25ffef` il signale 28 erreurs (ECC/OOM/pool/SMART de zfs-pcp, ECC/OOM des deux variantes de workstation, alertes de données de linux-pcp, ECC des deux variantes nvidia) ; sur la branche : 0 erreur. Tests : 4 cas ajoutés dans `tests/test_check_conformity.py` (autre source signalée, même source acceptée, exception honorée, gravité faible ignorée) ; 14 tests OK (`commit be537f1`).

**Essais** : `run_checks.sh --static-only` OK ; import PHP 7.0/7.4/8.0 OK pour les 4 templates régénérés ; **import réel dans un serveur Zabbix 8.0** (pod Podman `--network=none` : PostgreSQL 17 + `zabbix-server-pgsql` 8.0 + `zabbix-web-nginx-pgsql` 8.0, `configuration.import` par l'API) : **25 fichiers sur 25 importés sans erreur**, y compris la résolution des dépendances de prototypes. Pod supprimé ensuite (seulement mes propres conteneurs de test).

**Non vérifié** : rendu des widgets/tableaux de bord ; comportement des déclencheurs sur des données réelles (le serveur de test n'a aucun hôte) ; la description de `Real power exceeds BMC warning` (nut-energy) reste à trancher.

**Lecture** : les fichiers n'ont **pas été lus en entier ligne à ligne** : lecture d'une vue condensée (clés, intervalles, prétraitements, expressions, dépendances, filtres de découverte, graphiques) et des générateurs aux endroits utiles.
