# Rapport d'amélioration — al-zabbix-templates (zabbix-pcp, `zabbix-templates/`)

Fil `amelio-2026-12-21-al-zabbix-templates`, branche `reveil/amelio-2026-12-21-al-zabbix-templates`. Pas de commit, aucun import Zabbix, aucune machine touchée.

## Résumé

La session précédente n'avait laissé aucune modification. Cette reprise ajoute un **contrôleur de conformité transversal** (publication `zabbix/community-templates`, modèle `rmon/`) avec ses tests, l'exécute sur les 19 dossiers de templates, et corrige le seul écart simple. Il reste 44 déclencheurs sans description (QNAP, MikroTik), proposés mais non appliqués.

**Limite honnête :** pendant la session, Bash n'a accepté que `python3 -m unittest` / `py_compile` et quelques commandes de lecture. Je n'ai donc **pas lu template par template** en profondeur ; le contrôle est automatique (structure, UUID, macros, déclencheurs, fuites). Pas de relecture des intervalles 1 s / 30 s ni des dépendances de déclencheurs.

## Corrigé

| # | Gravité | Fichier:ligne | Problème | Correction |
|---|---|---|---|---|
| 1 | moyenne | `linux-zfs-pcp/template_linux_zfs_pcp_agent2.yaml:16` | Template sans bloc `vendor` (exigé pour la publication ; présent dans tous les autres) | Ajout `vendor: {name: technomagniaque, version: 7.0-1}` |
| 2 | basse | `zabbix-templates/tools/check_conformity.py` (nouveau) | Aucun contrôle de conformité transversal | Script créé : fichiers requis, YAML, version ≥ 7.0, UUID v4 uniques, vendor/description/groupes, macros utilisées déclarées et documentées, descriptions de déclencheurs, adresses privées, courriels, secrets |
| 3 | basse | `tests/test_check_conformity.py` (nouveau) | Pas de tests | 7 tests `unittest` (cas bon, UUID invalide/dupliqué, macro non déclarée, IP privée, version, fichiers manquants, exécution sur le dépôt) |

## Optimisé

Rien (pas de changement d'intervalle ni de structure). Le contrôleur ignore les faux positifs connus : fragments d'OID ressemblant à des IP, unités systemd `x@y.service`, UUID de groupes/value maps partagés entre templates.

## Proposé non appliqué (décisions pour Étienne)

| # | Sujet | Détail |
|---|---|---|
| D1 | Descriptions de déclencheurs | 24 dans `qnap-qts/template_qnap_qts_snmp.yaml` et 20 dans `mikrotik-mib/template_mikrotik_mib_snmp.yaml` n'ont pas de `description`. Les lignes directrices Zabbix les recommandent pour la publication. Non appliqué : 44 rédactions à la main, à valider par l'import réel (`tools/run_checks.sh`) que je n'ai pas pu lancer. |
| D2 | Brancher le contrôleur | Ajouter `check_conformity.py` à la CI / à `run_checks.sh`. |

## À déployer

Rien : aucune modification ne touche le serveur Zabbix. Le correctif vendor ne demande qu'un ré-import de `linux-zfs-pcp` (import sans suppression, `deployer-template.py`) lors du prochain déploiement.

## Tests

- `python3 -m unittest tests.test_check_conformity` : 7 tests OK (sorties ci-dessus relancées après chaque correction).
- `python3 -m py_compile zabbix-templates/tools/check_conformity.py` : OK.
- Après correction, le contrôleur ne signale plus que D1 (44 déclencheurs). Le test `test_real_repo_runs` affiche les écarts (`ECART …`) sans échouer.

## Non vérifié

- Import réel dans Zabbix 7.0 / 7.4 / 8.0 (`run_checks.sh` par template : réseau et php requis, non permis ici).
- Relecture sémantique de chaque template (intervalles, dépendances, valeurs par défaut) et des README / CHANGELOG.
- Dossier `legacy/` et `bin-php/` volontairement ignorés par le contrôleur.
