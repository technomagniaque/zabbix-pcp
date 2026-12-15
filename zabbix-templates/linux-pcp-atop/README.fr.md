# Linux atop-style Performance par PCP et Zabbix Agent 2

Template Zabbix prêt pour la production (**7.0 / 7.4 / 8.0**) reproduisant la supervision de `pcp-atop` via le plugin Go natif `zabbix-agent2-plugin-pcp` (`0` fork/s).

## Couverture

- **Profil rapide 1 s** (`files/atop-fast.metrics`) : CPU global et par cœur (LLD), charge 1/5/15 min, mémoire & swap complets, pression PSI (`cpu`, `memory`, `io`), disques physiques/NVMe et volumes LVM/DM (IOPS, débit, `await`, `%util`, file d'attente), interfaces réseau (bps, pps, erreurs, drops, état lien), compteurs d'états de processus (`proc.nprocs`, `R/D/S/T/I/Z`), RPC/NFS client et serveur.
- **Profil lent 30 s** (`files/atop-slow.metrics`) : inventaire (`ncpu`, `ndisk`, `ninterface`), uptime, débit lien NIC, et **Top 5 consommateurs CPU / RAM** extraits par JavaScript Zabbix depuis `proc.hog.cpu` / `proc.hog.mem` (0 fork et sans créer d'items LLD par PID).

## Articulation avec `linux-workstation-pcp`

Les clés Zabbix (`pcp.atop.*`) et profils (`atop-fast` / `atop-slow`) sont distincts de `linux-workstation-pcp` (`pcp.ws.*`) : les deux templates peuvent être liés sur le même hôte sans conflit. `linux-pcp-atop` omet volontairement `pswitch`, `sysfork`, `slab`, `zswap`, `smart` et `pmcd.agent.status` déjà suivis dans `linux-workstation-pcp`.

## Validation

```bash
python3 -B tools/generate_template.py --all --check
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

Utiliser `template_linux_pcp_atop_agent2_active.yaml` (`Linux atop-style Performance by PCP and Zabbix agent 2 (active)`) pour les hôtes derrière NAT/VPN dont le port `10050/tcp` n'est pas joignable depuis le serveur Zabbix (requiert `ServerActive=` et `Hostname=` dans `zabbix_agent2.conf`).
