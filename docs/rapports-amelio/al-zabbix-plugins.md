# Rapport d'amélioration — al-zabbix-plugins (linux-telemetry)

Fil `amelio-2026-12-21-al-zabbix-plugins`, branche `reveil/amelio-2026-12-21-al-zabbix-plugins`, 2026-12-21.

## Résumé

Les quatre points connus de `linux-telemetry` sont corrigés dans le code. Le travail non relu du 2026-11-30 (`hwmon.go.wip-2026-11-30`) a été relu en entier et repris dans `hwmon.go`, avec un bogue de tri corrigé. **Rien n'est compilé ni exécuté** : cette session n'avait ni `go`, ni `Bash` (refusé en mode « don't ask »), donc ni `git status`, ni `py_compile`, ni `bash -n`. Tout le code et les tests Go sont marqués **non compilé, à valider dans la file Docker**.

## Corrigé

| # | Gravité | Fichier:ligne | Problème | Correction |
|---|---|---|---|---|
| 1 | haute | `collect.go` (ancien `readSingleTemp`) | Un capteur CPU absent renvoyait `"0"` : Zabbix enregistrait 0 °C comme une vraie mesure. | `readSingleTempAt` renvoie une erreur (item non supporté) via `readCPUSocketTemp` (`hwmon.go`). |
| 2 | haute | `collect.go` (ancien `readHwmonAll`) | Avec un seul socket, `cpu2` copiait `cpu1`. | `summarize().socket(1)` renvoie `nil` ; `hwmon_cpu2_max_c` est omis du JSON et `cpu2_temp` donne une erreur. |
| 3 | moyenne | `collect.go` (ancien `readHwmonAll`) | `acpitz` (zone thermique de la carte mère) comptait comme un socket. | `acpitz` n'est plus dans `cpuSocketDrivers` ; il reste dans `cpuMaxDrivers`, donc `hwmon_cpu_max_c` ne change pas. |
| 4 | haute | `collect.go` (ancien `readHwmonAll`) et `discoverLinuxTemps` | L'ordre `hwmonN` et un tri lexical (`hwmon10` avant `hwmon2`) tenaient lieu d'ordre des sockets ; la découverte et la lecture numérotaient différemment. | Socket lu dans « Package id N » (ou « Physical id N »), sinon dans `coretemp.N` ; AMD via numa_node → `physical_package_id`. Tri numérique, scanner unique pour la découverte et les lectures. |
| 5 | moyenne | `collect.go` | Valeurs illisibles ou capteurs absents ignorés sans trace. | `readTempByID` renvoie l'erreur de lecture ; la découverte omet les entrées illisibles. |
| 6 | moyenne | `collect.go` | Identifiants de capteur avec `,` `[` `]` `'` : ils cassent la clé d'item et le JSONPath `$.temps['id']`. | `labelReplacer` et `nameReplacer` les remplacent ; deux libellés identiques sont départagés par `tempN`. |
| 7 | moyenne | `hwmon.go` (reprise du `.wip`) | Le comparateur de tri des index par pilote n'était pas un ordre faible strict : il ne comparait que les puces de même nom, donc il n'était pas transitif quand d'autres puces s'intercalent. Les index `coretemp_N` pouvaient être faux. | Tri d'abord par nom de pilote, puis par socket. |
| 8 | basse | `hwmon.go` | `socket(i)` sans contrôle d'indice négatif. | `i >= 0` ajouté. |
| 9 | basse | `hwmon.go` | Commentaire de `defaultSysRoot` décrit un nom différent. | Commentaire corrigé. |
| 10 | basse | `collect.go` | Import `sort` inutile après le déplacement. | Retiré. |

Fichiers modifiés ou créés (tous sous `zabbix-agent2-plugins/linux-telemetry/` sauf ce rapport) :
- `hwmon.go` (nouveau, repris du `.wip`)
- `collect.go` (modifié)
- `collect_test.go` (réécrit : l'ancien test appelait `readHwmonAll`, supprimée)
- `hwmon_test.go` (nouveau)

## Reprise du `.wip`

Le `.wip` est relu en entier (498 lignes). Tout son contenu est repris dans `hwmon.go`, sauf deux corrections (lignes 7 et 9 ci-dessus). Rien n'est écarté. **Le fichier `hwmon.go.wip-2026-11-30` n'est pas retiré** : sans `Bash`, je ne peux pas faire `git rm`, et la règle d'Étienne interdit toute suppression sans accord. À faire par la session coordinatrice : `git rm zabbix-agent2-plugins/linux-telemetry/hwmon.go.wip-2026-11-30` (récupérable dans l'historique Git).

## Optimisé

- Un seul parcours de `/sys/class/hwmon` pour la découverte et les lectures (avant : `readHwmonAll` relu pour chaque item `cpu1_temp` / `cpu2_temp` / `temp`).
- `readTempByID` ne lit que les puces dont le nom préfixe l'identifiant ; `readCPUSocketTemp` ne lit que les pilotes CPU.

## Proposé, non appliqué (décisions pour Étienne)

1. Valeurs aberrantes (par exemple `-128000` ou `0` sur un capteur non câblé) : les écarter ou les laisser à Zabbix (prétraitement) ?
2. Les identifiants `coretemp_N_*` peuvent changer sur une machine à plusieurs sockets dont l'ordre `hwmonN` était inversé. Les historiques Zabbix de ces items ne suivront pas ; à valider avant déploiement.
3. Les items `cpu2_temp` passent en « non supporté » sur les machines à un seul socket (voulu, au lieu d'une copie de CPU 1). Faut-il une condition de dépendance dans le template ?

## À déployer

Rien tant que ce n'est pas compilé. Ordre : file Docker `cb-go` (`go vet`, `go test ./...`), puis une machine non critique avec `--test linux.slow` / `--test linux.temps`, puis déploiement par Étienne après explication (machines critiques : rien sans son accord).

## Tests

- Écrits : `hwmon_test.go` (arborescence sysfs factice : capteur absent → erreur ; socket unique → `cpu2` en erreur ; `acpitz` hors sockets mais dans le max CPU ; ordre selon « Package id » ; ordre selon `coretemp.N` sans libellés ; index stable avec des puces intercalées ; ordre numérique `hwmon2` avant `hwmon10` ; capteur illisible ; identifiants nettoyés et uniques ; nom de repli `device/name` ; k10temp via NUMA) et `collect_test.go` (adapté).
- Exécutés : **aucun**.

## Non vérifié

- Compilation Go (en particulier les types, `strings.Cut`, les imports de `collect.go` après suppression de `sort`).
- Les tests ci-dessus.
- Les références au nom `hwmon_cpu2_max_c` ou aux items `cpu2_temp` dans les templates (`zabbix-templates/`) : je n'ai pas pu chercher dans le dépôt (pas de `grep`).
- `git status` / `git diff` : non lancés.
