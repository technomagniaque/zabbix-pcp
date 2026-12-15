# zabbix-pcp

[English](#english) | [Français](#français)

---

## Français

Code Zabbix et Performance Co-Pilot (PCP) maintenu pour le lab ([`technomagniaque/apart-lab`](https://github.com/technomagniaque/apart-lab)) et extrait avec son historique Git le 2026-12-15 (monté en sous-module dans `apart-lab/zabbix-pcp`). Les scripts de déploiement, d'import et la documentation système restent dans `apart-lab`.

### Contenu

| Dossier | Contenu |
|---|---|
| `zabbix-templates/` | 20 dossiers de templates Zabbix publiables (format `7.0`, importables `7.0` / `7.4` / `8.0`, dont 5 variantes `(active)`), `bin-php/` (`php-cli` en conteneur), `legacy/` et `upstream-patches/` — voir [`zabbix-templates/README.md`](zabbix-templates/README.md) |
| `zabbix-agent2-plugins/` | Plugins externes Go natifs pour Zabbix Agent 2 (`linux-telemetry/`, `pcp/`) et empaquetage Arch (`arch/`) — voir [`zabbix-agent2-plugins/README.md`](zabbix-agent2-plugins/README.md) |
| `pcp-pmdas/` | PMDA Python PCP `nvidiasmi` (`pcp-pmdas/nvidiasmi/`) — voir [`pcp-pmdas/nvidiasmi/README.md`](pcp-pmdas/nvidiasmi/README.md) |
| `paquets-debian/` | Paquet Debian `pcp-atop` (`paquets-debian/pcp-atop/` et `pcp-atop_1.0_all.deb`) — voir [`paquets-debian/pcp-atop/README.md`](paquets-debian/pcp-atop/README.md) |

### Lancer les contrôles

Depuis la racine de `zabbix-pcp/` :

```bash
# Templates Zabbix : contrôles statiques seuls (générateur, validateur, grep anti-fuites)
bash zabbix-templates/<template>/tools/run_checks.sh --static-only

# Templates Zabbix : validation complète avec import PHP Zabbix 7.0 / 7.4 / 8.0 en conteneur
PATH="$(pwd)/zabbix-templates/bin-php:$PATH" bash zabbix-templates/<template>/tools/run_checks.sh

# Plugins Go Zabbix Agent 2 (tests unitaires + compilation)
go -C zabbix-agent2-plugins/linux-telemetry test -v ./...
bash zabbix-agent2-plugins/build.sh

# Paquets Arch Linux des plugins (en conteneur)
bash zabbix-agent2-plugins/arch/build-arch-packages.sh

# PMDA Python nvidiasmi (tests unitaires)
python3 -B pcp-pmdas/nvidiasmi/test_nvidiasmi.py

# Paquet Debian pcp-atop (construction + lintian + test en conteneur)
bash paquets-debian/pcp-atop/construire-et-tester.sh
```

---

## English

Zabbix and Performance Co-Pilot (PCP) codebase extracted with full Git history from [`technomagniaque/apart-lab`](https://github.com/technomagniaque/apart-lab) on 2026-12-15 (mounted as a submodule at `apart-lab/zabbix-pcp`). Deployment scripts, Zabbix setup helpers, and system documentation remain in `apart-lab`.

### Contents

| Directory | Contents |
|---|---|
| `zabbix-templates/` | 20 publishable Zabbix template directories (`7.0` export format, compatible with `7.0` / `7.4` / `8.0`, including 5 `(active)` variants), containerized `bin-php/`, `legacy/`, and `upstream-patches/` — see [`zabbix-templates/README.md`](zabbix-templates/README.md) |
| `zabbix-agent2-plugins/` | Native Go external plugins for Zabbix Agent 2 (`linux-telemetry/`, `pcp/`) and Arch Linux packaging (`arch/`) — see [`zabbix-agent2-plugins/README.md`](zabbix-agent2-plugins/README.md) |
| `pcp-pmdas/` | Python PCP PMDA `nvidiasmi` (`pcp-pmdas/nvidiasmi/`) — see [`pcp-pmdas/nvidiasmi/README.md`](pcp-pmdas/nvidiasmi/README.md) |
| `paquets-debian/` | Debian `pcp-atop` wrapper package (`paquets-debian/pcp-atop/` and `pcp-atop_1.0_all.deb`) — see [`paquets-debian/pcp-atop/README.md`](paquets-debian/pcp-atop/README.md) |

### Running checks

From the root of `zabbix-pcp/`:

```bash
# Zabbix templates: static checks only (generator --check, validator, lab-leak grep)
bash zabbix-templates/<template>/tools/run_checks.sh --static-only

# Zabbix templates: full checks including containerized PHP import validation (7.0 / 7.4 / 8.0)
PATH="$(pwd)/zabbix-templates/bin-php:$PATH" bash zabbix-templates/<template>/tools/run_checks.sh

# Go Zabbix Agent 2 plugins (unit tests + build)
go -C zabbix-agent2-plugins/linux-telemetry test -v ./...
bash zabbix-agent2-plugins/build.sh

# Arch Linux plugin packages (containerized build)
bash zabbix-agent2-plugins/arch/build-arch-packages.sh

# Python nvidiasmi PMDA (unit tests)
python3 -B pcp-pmdas/nvidiasmi/test_nvidiasmi.py

# Debian pcp-atop package (containerized build + lintian + smoke test)
bash paquets-debian/pcp-atop/construire-et-tester.sh
```

## Licence / License

MIT — © 2026 `technomagniaque` ([`LICENSE`](LICENSE)).
