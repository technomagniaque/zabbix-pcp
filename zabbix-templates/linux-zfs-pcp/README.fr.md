# Linux ZFS and Storage PCP Telemetry by Zabbix agent 2

Template Zabbix (**7.0 / 7.4 / 8.0**) pour superviser un serveur de stockage Linux ZFS via Performance Co-Pilot (PCP) et le plugin externe natif Go générique `zabbix-agent2-plugin-pcp`.

## Points clés

- **Zéro Python `pcp2zabbix`, zéro Zabbix Trapper, zéro fichier dérivé custom** : connexion persistante à `pmcd` par socket Unix (`local:`) via `libpcp.so.3`, un seul appel atomique `pmFetchHighRes()` par collecte (`0` fork/s, ~5 Mo de RAM).
- **Universel pour tout PMDA présent et futur** : `zabbix-agent2-plugin-pcp` lit n'importe quel PMDA (`zfs`, `smart`, `linux`, `zswap`, `infiniband`, `lmsensors`, `openmetrics`, PMDA tiers) par fichiers profil (`/etc/zabbix/pcp-profiles/*.metrics`) ou préfixe PMNS (`pcp.fetch[prefix.]`) sans jamais recompiler.
- **Découverte automatique (LLD)** : nœuds NUMA, pools ZFS, disques SMART SATA/SAS et **tous les PMDA actifs** (`pcp.pmda.list`).
- **Rétention par défaut** : historique `60d` (`{$PCPZFS.HISTORY.FAST}` / `{$PCPZFS.HISTORY.SLOW}`) et tendances `1095d` (`{$PCPZFS.TRENDS}`).

## Déploiement

1. Compiler `zabbix-agent2-plugin-pcp` sur un poste de build (aucun compilateur sur le serveur cible).
2. Copier sur le serveur cible :
   - `/usr/local/libexec/zabbix-agent2-plugins/zabbix-agent2-plugin-pcp` (`0755`)
   - `/etc/zabbix/zabbix_agent2.d/plugins.d/pcp.conf`
   - `files/zfs-fast.metrics` et `files/zfs-slow.metrics` dans `/etc/zabbix/pcp-profiles/`
3. Redémarrer `zabbix-agent2`, importer `template_linux_zfs_pcp_agent2.yaml` et l'associer à l'hôte.
