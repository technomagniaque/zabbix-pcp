# pcp-atop — commandes `atop` et `pcp-atop` sur Debian 13

Debian 13 livre `pcp-atop` dans le paquet officiel `pcp` (6.3.8), mais seulement dans `/usr/lib/pcp/bin` :
seul `pcp atop` fonctionne. Ce paquet (`Architecture: all`, rien de compilé) ajoute dans `/usr/bin` les
commandes `atop`, `atopsar`, `pcp-atop` et `pcp-atopsar`, et les pages `atop(1)` et `atopsar(1)`, toutes en
liens vers la version PCP de Debian.

- **Ne change pas PCP** (règle d'Étienne, 2026-12-14) : dépend de `pcp (>= 6.3)` de Debian, ne remplace rien.
- `Conflicts: atop` : le paquet `atop` d'origine fournit les mêmes noms.
- Aucun script d'installation. Retrait : `apt remove pcp-atop` (PCP reste).

## Installer (toute Debian 13)

```bash
sudo apt install ./pcp-atop_1.0_all.deb   # tire aussi pcp depuis Debian si absent
atop            # vue interactive (pmcd doit tourner : systemctl status pmcd)
atopsar 1 5     # rapport texte
```

## Construire et tester

`./construire-et-tester.sh` : construit dans un conteneur `debian:trixie` jetable (Podman ou Docker),
`lintian --fail-on error,warning`, puis installe le paquet dans un second conteneur propre et lance
`atop` et `atopsar`. Le `.deb` sort dans `../`.
