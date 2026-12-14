# Paquets Arch Linux pour les plugins Zabbix Agent 2 (`apart-lab`)

## Contenu

- `zabbix-agent2-plugin-pcp/PKGBUILD` : compile `zabbix-agent2-plugin-pcp` (Go + CGo lié à `libpcp.so`), installe le binaire dans `/usr/lib/zabbix-agent2-plugins/`, la configuration `/etc/zabbix/zabbix_agent2.d/plugins.d/pcp.conf` et tous les profils `/etc/zabbix/pcp-profiles/*.metrics` (`workstation-*`, `zfs-*`, `nvidiasmi-*`, `atop-*`, `docker-*`).
- `zabbix-agent2-plugin-linux-telemetry/PKGBUILD` : compile `zabbix-agent2-plugin-linux-telemetry` (Go statique `CGO_ENABLED=0`), lance `go test ./...` dans `check()`, installe le binaire et `/etc/zabbix/zabbix_agent2.d/plugins.d/linux-telemetry.conf`.
- `Containerfile` : image Arch Linux dédiée à `makepkg` (comme aucune image Arch n'existe dans `claude-builds/images/`).
- `build-arch-packages.sh` : construit l'image `apart-lab-arch-makepkg` et compile les deux paquets `.pkg.tar.zst` dans `dist/` en montant le dépôt en lecture seule (`/src:ro`).

## Utilisation (par Claude / opérateur, jamais en `root`)

```bash
bash zabbix-agent2-plugins/arch/build-arch-packages.sh
```
