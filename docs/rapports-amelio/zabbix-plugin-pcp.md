# Rapport d'amélioration — plugin PCP de Zabbix Agent 2 (`zabbix-agent2-plugins/pcp/`, `build.sh`)

Branche `reveil/amelio-2026-12-22-zabbix-plugin-pcp`. Unité terminée (passage 1).
**Rien n'est compilé** : tout est « non compilé, à valider dans la file Docker/Podman » (`go vet`, `go test -race`, `go build`).

## Résumé

Relecture complète de `main.go`, `pcp_cgo.go`, `build.sh`, `pcp.conf`, du README. La logique sans libpcp (profils, paramètres, taux, JSON) a été sortie dans `pcp/pure.go` et couverte par `pcp/pure_test.go` (21 tests, aucun besoin de pmcd). Plusieurs défauts de robustesse ont été corrigés (option `Timeout` jamais appliquée, descripteurs non initialisés, pmcd mort pris pour « aucune métrique », fuite mémoire des baselines, course sur le client).

## Corrigé

| # | Gravité | Fichier:ligne (avant) | Problème | Correction |
|---|---|---|---|---|
| 1 | haute | `main.go:38` (option `Timeout`) | L'option `Timeout` était déclarée mais jamais utilisée : un pmcd figé gelait le plugin | **Refait par le coordinateur le 2026-12-22** : les variables `PMCD_*_TIMEOUT` ne suffisent pas (libpcp 6.3.8 attend 10 s par essai, mesuré). `deadline.go` borne chaque réponse à `Timeout` secondes, une seule requête à la fois |
| 2 | haute | `pcp_cgo.go:473-484` | Si `pmLookupDescs` échouait de façon non fatale, les `pmDesc` non remplis (zéros = type 32 bits, pmid 0) étaient pris pour de vraies métriques : valeurs inventées | Repli métrique par métrique (`pmLookupDesc`) ; on ne garde que les descripteurs obtenus |
| 3 | haute | `pcp_cgo.go:449` | `pmids` non initialisés : sur erreur non fatale de `pmLookupName`, un PMID 0 était pris pour valide | Préremplissage à `PM_ID_NULL` |
| 4 | haute | `pcp_cgo.go:384-388` | Si pmcd était mort pendant l'expansion d'un préfixe (`xxx.`), l'erreur était avalée : réponse `pmcd_ok=1` avec métriques vides, sans reconnexion | Erreur typée `pmError` ; une erreur fatale remonte, déconnecte et relance (Fetch) |
| 5 | moyenne | `pcp_cgo.go:262-270` | Les erreurs `-EPIPE`, `-ECONNRESET`… (libpcp renvoie `-errno` quand pmcd redémarre) n'étaient pas vues comme fatales : pas de reconnexion | `apl_is_conn_errno` (C) ajouté à `isFatalPMCDError` |
| 6 | moyenne | `pcp_cgo.go:405-431` | `pmGetInDom` en erreur (pmcd qui redémarre) : la liste vide était mise en cache 15 s, instances perdues | Pas de mise en cache sur erreur |
| 7 | moyenne | `pcp_cgo.go:182` (`prevSamples`) | Les baselines de taux des instances disparues (processus, conteneurs, disques) ne partaient jamais : fuite mémoire | `pruneSamples` (> 900 s sans mise à jour, dès 256 entrées) |
| 8 | moyenne | `pcp_cgo.go:698` (Get) | Premier `pcp.get` d'un compteur : taux `0` inventé (pas de baseline, contrairement à Fetch) | Échantillon d'amorçage + 50 ms, une fois par métrique |
| 9 | moyenne | `main.go:49-72` | `Configure` remplaçait le client sans fermer l'ancien contexte pmcd ; `ensureClient` créait potentiellement deux clients en concurrence (course) | Mutex du plugin + `Close()` de l'ancien client |
| 10 | moyenne | `pcp_cgo.go:597,589` | Arrondi à 6 décimales : une valeur < 5e-7 devenait 0 | `cleanFloat` : 12 chiffres significatifs |
| 11 | basse | `pcp_cgo.go:769` | `%g` donnait `1e+06` à Zabbix (refusé par les items « numérique non signé ») | `formatScalar` sans exposant (`FormatFloat 'f'`) |
| 12 | basse | `pcp_cgo.go:684,693` | `json.Marshal` en erreur ignoré : réponse vide | `marshalFetchResponse` : repli en JSON d'erreur valide |
| 13 | basse | `pcp_cgo.go:304` | Cache de profil sur la seule mtime | mtime **et** taille ; ligne trop longue = erreur (plus de troncature silencieuse) |
| 14 | basse | `pcp_cgo.go:14-17` | Fonctions C `static` inutilisées (`pmid_at`, `pmid_set`, `desc_at`) et champ `HasVal` mort | Supprimés |
| 15 | basse | `build.sh` | `GOARCH`/`GOOS` codés en dur, mention du Z640 (absent), pas de contrôle de `libpcp-dev`, pas de tests | Variables `GOOS`/`GOARCH`/`BIN_DIR`, contrôle de `pmapi.h`, `RUN_TESTS=1` (vet + test -race) |
| 16 | basse | README | Aucune doc des options, de la reconnexion, des valeurs absentes | Section « PCP plugin: behaviour and configuration » (anglais), build sans poste de production |

## Optimisé

- Rien de risqué sans compilation. Piste notée plus bas : mettre en cache la résolution des noms/descripteurs.

## Proposé, non appliqué (décisions pour Étienne)

1. **Taux « 0 » inventé** : premier échantillon d'une nouvelle instance, pas de temps nul, remise à zéro d'un compteur donnent `0`. Plus strict : omettre la valeur. Risque : les éléments dépendants des templates passent « non pris en charge » s'ils n'ont pas « Si erreur : ignorer la valeur ». À décider avec une relecture des templates PCP.
2. **Cache de résolution** (`pmLookupName` + `pmLookupDescs` à chaque appel, soit 2 allers-retours par seconde et par élément) : à cacher par spécification, invalidé à la déconnexion et sur `PMCD_ADD_AGENT/DROP_AGENT/NAMES_CHANGE`. Gain modeste (socket Unix) ; à faire après les premiers tests.
3. **Champ `missing` dans `pcp.fetch`** (liste des métriques absentes du PMNS) pour diagnostiquer un profil trompeur ; additif, sans effet sur les templates actuels.
4. **`pcp.get` avec instance sur une métrique sans instances** renvoie la valeur sans erreur ; à rendre strict si les templates le permettent.
5. **`pmLoadDerivedConfig`** : le code de retour est ignoré (une erreur de syntaxe dans un fichier dérivé reste silencieuse). À remonter dans `pmcd_error`.
6. Valeurs 64 bits > 2^53 passent par un `double` (perte de précision) ; sans effet pour les compteurs usuels.

## À déployer

| Machine | Fichiers | Coupure | Retour arrière |
|---|---|---|---|
| Toute machine avec `pcp.conf` (ex. Z640/etituxedo, VM 101 NAS) | Binaire `zabbix-agent2-plugin-pcp` recompilé dans la file Docker, dans `/usr/local/libexec/zabbix-agent2-plugins/` ; `pcp.conf` inchangé | Redémarrage de `zabbix-agent2` (quelques secondes, NAS et pve1 = machines critiques : accord d'Étienne) | Remettre le binaire précédent et redémarrer l'agent |

Rien n'a été déployé. `pcp.conf` n'a pas changé (l'option `Timeout=5` y est déjà et devient enfin effective).

## Tests

| Test | Résultat |
|---|---|
| `bash -n zabbix-agent2-plugins/build.sh` | OK |
| `pcp/pure_test.go` (21 tests : jetons, profils, paramètres, taux, nettoyage des flottants, JSON, LLD, timeouts) | **écrit, non exécuté** (pas de compilation ici) |
| `go vet`, `go test -race`, `go build` | **à faire par le coordinateur dans Podman** (`libpcp3-dev` requis : le paquet `main` est CGo) |

Attentes arithmétiques vérifiées à la main (0,1+0,2 → 0,3 ; débit 250 ; élagage à 900 s exacts conservé).

## Non vérifié

- Compilation du code C/Go (`apl_is_conn_errno`, `pmLookupDesc`, `pmError`, `C.PM_ID_NULL` dans une boucle, `errors.As`).
- Comportement réel au redémarrage de pmcd (test d'intégration à faire : `systemctl restart pmcd` pendant `--test fetch:...`).
- `pcp.conf` et `arch/` (PKGBUILD) non relus en profondeur ; non modifiés.
- Dossier `linux-telemetry/` hors périmètre.


## Compléments du coordinateur (2026-12-22)

- Compilé dans Podman (`golang:1.25-trixie`, `libpcp3-dev` 6.3.8) : `go vet`, `gofmt`, `go test -race` OK.
- Essai contre un vrai `pmcd` 6.3.8 en conteneur, ancienne version puis nouvelle : en marche, valeurs et découverte identiques ; **figé (SIGSTOP) : plus de 25 s avant, 5,0 s et `pmcd_ok=0` maintenant** ; reparti et arrêté : OK.
- Régression corrigée : les métriques en simple précision sortaient en `4.86000013351` au lieu de `4.86`.
- Reste à faire : essai comme plugin chargé par un vrai `zabbix_agent2`, avec redémarrage de `pmcd` en cours de route.
- D1 et D2 du verdict corrigés : une erreur de `pmGetInDom` pendant une découverte donne une erreur, jamais une liste vide (Zabbix aurait retiré les éléments découverts) ; pendant un redémarrage de `pmcd`, une instance sans nom n'est plus envoyée sous son numéro. D3 (README) et D4 (test) aussi. Le cas « pmcd meurt au milieu d'une découverte » n'est pas reproduit en essai réel.
