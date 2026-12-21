# Vérification — unité al-zabbix-templates (zabbix-pcp)

Fil `verif-amelio-2026-12-21-al-zabbix-templates`. Branche vérifiée : `reveil/amelio-2026-12-21-al-zabbix-templates` (commit `009bef9`, base `a44c888`). La branche de l'unité n'a pas été modifiée.

## Verdict : **accepté** (avec 4 réserves mineures, aucune bloquante)

## Ce qui a été relu

| Fichier | Résultat |
|---|---|
| `zabbix-templates/linux-zfs-pcp/template_linux_zfs_pcp_agent2.yaml` | **OK** : bloc `vendor` ajouté (`technomagniaque`, `7.0-1`), même forme que les 21 autres templates du dépôt. Correction juste, dans le périmètre. |
| `zabbix-templates/tools/check_conformity.py` (nouveau) | **OK** : lecture seule, aucune écriture, aucun réseau, aucun secret. Regex UUID v4 correcte (12+`4`+3+`[89ab]`+15 = 32). Dossiers `legacy`, `bin-php`, `upstream-patches`, `tools` ignorés comme annoncé. |
| `tests/test_check_conformity.py` (nouveau) | **OK** : 7 tests `unittest` sans réseau (cas bon, UUID invalide, macro non déclarée, IP privée + version, doublon d'UUID, fichiers manquants, exécution sur le dépôt). |
| `docs/rapports-amelio/al-zabbix-templates.md` | **OK** : honnête sur ses limites (pas de relecture sémantique, pas d'import réel). |

Périmètre : `zabbix-templates/`, plus `tests/` et `docs/`, tous trois autorisés. Pas de renommage, pas de secret, rien qui défasse le travail récent (variantes actives, `bin-php`, retrait du dispatcher `wg2`). Les décisions d'Étienne sur les templates publiables (2026-11-21) sont respectées.

## Défauts

| # | Gravité | Fichier:ligne | Défaut |
|---|---|---|---|
| 1 | basse | `zabbix-templates/tools/check_conformity.py:19` | `import os` jamais utilisé. |
| 2 | basse | `tests/test_check_conformity.py` (`test_real_repo_runs`) | Aucune assertion sur le résultat : il ne fait qu'afficher les écarts. Il ne protège donc pas contre une régression (par exemple un futur template sans `vendor`). À durcir quand D1 sera réglé : `assertEqual(errs, [])`. |
| 3 | basse | `check_conformity.py`, `_is_builtin` | La branche `startswith(("HOST.", …))` est du code mort, car la regex ne capte que `{$…}` et jamais `{HOST.NAME}`. L'entrée `"MACRO"` est inexpliquée. Sans effet, mais trompeur. |
| 4 | basse | `check_conformity.py`, `EMAIL_RE` | Le commentaire dit qu'il exclut aussi les noms de fichiers (`x@y.yaml`), mais seuls `service`, `socket`, `timer` et `target` sont exclus. Un faux positif reste possible. De même, une macro à contexte `{$X:"a"}` déclarée avec son contexte peut être signalée comme « non déclarée » (la regex ne garde que le nom). |
| 5 | info | `linux-zfs-pcp/CHANGELOG.md` | Le correctif `vendor` n'y est pas consigné. À ajouter au prochain passage sur ce template. |

## Non vérifié par moi

Bash de cette session n'autorise que `unittest`, `py_compile` et `bash -n`. Je n'ai pas pu extraire la branche de l'unité pour relancer ses 7 tests ni exécuter le contrôleur sur les 19 dossiers. Je m'en remets donc aux sorties annoncées dans son rapport (7 tests OK, 44 écarts restants, tous de type D1). Seule la relecture statique est faite par moi. Le coordinateur peut relancer :
`python3 -m unittest tests.test_check_conformity` sur la branche.

## À décider par Étienne

| # | Sujet | Détail |
|---|---|---|
| D1 | 44 déclencheurs sans `description` | 24 dans `qnap-qts`, 20 dans `mikrotik-mib`. Les lignes directrices Zabbix les recommandent pour la publication. Rédaction à la main, à valider par un import réel (`tools/run_checks.sh`). |
| D2 | Brancher le contrôleur dans la CI / `run_checks.sh` | Utile surtout après D1, quand le contrôleur pourra devenir bloquant. |

## À compiler ou déployer

Rien à compiler. Rien à déployer en urgence : le correctif `vendor` de `linux-zfs-pcp` ne demande qu'un ré-import (import sans suppression, `deployer-template.py`) au prochain déploiement, sur le serveur Zabbix de la VM 102.
