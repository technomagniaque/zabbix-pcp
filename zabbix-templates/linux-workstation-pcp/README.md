# Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2

Production-ready Zabbix template (**7.0 / 7.4 / 8.0**) for monitoring Linux workstations via Performance Co-Pilot (PCP) using the native Go Zabbix Agent 2 external plugin (`zabbix-agent2-plugin-pcp`).

## Key Features

- **Persistent libpcp collector (`0` forks/s)**: connects directly to `pmcd` over the local Unix socket (`local:`) and executes single atomic `pmFetchHighRes()` polls.
- **1s fast profile** (`pcp.fetch[workstation-fast]`): scheduler runnable/blocked/pswitch/sysfork, dirty/writeback memory, TCP listen drops/overflows and states, per-NUMA CPU user/sys, and **on-demand NFSv4/RDMA client mount discovery** (empty with 0 errors when no NFS shares are mounted).
- **30s slow profile** (`pcp.fetch[workstation-slow]`): kernel slab/pagetables/anon/shmem/corrupthardware (DISASTER trigger), OOM kills (HIGH trigger), kswapd scan/steal & allocstall, VFS inodes/dentries, Zswap usage, SATA/SAS SMART attributes, and **active PCP PMDA discovery** (`pcp.pmda.list`).
- **3-tier retention defaults**: `60d` history (`{$PCPWS.HISTORY.FAST}`, `{$PCPWS.HISTORY.SLOW}`) and `1095d` trends (`{$PCPWS.TRENDS}`).

## Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$PCPWS.FAST.INTERVAL}` | `1s` | Polling interval for fast PCP workstation metrics |
| `{$PCPWS.SLOW.INTERVAL}` | `30s` | Polling interval for slow PCP workstation metrics |
| `{$PCPWS.LLD.INTERVAL}` | `1m` | Low-level discovery interval |
| `{$PCPWS.LLD.LIFETIME}` | `7d` | Retention period for lost discovered resources |
| `{$PCPWS.HISTORY.FAST}` | `60d` | History retention for fast (1s) metrics |
| `{$PCPWS.HISTORY.SLOW}` | `60d` | History retention for slow (30s) metrics |
| `{$PCPWS.TRENDS}` | `1095d` | Trends retention period (3 years) |

## Deployment

1. Install `zabbix-agent2-plugin-pcp` (`/usr/local/libexec/zabbix-agent2-plugins/zabbix-agent2-plugin-pcp`, `0755`) and `pcp.conf` in `/etc/zabbix/zabbix_agent2.d/plugins.d/`.
2. Install `files/workstation-fast.metrics` and `files/workstation-slow.metrics` into `/etc/zabbix/pcp-profiles/`.
3. Restart `zabbix-agent2` and import `template_linux_workstation_pcp_agent2.yaml` (passive checks) or `template_linux_workstation_pcp_agent2_active.yaml` (active checks, for hosts behind NAT/VPN where port `10050/tcp` is unreachable from Zabbix server; requires `ServerActive=` and `Hostname=` in `zabbix_agent2.conf`).

## Validation

```bash
python3 -B tools/generate_template.py --all --check
bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"
```

## Zabbix Template Guidelines Compliance

| Criterion | Status |
| --- | --- |
| Export version & multi-version import (`7.0`, `7.4`, `8.0`) | Compliant (`version: '7.0'`, `vendor: technomagniaque`) |
| Valid unique UUIDv4 identifiers | Verified by `tools/validate_template.py` |
| Descriptions on template, items, prototypes, LLDs, triggers, macros | Compliant |
| `component`, `collector`, and `scope` tags + trigger `opdata` | Compliant |
| Macros complete and unused-free | Verified by `tools/validate_template.py` |
