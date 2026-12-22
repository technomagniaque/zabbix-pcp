# Unité zabbix-descriptions — rapport (2026-12-22)

## Résumé
- 44 descriptions de déclencheurs et prototypes écrites en anglais : 24 dans `qnap-qts`, 20 dans `mikrotik-mib`.
- Elles sont dans les générateurs (`tools/generate_template.py`, table `TRIGGER_DESCRIPTIONS` par nom, fonction `apply_trigger_descriptions` qui échoue si une entrée est inutilisée). Les YAML sont régénérés.
- Le diff des YAML ne contient que des lignes ajoutées (`description:`) : 0 ligne supprimée ; UUID, clés, noms et expressions inchangés. `generate_template.py --check` passe.

## Corrigé dans `zabbix-templates/tools/check_conformity.py`
- `import os` inutile retiré ; code mort de `_is_builtin` simplifié.
- Commentaire de `EMAIL_RE` corrigé (il n'exclut que les unités systemd, pas `x@y.yaml`).
- Macros à contexte : une macro déclarée `{$X:"a"}` déclare aussi le nom de base `X`.
- Dossier racine absent : message clair, code 2.
- Nouveau contrôle `generate_template.py --check` pour chaque template qui a un générateur (`check_generator`) ; les 20 générateurs passent.
- `tests/test_check_conformity.py` : `test_real_repo_has_no_gap` exige zéro écart ; nouveaux tests (contexte, code 2, générateur périmé).

## CHANGELOG
`qnap-qts`, `mikrotik-mib` (descriptions) et `linux-zfs-pcp` (bloc vendor dans le générateur, commit `acef8c2`).

## Tests
- `python3 -B -m unittest tests.test_check_conformity` : 10 tests OK.
- `check_conformity.py` : 0 erreur.
- `run_checks.sh --static-only` : qnap-qts, mikrotik-mib, linux-zfs-pcp OK.

## Non vérifié
- Import réel sur Zabbix 7.0/7.4/8.0 (fait par le coordinateur).
- Les descriptions s'appuient sur les expressions, macros et value maps du générateur, pas sur un test sur matériel.
