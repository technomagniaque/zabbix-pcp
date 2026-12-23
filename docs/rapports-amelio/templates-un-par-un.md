# Relecture des templates Zabbix, un par un

Branche `campagne/templates-un-par-un` (départ : `origin/reveil/amelio-2026-12-22-zabbix-descriptions`).
Rapport **en cours** : mis à jour à chaque template. Correction faite dans le générateur (`tools/generate_template.py`) puis YAML régénéré, jamais dans le YAML seul.

## Corrigé

| Template | Gravité | Fichier:ligne | Problème | Correction |
| --- | --- | --- | --- | --- |
| dell-idrac6 | moyenne | `tools/generate_template.py:178,191,247,305` | La macro `{$IDRAC6.TRENDS}` (1095d) était déclarée et documentée (README) mais utilisée par aucun item ; quatre items numériques (2 uptimes, état global, disponibilité SNMP) avaient `trends: '0'` : aucune tendance sur 3 ans malgré la règle de rétention | `trends: '{$IDRAC6.TRENDS}'` sur ces 4 items ; l'item de pièges (LOG) garde `0` (un item LOG n'a pas de tendances) |

## Proposé à Étienne

| Template | Proposition | Raison |
| --- | --- | --- |
| dell-idrac6 | Rien de bloquant. Note : la dépendance Avertissement → Critique est redondante (les deux expressions sont exclusives, `=4` / `=5`) mais inoffensive | Aucune alerte en double possible |

## Essais

| Template | Contrôleur (`generate_template.py --check` + `validate_template.py`) | Import réel PHP 7.0 / 7.4 / 8.0 |
| --- | --- | --- |
| dell-idrac6 | OK (27 UUIDv4, 15 items, 7 macros) — hôte, `--static-only` | OK ×3 (Podman `php:8.3-cli`, `--network=none`, cache copié dans `/tmp`) |

Remarque d'environnement : `run_checks.sh` complet ne peut pas tourner dans l'image `php:8.3-cli` (pas de `python3`) et Podman ne démarre pas avec réseau (`/dev/net/tun` absent). Contournement d'essai seulement : contrôle statique sur l'hôte + `zabbix_import_check.php` dans le conteneur sans réseau.

## Non vérifié

(voir tableau des fichiers)

## Fichiers

| Fichier | Lu en entier |
| --- | --- |
| dell-idrac6/template_dell_idrac6_snmp.yaml | oui |
| dell-idrac6/README.md | oui |
| dell-idrac6/README.fr.md | non (seules les lignes macros/rétention vérifiées) |
| dell-idrac6/tools/generate_template.py | non (seules les sections items/trends) |
