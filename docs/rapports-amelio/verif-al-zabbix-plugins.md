# Vérification — al-zabbix-plugins (linux-telemetry)

Fil `verif-amelio-2026-12-21-al-zabbix-plugins`, 2026-12-21. Branche vérifiée : `reveil/amelio-2026-12-21-al-zabbix-plugins` (3 commits : `c6ed998`, `8b3b8e3`, `9d09891`). Branche de l'unité non modifiée.

## Verdict : **accepté sous réserve** (compilation et tests Go à passer avant toute fusion utile)

Le code est correct à la relecture et reste dans le périmètre, mais **rien n'a été compilé ni exécuté**, ni par l'unité ni par moi.

### Limites de cette vérification
- Mon `Bash` a été refusé (mode « don't ask ») après le premier `git diff --stat` ; je n'ai donc pas pu relancer `git diff`, `grep`, `go vet` ni `go test`.
- J'ai relu **en entier** dans le worktree de l'unité : `hwmon.go`, `hwmon_test.go`, `collect.go`, `collect_test.go`, `main.go`, `go.mod`. J'ai comparé `collect.go` à la version de `HEAD` (worktree de vérification). Le premier `git diff --stat` donnait 6 fichiers : le rapport, `collect.go`, `collect_test.go`, `hwmon.go`, `hwmon_test.go` et `hwmon.go.wip-2026-11-30`.
- **Non vérifié** : les références à `hwmon_cpu2_max_c` / `cpu2_temp` dans `zabbix-templates/` (pas de recherche possible), la compilation, les tests.

## Contrôles

| Point | Résultat |
|---|---|
| Périmètre | **OK** : seulement `zabbix-agent2-plugins/linux-telemetry/` + le rapport dans `docs/`. |
| Secrets | **OK** : aucun dans les fichiers relus. |
| Renommage inutile | **OK** : signatures `discoverLinuxTemps()`, `readSingleTemp(mode, id)` conservées, `main.go` inchangé et compatible. |
| Les 4 corrections principales | **OK** : plus de `"0"` pour un capteur absent ; `cpu2` n'est plus une copie de `cpu1` ; `acpitz` n'est plus un socket mais compte dans `hwmon_cpu_max_c` (contrat du template gardé) ; tri numérique `hwmon2` avant `hwmon10` et socket lu dans « Package id N » / `coretemp.N` / NUMA. |
| Reprise du `.wip` | **OK** : tri par nom de pilote puis par socket (ordre faible strict), `socket(i)` protégé contre l'indice négatif. |
| Compilation (lecture) | Aucune erreur vue : imports de `hwmon.go` et `collect.go` tous utilisés (`sort` bien retiré de `collect.go`, `math`/`filepath` encore utilisés), `strings.Cut` et `go 1.25` compatibles. |
| Tests (lecture) | Cohérents avec le code : j'ai suivi à la main les cas socket unique, `acpitz`, ordre inversé, index avec puces intercalées, capteur illisible, ID nettoyés, repli `device/name`, k10temp via NUMA, valeurs `61.8` et `39.8` : les attendus sont bons. |
| Décisions d'Étienne | **OK** : rien de déployé, pas de suppression ; le `.wip` n'a pas été retiré faute d'accord. |

## Défauts

| # | Gravité | Fichier:ligne | Défaut |
|---|---|---|---|
| 1 | **moyenne** | tout le paquet | Code et tests jamais compilés ni exécutés (aveu du rapport). Une erreur de compilation reste possible. |
| 2 | basse | `hwmon.go:36-40` (`labelReplacer`) | Les identifiants contenant `,` `[` `]` `'` `"` `\` changent par rapport à l'ancien format : les items déjà découverts pour ces capteurs seront orphelins. Cas rare, mais à savoir. |
| 3 | basse | `hwmon.go:310-351` | Sur une machine à plusieurs sockets dont l'ordre `hwmonN` était inversé, les ID `coretemp_N_*` changent (voulu, le rapport le dit) : l'historique de ces items ne suit pas. |
| 4 | basse | `hwmon.go.wip-2026-11-30` | Fichier mort de 497 lignes, désormais identique en substance à `hwmon.go`. À retirer par `git rm`, **seulement avec l'accord d'Étienne**. |
| 5 | basse | `hwmon.go:55` (`Read`) | Champ jamais lu : sans effet à la compilation, à retirer ou à utiliser plus tard. |
| 6 | info | `main.go:92` | L'aide de `--test` ne cite pas `linux.temps` (déjà vrai avant ; hors sujet). |

## À décider par Étienne

1. Retirer `hwmon.go.wip-2026-11-30` (suppression) : oui ou non.
2. Valeurs aberrantes (`-128000`, `0` sur un capteur non câblé) : écarter dans le plugin, ou prétraitement Zabbix ?
3. `cpu2_temp` devient « non supporté » sur un seul socket : accepter, ou ajouter une condition de dépendance dans le template ?
4. Accepter la rupture d'historique des ID (défauts 2 et 3) avant déploiement.

## À compiler et déployer (par Antigravity, après décision)

1. File Docker `cb-go` sur le Z640 : `go vet ./...` puis `go test ./...` dans `zabbix-agent2-plugins/linux-telemetry/`.
2. Si OK : `go build` (CGO désactivé), puis essai `--test linux.slow` et `--test linux.temps` sur une machine **non critique**.
3. Chercher `hwmon_cpu2_max_c` et `cpu2_temp` dans `zabbix-templates/` (non fait ici).
4. Aucun déploiement sur une machine critique (R710, NAS, R730, VM 104) sans l'accord d'Étienne et l'explication préalable du code.
