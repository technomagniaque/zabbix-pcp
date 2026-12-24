# Contrat JSON v1 — `/run/nut-ipmi-web/energie.json`

Ce fichier décrit le contrat de données lu nativement par le template Zabbix **`NUT Energy and Cost by Zabbix agent`** (`vfs.file.contents` + `vfs.file.time`).

## Producteur
Écrit atomiquement en tmpfs (`/run/nut-ipmi-web/energie.json`, permissions `0644`) par `energie.py` (`vms/106-nut/`) à chaque relevé (~1 s).

## Schéma v1 (champs consommés par Zabbix)
- `ok` (`bool`) : `true` si la puissance onduleur est disponible, `false` sinon.
- `total_w`, `sortie_w`, `serveur_w`, `autres_w`, `total_u95_w`, `onduleur_brute_w` (`float`, W)
- `calibration.calibre` (`bool`), `calibration.points` (`int`), `calibration.facteur_echelle` (`float`)
- `compteurs.trous_s` (`int`, s), `compteurs.puissance_moyenne_jour_w`, `compteurs.puissance_moyenne_mois_w` (`float`, W), `compteurs.projection_mois_kwh` (`float`, kWh)
- `compteurs.kwh.{total_jour, total_mois, total_cumul, serveur_jour, autres_jour}` (`float`, kWh)
- `cout.{jour_tranche1, jour_tranche2, mois_tranche1, mois_tranche2, projection_mois_tranche1, projection_mois_tranche2}` (`float`, devise configurée)

### Valeurs absentes (`null`)
`serveur_w` et `autres_w` valent `null` quand la puissance du serveur de référence n'est pas lisible, et `compteurs.puissance_moyenne_jour_w`
pendant la première minute après minuit. Zabbix écarte alors la valeur et garde la dernière connue. Les autres champs ne valent jamais `null` ;
quand `ok` est `false`, ils sont absents.

## Garantie de fraîcheur
Si le fichier n'est plus modifié depuis plus de `{$NUT.ENERGY.STALE.MAX}` s (défaut `30` s), Zabbix lève une alerte via `vfs.file.time[...,modify]` plutôt que d'afficher des chiffres figés.
