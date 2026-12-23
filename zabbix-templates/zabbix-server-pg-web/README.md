# Zabbix Server PostgreSQL and Web by Zabbix agent

Production Zabbix template (export `7.0`, compatible with Zabbix **7.0**, **7.4** and **8.0**) for monitoring PostgreSQL, TimescaleDB, configured TCP port groups and systemd services on a Zabbix Server host without spawning subprocesses every second.

## Highlights

- **Zero forks per second**: the companion daemon `files/zabbix-server-extra-exporter` keeps a single persistent PostgreSQL connection (Unix socket or TCP), reads `/proc/net/tcp*` in pure Python every `1s`, and polls database size, TimescaleDB chunks and systemd units (single `systemctl is-active` call) every `30s`.
- **SELinux-safe**: writes atomically to `/run/zabbix/zabbix-server-extra.json` (`0644`), read natively by Zabbix agent / agent 2 via `vfs.file.contents` and `vfs.file.time` (no `UserParameter` required).
- **Generic & LLD-driven**: systemd units (`SERVICES`) and TCP port groups (`TCP_PORTS`) are configured in `/etc/zabbix-server-extra-exporter.conf` and discovered automatically by LLD. Append `!` to a unit name (e.g. `postgresql!,nginx!,php-fpm!`) to elevate its down trigger to `HIGH` severity via LLD override (`REGEXP`).
- **Visible degraded states**: collector freshness (`vfs.file.time`), loop sequence stall (`zbxpg.exporter.seq`), and PostgreSQL query health (`zbxpg.pg.ok` / `zbxpg.pg.error`) have dedicated triggers; dependent counters discard cleanly on DB outage instead of flooding unsupported items.
- **Macro-controlled retention**: fast/slow history retention (`{$ZBXPG.HISTORY.FAST}=60d`, `{$ZBXPG.HISTORY.SLOW}=60d`) and trends (`{$ZBXPG.TRENDS}=1095d`) are configurable via template macros.

## Quick start

```bash
sudo SERVICES="postgresql!,nginx!,php-fpm!" TCP_PORTS="http:80+443" bash files/install.sh
```

Then import `template_zabbix_server_pg_web_zabbix_agent.yaml` in Zabbix (*Data collection -> Templates -> Import*) and link it to the host.

## Key Macros

| Macro | Default | Description |
| --- | --- | --- |
| `{$ZBXPG.EXPORTER.FILE}` | `/run/zabbix/zabbix-server-extra.json` | Exporter atomic JSON output path |
| `{$ZBXPG.INTERVAL.FAST}` | `1s` | Fast polling interval (PG counters, TCP sockets) |
| `{$ZBXPG.INTERVAL.SLOW}` | `30s` | File mtime check interval |
| `{$ZBXPG.HISTORY.FAST}` | `60d` | History retention for fast (1s) items |
| `{$ZBXPG.HISTORY.SLOW}` | `60d` | History retention for slow (30s) items |
| `{$ZBXPG.TRENDS}` | `1095d` | Trends retention period |
| `{$ZBXPG.FILE.MAX_AGE}` | `15` | Max JSON file age (s) before stale alert |
| `{$ZBXPG.NODATA.TIME}` | `30s` | No-data / sequence-stall trigger window |
| `{$ZBXPG.PG.CONNS.MAX.WARN}` | `80` | Warning threshold for total PG connections |
| `{$ZBXPG.PG.CACHE_HIT.MIN.WARN}` | `90` | Warning threshold (%) for buffer cache hit ratio |

## Validation

```bash
bash tools/run_checks.sh
```

## Additional macros

Template macros not documented elsewhere in this file:

| Macro | Default | Description |
| --- | --- | --- |
| `{$ZBXPG.HEARTBEAT}` | `1m` | Discard-unchanged heartbeat for slow or low-churn items. |
| `{$ZBXPG.LLD.HEARTBEAT}` | `1h` | Discard-unchanged heartbeat for discovery rules. |
| `{$ZBXPG.SVC.FILTER.MATCHES}` | `.*` | Regex of systemd service names to include in discovery. |
| `{$ZBXPG.SVC.FILTER.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Regex of systemd service names to exclude from discovery. |
| `{$ZBXPG.TCP.FILTER.MATCHES}` | `.*` | Regex of TCP port group labels to include in discovery. |
| `{$ZBXPG.TCP.FILTER.NOT_MATCHES}` | `CHANGE_IF_NEEDED` | Regex of TCP port group labels to exclude from discovery. |

## License

MIT — see [`LICENSE`](LICENSE).
