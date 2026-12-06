# État en pause — template « XikeStor SKS8300 by SNMP »

## Fait
- `tools/generate_template.py` (déterministe, `--check`, `--macros-md`) → `template_xikestor_sks8300_snmp.yaml`
  (25 éléments, 8 déclencheurs, 2 LLD, 9 prototypes, 3 prototypes de déclencheurs, 3 graphiques, 16 macros).
- `tools/validate_template.py` (contrôles EAP225 + règle « complément de RMON » : aucun OID de trafic/RMON,
  OID privés .8/.9 interdits, formules calculées, dépendances, graphiques, macros inutilisées).
- `tools/run_checks.sh` (`--static-only` + partie PHP), `tools/zabbix_import_check.php` (copie), `LICENSE`, `.gitignore`.
- `tests/test_preprocessing.py` (unittest, 8 tests) : walk/REGEX/MULTIPLIER/formule mémoire rejoués sur les 3 relevés réels.
- `README.md` (anglais) rédigé, complet (section complément RMON + tableau, modèles, méthode OID, macros, éléments, déclencheurs, limites).
- Import réel vérifié : `zabbix_import_check.php` OK pour 7.0, 7.4 et 8.0 (php:8.3-cli dans docker, sources Zabbix en tarball dans le scratchpad).

## Reste à faire
1. `README.fr.md` (traduction française du README.md).
2. `CHANGELOG.md` (entrée `7.0-1 — 2026-12-06`, première version).
3. Relancer `bash tools/run_checks.sh --static-only` (le grep « chaînes du lab » exige README.fr.md et CHANGELOG.md présents).
4. Commits `docs: …`, puis rapport final.

## Décisions
- Groupe : UUID officiel Zabbix `36bff6c29af64692839d077febfc7079` (comme rmon), et non `…707a` demandé
  (valeur héritée d'EAP225, différente du groupe officiel) — à confirmer par Étienne.
- CPU : éléments occupé % 5 s/30 s/1 min/5 min (.10/.14/.15/.16) ; idle (.2–.5) et « depuis démarrage » (.17) non repris.
  Déclencheur : min(1 min, 5m) > `{$SKS8300.CPU.UTIL.CRIT}`=90 (WARNING).
- Mémoire : total (.6), utilisée (.7), utilisation = élément calculé ; > `{$SKS8300.MEMORY.UTIL.MAX}`=90 pendant 5m (AVERAGE).
- Flash (.12) : REGEX Use/Size/Used/Available, M × 1048576 ; > `{$SKS8300.FLASH.UTIL.WARN}`=90 (WARNING).
- Chaîne de puce (.1) « RTL8390 » conservée à titre informatif (SoC réel RTL9303). Build firmware non ajouté (doublon ENTITY SoftwareRev).
- Cadences : `{$SKS8300.INTERVAL.PERF}`=1m (nouvelle macro), état 1m, inventaire 1h ; un walk par groupe.
- Pas de tableau de bord (graphiques seulement).

## Modifications de switch_common.py (à réconcilier avec la copie Cisco SG300)
- `entity_lld()` / `proto()` : suppression de `inventory_link` sur les prototypes (refusé par le schéma
  d'import 7.0/7.4/8.0 : « unexpected tag inventory_link »). Paramètre `inventory` conservé, inutilisé. Aucune autre modification.
