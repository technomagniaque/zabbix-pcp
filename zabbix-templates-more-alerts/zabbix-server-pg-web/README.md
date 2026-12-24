# Zabbix Server PostgreSQL and Web by Zabbix agent, extended alerts

Zabbix template (export `7.0`) for the host of a Zabbix server, that tells you when Zabbix, its PostgreSQL / TimescaleDB database, its disk,
its web interface or its backups go wrong, if possible **before** monitoring stops. It is the
[standard template](../../zabbix-templates/zabbix-server-pg-web/) with the same items and keys and **44 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Read this first: Zabbix cannot report its own death

A Zabbix server that is stopped evaluates nothing and sends nothing. The same is true when its database is stopped. This template helps in
three ways, and none of them replaces a watcher outside:

| When | What this template does |
|---|---|
| **Before** the failure | Caches, disk, connections, transactions: estimated dates and thresholds, while Zabbix still works |
| **During** the failure | **Nothing**, if the server monitors itself |
| **After** the failure | Says that nothing was stored, for how long, and whether the server or PostgreSQL was killed or restarted in a loop |

### Watch the server from outside

Use at least one of these, on **another machine** (not a virtual machine of the same hypervisor, if possible):

- **A second Zabbix server**, even a small one, that monitors this host with this template: set `{$ZBXPG.SERVER.HOST}` to the address of the
  watched server, and allow the second server in `StatsAllowedIP` (watched server) and in `Server` (its agent). "No internal statistics",
  "Service ... is down" and "PostgreSQL collector connection failed" are then raised during the failure.
- **A small script** started every minute by a timer, that sends the request `zabbix.stats` to port 10051 and warns you by another way
  (e-mail, push message) when there is no answer, or when the number of processed values no longer increases.

Testing the web page alone is not enough: it still answers while the server is stopped.

Check also that alerts reach you: an action that is turned off, or a user without media, makes every alert silent.

## What works without the new exporter, and what needs it

| | Host set up for the standard version | With the exporter of this folder |
|---|---|---|
| Alerts of the standard version | yes | yes |
| Zabbix caches almost full, and estimated date | yes | yes |
| Nothing stored, restarts, late items, saturated processes, unusual number of items | yes | yes |
| Disk of the database almost full, and estimated date | yes | yes |
| Login page of the web interface, certificate | yes | yes |
| PostgreSQL killed or restarted, connections, locks, long transactions, wraparound | no | yes |
| TimescaleDB: jobs, compression, retention | no | yes |
| Service that keeps restarting | no | yes |
| Failed or old backup and archive | no | yes, after `JOBS` is set |

Without the new exporter, an *Information* alert says what is not watched.

## Requirements

- Zabbix server 7.0 or later; Zabbix agent or agent 2 on the host. The certificate needs agent 2.
- `StatsAllowedIP=127.0.0.1` in `zabbix_server.conf`. It is in the file of the packages, **not** in the official container images: there, set
  `ZBX_STATSALLOWEDIP=127.0.0.1`. Otherwise the statistics items are not supported ("Permission denied") and an alert says so.
- Agent keys `vfs.file.contents`, `vfs.file.time`, `vfs.fs.size`, `web.page.regexp` and `web.certificate.get` allowed.
- For the exporter: Python 3.9 or later with `psycopg` or `psycopg2`, systemd, PostgreSQL 13 or later, and the role `pg_monitor`.

## Installation

1. Allow the account of the exporter to see the state of the server (read-only). As the PostgreSQL administrator:

```sql
GRANT pg_monitor TO zabbix;
```

2. Install the exporter. It replaces the one of the standard version and works with both templates. An existing configuration is kept.

```bash
sudo SERVICES="zabbix-server!,postgresql!,nginx!,php-fpm!" JOBS="zabbix-backup:26h" bash files/install.sh
```

If the configuration already exists, add these two lines to `/etc/zabbix-server-extra-exporter.conf` and restart the service:

| Setting | Meaning |
|---|---|
| `SERVICES` | Add `zabbix-server!`, so that a restart loop is seen once the server is back |
| `JOBS` | systemd units of the backups and archives, each with the maximum age of its last success: `unit:26h`, `unit:32d` |

3. Import `template_zabbix_server_pg_web_zabbix_agent.yaml` and link it to the host.
4. Set the macros that depend on the host: `{$ZBXPG.WEB.URL}` (for example `http://127.0.0.1/zabbix/`), `{$ZBXPG.DATA.PATH}` if PostgreSQL has its own
   file system, `{$ZBXPG.CERT.HOST}` if the site uses HTTPS.

To go back, install the exporter of the standard version again: the added items only stop receiving values.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$ZBXPG.INTERVAL.SERVER}` | `1m` | Polling interval of the internal statistics of Zabbix, the web page and the free disk space. |
| `{$ZBXPG.SERVER.HOST}` | `127.0.0.1` | Address of the Zabbix server, seen from the server that monitors this host. StatsAllowedIP must allow the latter. |
| `{$ZBXPG.SERVER.PORT}` | `10051` | Port of the Zabbix server. |
| `{$ZBXPG.NODATA.SERVER}` | `5m` | Window without internal statistics of Zabbix before raising a HIGH trigger. |
| `{$ZBXPG.NODATA.HEALTH}` | `10m` | Window without the extended fields of the exporter before saying so. |
| `{$ZBXPG.CACHE.MAX.HIGH}` | `85` | High threshold (%) for the configuration, trend and history index caches. |
| `{$ZBXPG.CACHE.FULL.TIME.HIGH}` | `1d` | High threshold for the estimated time before the configuration or trend cache is full. |
| `{$ZBXPG.CACHE.FULL.TIME.AVG}` | `7d` | Average threshold for the estimated time before the configuration or trend cache is full. |
| `{$ZBXPG.CACHE.HISTORY.MAX.HIGH}` | `50` | High threshold (%) for the history write cache over 5m. |
| `{$ZBXPG.LOST.MAX}` | `15m` | High threshold for the time during which Zabbix stored nothing. |
| `{$ZBXPG.RESTARTS.MAX}` | `3` | High threshold for the starts of the Zabbix server within 1h. |
| `{$ZBXPG.VALUES.MIN.PCT}` | `20` | Average threshold (%) for the values processed over 15m, compared with the previous day. |
| `{$ZBXPG.QUEUE.MAX}` | `100` | Average threshold for the items late by more than 10 minutes. |
| `{$ZBXPG.PREPROC.QUEUE.MAX}` | `50000` | Average threshold for the values waiting for preprocessing over 10m. |
| `{$ZBXPG.BUSY.MAX}` | `90` | Average threshold (%) for the busiest type of Zabbix process over 15m. |
| `{$ZBXPG.BUSY.IGNORE}` | `^housekeeper$` | Regex of the Zabbix process types that may stay busy for a long time. |
| `{$ZBXPG.ITEMS.GROWTH.MAX}` | `10` | Warning threshold (%) for the increase of the number of monitored items within 24h. |
| `{$ZBXPG.ITEMS.GROWTH.MIN}` | `1000` | Smallest increase of the number of monitored items that is reported. |
| `{$ZBXPG.UNSUPPORTED.RISE.MAX}` | `100` | Warning threshold for the items that became not supported within 1h. |
| `{$ZBXPG.DATA.PATH}` | `/var/lib` | Any path on the file system of the database that the agent can reach. /var/lib suits hosts where PostgreSQL has no file system of its own. |
| `{$ZBXPG.DISK.MIN.HIGH}` | `5` | High threshold (%) for the free space on the file system of the database. |
| `{$ZBXPG.DISK.FULL.TIME.HIGH}` | `7d` | High threshold for the estimated time before the file system of the database is full. |
| `{$ZBXPG.DISK.FULL.TIME.AVG}` | `30d` | Average threshold for the estimated time before the file system of the database is full. |
| `{$ZBXPG.WEB.URL}` | `http://127.0.0.1/` | Login page of the Zabbix web interface, seen from the agent. |
| `{$ZBXPG.WEB.PATTERN}` | `name=.password.` | Regex that the login page contains only when PHP and the database answer. |
| `{$ZBXPG.CERT.HOST}` | (empty) | Name of the HTTPS site whose certificate is checked (Zabbix agent 2 only). Empty: not checked. |
| `{$ZBXPG.CERT.PORT}` | `443` | Port of the HTTPS site. |
| `{$ZBXPG.CERT.DAYS.WARN}` | `21d` | Warning threshold for the time before the certificate expires. |
| `{$ZBXPG.CERT.DAYS.HIGH}` | `7d` | High threshold for the time before the certificate expires. |
| `{$ZBXPG.PG.CONNS.PCT.HIGH}` | `90` | High threshold (%) for the connections in use, all databases, compared with those that ordinary users may open. |
| `{$ZBXPG.PG.LOCK.MAX}` | `5m` | Average threshold for the longest wait for a lock. |
| `{$ZBXPG.PG.XACT.MAX}` | `2h` | Warning threshold for the oldest transaction. Must be longer than a backup with pg_dump. |
| `{$ZBXPG.PG.IDLE_XACT.MAX}` | `30m` | Average threshold for a transaction left open by a session that does nothing. |
| `{$ZBXPG.PG.XID.PCT.AVG}` | `40` | Average threshold (%) for the transaction identifiers used before wraparound. |
| `{$ZBXPG.PG.XID.PCT.HIGH}` | `75` | High threshold (%) for the transaction identifiers used before wraparound. |
| `{$ZBXPG.TSDB.LATE.MAX}` | `1h` | Average threshold for the delay of a TimescaleDB background job. |
| `{$ZBXPG.TSDB.COMPRESS.LAG.MAX}` | `2d` | Average threshold for the delay of compression. |
| `{$ZBXPG.TSDB.RETENTION.LAG.MAX}` | `3d` | Warning threshold for history kept longer than the housekeeping settings of Zabbix. |
| `{$ZBXPG.SVC.RESTARTS.MAX}` | `5` | High threshold for the automatic restarts of a service within 1h. |

Good to know:

- Keep `{$ZBXPG.NODATA.HEALTH}` at least twice as long as `{$ZBXPG.HEARTBEAT}`, and `{$ZBXPG.HISTORY.SLOW}` longer than 7 days.
- The estimates start after one day of data. They close by themselves after the cache is enlarged or space is freed: see
  [COMPARISON.md](COMPARISON.md#when-the-estimates-close). A large template import can raise the one of the caches for up to a day.
- `{$ZBXPG.LOST.MAX}` is longer than a normal reboot or a short maintenance.
- After a reboot, systemd no longer knows the last backup. Zabbix keeps the value it had; on a new installation, the age of a backup is
  watched from the first run on.
- A session that is idle in a transaction in **another** database is ignored: some monitoring tools do this all the time and it does not
  prevent the cleaning of the Zabbix database.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` instead of
`tools/live_test.py`. `tools/live_forecast.py` checks when the estimates open and close:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .
../tools/disposable-zabbix.sh run python3 -u -B tools/live_forecast.py
```

## License

MIT — see [`LICENSE`](LICENSE).
