# Vérification — unité `zabbix-plugin-pcp` (campagne d'amélioration 2026-12-22)

Vérificateur : Claude (session `rv-verif-amelio-2026-12-22-zabbix-plugin-pc`, CT 100). Branche relue : `reveil/amelio-2026-12-22-zabbix-plugin-pcp`, commit `35ae9c2` (les trois commits précédents de la branche concernent `al-zabbix-plugins` / `linux-telemetry`, déjà relus et hors périmètre). Rien n'a été compilé ni exécuté ici : relecture du diff seulement.

## Verdict : **ACCEPTÉ, avec réserves**

Les corrections sont justes et bien ciblées. Le code **n'a jamais été compilé** : il ne doit être fusionné qu'après `go vet` et `go test -race` dans la file Docker/Podman (image Debian 13 avec `libpcp3-dev`). Trois défauts de gravité moyenne ou basse sont notés ci-dessous. Aucun ne bloque l'acceptation, mais le premier gagne à être corrigé avant le déploiement.

## Contrôles demandés

| Contrôle | Résultat |
|---|---|
| Périmètre | **OK** : le commit `35ae9c2` ne touche que `zabbix-agent2-plugins/` (`pcp/`, `build.sh`, `README.md`) et `docs/rapports-amelio/`. `linux-telemetry/` n'est pas modifié par ce commit. |
| Secrets | **OK** : aucun mot de passe, jeton ni clé. Les correspondances de `grep` portent uniquement sur `parseMetricToken`. |
| Renommage inutile | **OK** : la logique sans libpcp est déplacée dans `pure.go`, les noms publics restent les mêmes. Les clés JSON (`pmcd_ok`, `pmcd_error`, `fetch_ms`, `timestamp`, `metrics`, `{#PCP.*}`, `{#PMDA.*}`) sont figées par `TestFetchResponseJSONKeys` et `TestDiscoveryJSONKeys` : les templates actuels ne sont pas touchés. |
| Décisions d'Étienne | **OK** : aucune compilation sur machine critique (`build.sh` l'écrit et exige `libpcp3-dev` dans l'image de build). Les propositions risquées (taux « 0 », champ `missing`, cache de résolution) ne sont **pas** appliquées et sont présentées comme décisions. `pcp.conf` est inchangé. |
| Tests | **Présents mais non exécutés** : `pure_test.go` contient 21 tests. Je les ai relus un par un : les attendus sont corrects (élagage à 900 s exacts conservé, 1000 µs → 1,23 ms, etc.). Rien ne teste le code CGo (`pcp_cgo.go`). |
| Travail récent défait | **Non** : `pcp.fetch` / `pcp.get` / `pcp.discovery` / `pcp.pmda.list` gardent leurs clés, leurs paramètres et leur format de réponse. |

## Relecture fichier par fichier

| Fichier | Avis |
|---|---|
| `pcp/main.go` | Bon. Le mutex du plugin règle la course sur le client. La fermeture de l'ancien client à la reconfiguration est correcte. `applyRequestTimeout` rend enfin effective l'option `Timeout`. Les imports (`errors`, `strings`, `sync`) sont tous utilisés. |
| `pcp/pure.go` | Bon. Fonctions pures, sans CGo. `parseProfile` signale désormais une ligne trop longue au lieu de la tronquer. `cleanFloat` (12 chiffres significatifs) corrige l'arrondi à 6 décimales qui écrasait les petites valeurs. `formatScalar` n'utilise plus d'exposant. |
| `pcp/pcp_cgo.go` | Corrections justes : `pmids` préremplis à `PM_ID_NULL`, repli descripteur par descripteur, erreur typée `pmError`, `-EPIPE` et assimilés pris pour fatals, liste d'instances non mise en cache sur erreur, baselines élaguées, amorçage de `pcp.get`. Défauts restants plus bas. |
| `pcp/pure_test.go` | Bien construit. Voir D4. |
| `build.sh` | Bon : `GOOS`, `GOARCH` et `BIN_DIR` en variables, contrôle de `pmapi.h`, `RUN_TESTS=1`. `bash -n` OK d'après le rapport. |
| `README.md` | Exact par rapport au code. Voir D5. |

## Défauts

| # | Gravité | Fichier:ligne (branche de l'unité) | Défaut | Correction suggérée |
|---|---|---|---|---|
| D1 | **moyenne** | `pcp/pcp_cgo.go`, `Discovery`, branche `strings.HasSuffix(target, ".")` (`if err != nil { return "[]", nil }`) et fin de `lookupInDomLocked` (`n < 0` renvoie une map vide) | Le défaut corrigé en Fetch (#4 du rapport : « pmcd mort pris pour aucune métrique ») subsiste dans `pcp.discovery`. Si pmcd est mort ou redémarre pendant une découverte, la réponse est `[]` **sans erreur**. Zabbix interprète un LLD vide comme « plus aucune ressource » et lance le compte à rebours de suppression des éléments découverts (délai « conserver les ressources perdues »). | Dans `Discovery`, une erreur fatale (`isFatalErr`) doit déconnecter et relancer (comme `Fetch`), puis renvoyer une erreur. Pour `lookupInDomLocked`, renvoyer aussi l'erreur. |
| D2 | basse | `pcp/pcp_cgo.go`, `fetchOnceLocked` (`instName = fmt.Sprintf("%d", instID)`) | Si la recherche d'instances échoue pendant un redémarrage de pmcd, les instances sont nommées par leur numéro (`"3"` au lieu de `"sda"`) pour cet échantillon, et leurs baselines de taux sont créées sous la mauvaise clé. Les éléments dépendants reçoivent une valeur absente, puis un taux 0 au retour à la normale. Déjà présent avant le travail. | Si `lookupInDomLocked` échoue, abandonner l'échantillon (erreur) plutôt que de nommer par numéro. |
| D3 | basse | `pcp/main.go`, `Configure` → `applyRequestTimeout` | libpcp lit `PMCD_CONNECT_TIMEOUT` et `PMCD_REQUEST_TIMEOUT` une seule fois (valeur mise en cache au premier usage). Un rechargement de la configuration avec un autre `Timeout` ne change donc rien avant le redémarrage de l'agent. Non vérifié dans le code source de libpcp. | Le dire dans le README (« redémarrer l'agent après changement de `Timeout` ») ou le vérifier. |
| D4 | nit | `pcp/pure_test.go`, `TestCleanFloat` (`cleanFloat(0.1 + 0.2)`) | `0.1 + 0.2` est une constante Go exacte : le test passe un `0.3` exact et ne vérifie rien. | Utiliser des variables : `a, b := 0.1, 0.2; cleanFloat(a + b)`. |
| D5 | nit | `pcp/pure.go` (`dedupeRequests`), README (« never replaced by a made-up value ») | `dedupeRequests` n'est utilisée que par les tests, alors que `expandRequestsLocked` refait la même déduplication à la main. Le README affirme qu'aucune valeur inventée n'est produite, mais un taux sans baseline vaut `0` (il le précise ensuite, et c'est la décision n° 1 de l'unité). | Utiliser `dedupeRequests` dans `expandRequestsLocked`. Rapprocher les deux phrases du README. |

Autres remarques, sans action requise : `numericValue` passe par `cleanFloat` (12 chiffres) pour les entiers ≥ 9e15, ce qui perd de la précision sur de très gros compteurs 64 bits (le rapport le note déjà, point 6). `build.sh` exige `pmapi.h` même pour un build de `linux-telemetry` seul. `go.mod` annonce `go 1.25.12` : non modifié, mais l'image de build doit fournir cette version.

## Points de compilation à surveiller (non compilé)

La première compilation peut échouer sur l'un de ces points ; aucun n'est une erreur certaine.

- `C.PM_ID_NULL` utilisé en affectation (`pmids[i] = C.PM_ID_NULL`) et en comparaison avec `descs[i].pmid`. La macro est un cast `((pmID)0xffffffff)` : cgo doit la traiter comme constante entière.
- `C.apl_is_conn_errno(sts)` : fonction `static` définie dans le préambule, appelée avec un `C.int`.
- `C.pmLookupDesc` (nouveau) : vérifier la signature `pmLookupDesc(pmID, pmDesc *)`.
- `errors.As` avec le type `*pmError` et son champ `Code C.int` : un type CGo dans une structure du paquet `main` est accepté.
- Compatibilité PCP 6 (Debian 13) et PCP 7 (`PMAPI_VERSION_4`, Arch/CachyOS) : le préambule conserve les deux chemins.

## Ce qui reste à décider par Étienne

1. **Taux « 0 »** (proposition 1 de l'unité) : renvoyer `0` ou omettre la valeur quand il n'y a pas de baseline. Ça demande de relire les éléments dépendants des templates PCP (option « Si erreur : ignorer la valeur »).
2. **Champ `missing`** dans `pcp.fetch` (proposition 3) : additif, sans effet sur les templates actuels.
3. **Cache de résolution des noms et descripteurs** (proposition 2) : gain modeste, à faire après les premiers tests réels.
4. **`pcp.get` avec instance sur une métrique sans instances** (proposition 4) : strict ou tolérant.

## À compiler et à déployer

| Étape | Détail |
|---|---|
| Compiler | Dans la file Docker (Tuxedo) ou Podman (CT 100), image Debian 13 avec `golang` et `libpcp3-dev` : `RUN_TESTS=1 ./build.sh` (`go vet` + `go test -race` pour `linux-telemetry` et `pcp`). Le CT 100 et le Tuxedo n'ont pas de Go natif. |
| Test d'intégration à ajouter | `systemctl restart pmcd` pendant `zabbix-agent2-plugin-pcp --test fetch:<profil>` : la réponse doit passer à `pmcd_ok=0` puis revenir à `pmcd_ok=1` sans redémarrer le plugin. Tester aussi `--test discovery:disk.dev.read` pendant le redémarrage (D1). |
| Déployer | Seulement le binaire `zabbix-agent2-plugin-pcp` dans `/usr/local/libexec/zabbix-agent2-plugins/`, puis redémarrage de `zabbix-agent2` (quelques secondes). `pcp.conf` est inchangé. Les machines concernées sont celles qui ont déjà le plugin (poste, Tuxedo, VM 101 NAS). **Le NAS est une machine critique** : accord d'Étienne, exécution par Antigravity après la vérification finale. |
| Retour arrière | Remettre l'ancien binaire et redémarrer `zabbix-agent2`. |
| Machines critiques | Ne rien compiler dessus (règle du 2026-11-19). On copie seulement le binaire compilé ailleurs. |

## Résumé

Acceptée pour fusion dans la branche de la campagne, sous réserve que la compilation et les tests passent. D1 est recommandé avant le déploiement ; D2 à D5 peuvent attendre.
