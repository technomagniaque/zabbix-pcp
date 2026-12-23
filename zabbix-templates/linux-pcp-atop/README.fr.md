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

## Macros

Liste complète des macros du template (valeur par défaut, description en anglais telle que dans l'export). Toutes sont surchargeables par hôte ou par modèle.

| Macro | Défaut | Description |
| --- | --- | --- |
| `{$ATOP.CPU.WARN}` | `90` | Warning threshold (%) for total CPU utilization over 3m. |
| `{$ATOP.DISK.AWAIT.WARN}` | `40` | Warning threshold (ms) for disk average await latency over 3m. |
| `{$ATOP.DISK.FILTER.MATCHES}` | `.*` | Regex of physical block devices to discover. |
| `{$ATOP.DISK.FILTER.NOT_MATCHES}` | `^(loop\|ram\|zram\|sr)[0-9]*$` | Regex of pseudo block devices to exclude. |
| `{$ATOP.DISK.UTIL.WARN}` | `90` | Warning threshold (%) for disk busy utilization over 3m. |
| `{$ATOP.FAST.INTERVAL}` | `1s` | Polling interval for fast atop-style telemetry. |
| `{$ATOP.HISTORY.FAST}` | `60d` | History retention for fast (1s) metrics. |
| `{$ATOP.HISTORY.SLOW}` | `60d` | History retention for slow (30s) metrics. |
| `{$ATOP.IOWAIT.WARN}` | `25` | Warning threshold (%) for CPU I/O wait over 3m. |
| `{$ATOP.LLD.HEARTBEAT}` | `1h` | Discard-unchanged heartbeat for static hardware inventory. |
| `{$ATOP.LLD.INTERVAL}` | `1m` | Low-level discovery interval for CPUs, disks, NICs, and mounts. |
| `{$ATOP.LLD.LIFETIME}` | `7d` | Retention period for lost discovered resources. |
| `{$ATOP.LOAD.PER_CPU.WARN}` | `1.5` | Warning load1 / logical CPU multiplier over 5m. |
| `{$ATOP.MEM.AVAIL.PCT.CRIT}` | `10` | Critical threshold (%) for minimum available physical memory. |
| `{$ATOP.NET.DROPS.WARN}` | `10` | Warning threshold (pkt/s) for NIC RX/TX drops. |
| `{$ATOP.NET.FILTER.MATCHES}` | `.*` | Regex of network interfaces to discover. |
| `{$ATOP.NET.FILTER.NOT_MATCHES}` | `^lo$` | Regex of network interfaces to exclude. |
| `{$ATOP.PROC.BLOCKED.WARN}` | `8` | Warning threshold for uninterruptible D-state processes. |
| `{$ATOP.PROC.ZOMBIE.WARN}` | `20` | Info threshold for zombie (defunct) processes. |
| `{$ATOP.PSI.CPU.WARN}` | `25` | Warning threshold (%) for PSI cpu.some.avg10. |
| `{$ATOP.PSI.IO.CRIT}` | `25` | Critical threshold (%) for PSI io.full.avg10. |
| `{$ATOP.PSI.MEM.CRIT}` | `10` | Critical threshold (%) for PSI memory.full.avg10. |
| `{$ATOP.SLOW.INTERVAL}` | `30s` | Polling interval for slow inventory and top consumers. |
| `{$ATOP.SWAP.OUT.WARN}` | `50` | Warning threshold (pages/s) for swap page-out activity. |
| `{$ATOP.TRENDS}` | `1095d` | Trends retention period (3 years). |

