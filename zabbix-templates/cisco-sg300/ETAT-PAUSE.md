# Cisco SG300 by SNMP — état à la mise en pause (2026-12-06)

Travail mis en pause à la demande d'Étienne. Branche `worktree-agent-a712e5c00cf90a729`.

## Fait
- `mibs-sources/` : MIB CISCOSB (copie LibreNMS) + `README.md` (source).
- `tools/switch_common.py` relu et corrigé (détail plus bas).
- `tools/generate_template.py` : générateur déterministe (`--check`, `--macros-md`), template 7.0-1,
  préfixe `sg300.`, macros `{$SG300.*}`, déclencheurs « Cisco SG300: … », sans `templates:` liés.
- `template_cisco_sg300_snmp.yaml` généré : 20 éléments, 6 LLD (châssis ENTITY-MIB, interfaces,
  ventilateurs, alimentations, PoE PSE, ports PoE), 23 prototypes, 19 déclencheurs et prototypes,
  20 macros, 1 graphique CPU + 1 prototype de graphique PoE.
  - CPU : un seul walk (rlCpuUtilEnable + 3 rlCpuUtilDuringLast*), IN_RANGE 0..100 → la valeur 101
    (mesure désactivée) est écartée ; déclencheur WARNING : min(5 min, 15m) > 90 %, rétablissement
    quand max(15m) ≤ 90 % ; INFO si rlCpuUtilEnable = false.
  - Environnement : un seul walk de rlEnvPhysicalDescription (1.3.6.1.4.1.9.6.1.101.83.1) qui couvre
    ventilateurs et alimentations (table d'alimentations absente = aucune ligne, pas d'erreur).
    Filtre LLD sur l'état ^5$ (notPresent) ; déclencheurs critique (3,4) AVERAGE, warning (2,6) WARNING.
  - PoE : walk RFC 3621 + ifName (LLD des ports par JavaScript qui croise group.port avec ifName),
    walk séparé CISCOSB-POE (tension, courant, puissance). Utilisation du budget en % par JavaScript
    (seuil {$SG300.POE.UTIL.WARN}=90), PSE faulty/off, port fault(4), « PoE stopped delivering power »
    (passage depuis deliveringPower, hors disabled ; {$SG300.POE.CONTROL} par port). otherFault(6)
    n'est pas alarmé (état normal mesuré sur la plupart des ports du SG300).
  - Pas de rlPhdUnitEnvParamTable (colonnes non conformes au MIB sur ce firmware), pas de température.
- `tools/validate_template.py` : structure, UUIDv4, descriptions, tags, références des déclencheurs et
  graphiques, dépendances, macros définies/utilisées, macros LLD produites, OID déclarés, OID CISCOSB
  résolus dans mibs-sources/, interdiction des compteurs de trafic/erreurs (domaine de RMON).
- `tools/test_preprocessing.py` : JavaScript exécuté sous node (ou dukpy), simulation des LLD et de
  chaque « SNMP walk value » sur des walks d'exemple SG300-10P. Tests de mutation faits : ils échouent bien.
- `tools/run_checks.sh` (`--static-only`, `--deny-file` pour les chaînes propres au site, hors dépôt),
  `tools/zabbix_import_check.php` (copie de rmon), `LICENSE` (MIT), `.gitignore`.

## Décisions
- UUID du groupe : officiel `36bff6c29af64692839d077febfc7079` (comme rmon et l'export réel du serveur),
  pas `…707a` (erreur dans la consigne, présente aussi dans les templates EAP225 et airMAX).
- Les LAG (Po*, ifType 161) ne sont pas découverts par défaut ({$SG300.IF.TYPE.MATCHES}=^6$) ;
  à documenter : mettre ^(6|161)$ pour les inclure.
- Clés maîtres du module commun laissées en `.walk` (sg300.entity.walk, sg300.if.walk) pour ne pas
  casser le template XikeStor ; les maîtres propres au SG300 sont en `.get`.

## Modifications de switch_common.py (API publique inchangée)
1. Nouvel assistant `lld_filter()` : filtres LLD avec `formulaid` A, B, C…
2. `delay: '0'` sur les prototypes et règles LLD dépendants (comme un export 7.0).
3. Duplex : `CUSTOM_VALUE` 1 (unknown) si le port n'a pas d'entrée dot3StatsTable.
4. Vitesse : multiplicateur passé en paramètre (plus d'insertion par position `protos[2]`).
5. LLD renommée « ENTITY-MIB chassis discovery » (le nom doit finir par « discovery »).
6. **Correctif inventory_link : APPLIQUÉ** — plus d'`inventory_link` sur les prototypes ENTITY-MIB
   (le paramètre `inventory` reste dans la signature, ignoré).
7. **Correctif UUID …7079 : APPLIQUÉ** (dans generate_template.py ; le module commun n'a pas d'UUID de groupe).

## Reste à faire (prochaines étapes exactes)
1. Écrire `README.md` (anglais, niveau rmon) et `README.fr.md` : section en tête « complément de RMON by
   SNMP » (lier les deux templates), tableau « qui couvre quoi », remplacement de « Cisco IOS by SNMP »,
   modèles supportés (SG300/Sx300 CISCOSB), non couvert et pourquoi (température, mémoire, trafic),
   macros (`python3 tools/generate_template.py --macros-md`), éléments, déclencheurs, installation,
   LAG, PoE otherFault, CPU haut par nature, sysUpTime qui reboucle à 497 jours.
2. Écrire `CHANGELOG.md` (7.0-1, première version).
3. `bash tools/run_checks.sh --static-only --deny-file <liste hors dépôt>` : échoue aujourd'hui
   uniquement parce que README.md / README.fr.md / CHANGELOG.md n'existent pas encore.
4. Import réel : caches déjà clonés dans `.cache/` (symfony-yaml, zabbix-7.0/7.4/8.0 sparse, ignorés
   par git) ; lancer avec docker, l'image `php:8.3-cli` est présente :
   `docker run --rm -v "$PWD":/w -w /w php:8.3-cli php tools/zabbix_import_check.php .cache/zabbix-7.0/ui .cache/symfony-yaml template_cisco_sg300_snmp.yaml`
   (puis 7.4 et 8.0). Pas encore exécuté.
5. Rapport final au coordinateur (fichiers, choix, modifications de switch_common.py, commits).
