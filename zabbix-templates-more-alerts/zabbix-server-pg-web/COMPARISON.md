# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/zabbix-server-pg-web/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes | the same, with one [correction](#changed-alerts) |
| Added alerts | — | 44 (41 on the host, 1 per service, 2 per backup job) |
| Added items | — | 35, plus 1 per service and 2 per backup job |
| Changes on the monitored host | — | none for 27 of the added alerts; the other 17 concern the exporter of this folder |
| Suits | a test server | the Zabbix server that watches everything else |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

> **A stopped Zabbix server cannot report its own failure.** See [what this template cannot see](#what-this-template-cannot-see).

"Seen in production" means that this situation happened on a server that used the standard version, and that nobody was told. The other
alerts cover failures that were not observed; the text says when a threshold rests on a measurement.

## Added alerts that need nothing on the host

They use the internal statistics of Zabbix, native agent keys or items of the standard version.

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Zabbix server: Configuration cache is almost full (>{$ZBXPG.CACHE.MAX.HIGH}%) | HIGH | 85% for 3m | The server stops when it is full, and stops again at each start | **Seen in production**: from 37% to 100% in two days, then 40 minutes without any monitoring |
| Zabbix server: Configuration cache full in less than {$ZBXPG.CACHE.FULL.TIME.HIGH} at the current pace | HIGH | 1d, over the last 24h | Time to act before the stop | Same: replayed on the recorded values, raised **18 hours before** the stop |
| Zabbix server: Configuration cache full in less than {$ZBXPG.CACHE.FULL.TIME.AVG} at the current pace | AVERAGE | 7d, over the last 24h | Same, earlier | Same: raised **23 hours before** the stop, when the cache was only 54% full |
| Zabbix server: Trend cache is almost full (>{$ZBXPG.CACHE.MAX.HIGH}%) | HIGH | 85% for 3m | The server stops when it is full; its default size is only 4 MB | Next failure of the same kind |
| Zabbix server: Trend cache full in less than {$ZBXPG.CACHE.FULL.TIME.HIGH} at the current pace | HIGH | 1d, over the last 24h | Same, earlier. The normal filling after a restart does not raise it | Same |
| Zabbix server: Trend cache full in less than {$ZBXPG.CACHE.FULL.TIME.AVG} at the current pace | AVERAGE | 7d, over the last 24h | Same, earlier | Same: from 7% to 34% in two days |
| Zabbix server: History index cache is almost full (>{$ZBXPG.CACHE.MAX.HIGH}%) | HIGH | 85% for 3m | No value is accepted any more. Highest value measured: 3% | Very slow database |
| Zabbix server: Values wait to be written to the database (>{$ZBXPG.CACHE.HISTORY.MAX.HIGH}% for 5m) | HIGH | 50% for 5m | The database does not keep up. Highest value measured: 7% | Slow disk, blocked database |
| Zabbix server: Nothing was stored for more than {$ZBXPG.LOST.MAX} | HIGH | 15m between two answers | Raised **once the server is back**: says that nothing was watched, and for how long | **Seen in production**: 40 minutes, and once 5 days |
| Zabbix server: Restarts again and again (>={$ZBXPG.RESTARTS.MAX} in 1h) | HIGH | 3 starts in 1h | The server stops by itself | Server killed again and again |
| Zabbix server: Has been restarted | WARNING | uptime under 10m | Unexpected restart | **Seen in production**: server stopped with its database, five times in one week |
| Zabbix server: No internal statistics for {$ZBXPG.NODATA.SERVER} | HIGH | 5m | Raised by **another** Zabbix server, it means that this one is down | Server stopped |
| Zabbix server: Receives far fewer values than usual (<{$ZBXPG.VALUES.MIN.PCT}% of the previous day) | AVERAGE | 20% over 15m | The server runs, the collection does not. The lowest rate measured was 40% of the average | Network cut, pollers stuck |
| Zabbix server: Many items are late (>{$ZBXPG.QUEUE.MAX} for 10m) | AVERAGE | 100 items late by 10m, for 10m | Alerts are late too. At most 21 measured | Pollers held by hosts that do not answer |
| Zabbix server: Preprocessing does not keep up (>{$ZBXPG.PREPROC.QUEUE.MAX} values for 10m) | AVERAGE | 50,000 for 10m | Values pile up in memory. Peak measured: 10,864 | Heavy JavaScript step |
| Zabbix server: Processes are saturated (>{$ZBXPG.BUSY.MAX}% for 15m) | AVERAGE | 90% for 15m | One alert, with the names of the processes. Highest hourly average measured: 20% | Too few pollers |
| Zabbix server: Unusual increase of the number of items (>{$ZBXPG.ITEMS.GROWTH.MAX}% in 24h) | WARNING | 10% and 1,000 items in 24h | Cause of the full cache above | **Seen in production**: thousands of items added in a day by the discovery of short-lived containers |
| Zabbix server: Many items stopped working (>{$ZBXPG.UNSUPPORTED.RISE.MAX} in 1h) | WARNING | 100 in 1h | The alerts based on them are blind. 5 measured in normal operation | Agent plugin that fails after an update |
| Zabbix server: Value cache is too small (low memory mode) | WARNING | 10m | The whole server slows down | — |
| PostgreSQL: Disk of the database is almost full (<{$ZBXPG.DISK.MIN.HIGH}%) | HIGH | 5% for 3m | PostgreSQL stops, and Zabbix with it | Disk full |
| PostgreSQL: Disk of the database full in less than {$ZBXPG.DISK.FULL.TIME.HIGH} at the current pace | HIGH | 7d, over the last 7 days and the last 2 days | Time to act | Same |
| PostgreSQL: Disk of the database full in less than {$ZBXPG.DISK.FULL.TIME.AVG} at the current pace | AVERAGE | 30d, over the last 7 days and the last 2 days | Time to move backups or extend the disk | **Seen in production**: about 7 GB more every day, nearly half of it being backups on the same disk |
| Zabbix web interface does not answer | HIGH | 5m, if seen within 7d | The form only appears when the web server, PHP and the database answer | php-fpm stopped while nginx runs |
| Zabbix web interface is not monitored (no login page at {$ZBXPG.WEB.URL}) | INFO | 10m | States what is not watched | — |
| Web certificate expires in less than {$ZBXPG.CERT.DAYS.HIGH} | HIGH | 7d | Browsers and API clients refuse the site | Automatic renewal that stopped working |
| Web certificate expires in less than {$ZBXPG.CERT.DAYS.WARN} | WARNING | 21d | Same, earlier | Same |
| PostgreSQL: Deadlock detected | WARNING | 1, stays open 10m | Some work was cancelled. None measured in a month | Script that writes to the database of Zabbix |

## Added alerts that need the exporter of this folder

They need `files/zabbix-server-extra-exporter` 1.1.0, and the role `pg_monitor` for its PostgreSQL account.

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| PostgreSQL: A server process was killed or crashed | HIGH | stays open 1h | PostgreSQL recovers by itself and its service stays active: nothing else shows it | **Seen in production**: database processes killed for lack of memory, four times before the one that did not recover |
| PostgreSQL: Connections are almost exhausted (>{$ZBXPG.PG.CONNS.PCT.HIGH}% for 2m) | HIGH | 90% for 2m, all databases | Zabbix will be refused. 41% measured in normal operation | Program that does not close its connections |
| PostgreSQL: Transaction identifiers are running out (>{$ZBXPG.PG.XID.PCT.HIGH}%) | HIGH | 75% | PostgreSQL then refuses all writes | Autovacuum blocked for months |
| PostgreSQL: Old transaction identifiers are not cleaned (>{$ZBXPG.PG.XID.PCT.AVG}%) | AVERAGE | 40% | Autovacuum normally acts at about 10%. 3% measured | Same, much earlier |
| PostgreSQL: A query has been blocked for more than {$ZBXPG.PG.LOCK.MAX} | AVERAGE | 5m | The Zabbix server may be the one that waits | Maintenance left open in a console |
| PostgreSQL: A transaction was left open for more than {$ZBXPG.PG.IDLE_XACT.MAX} | AVERAGE | 30m | Prevents the cleaning of the database. Sessions of other databases are left out | Same |
| PostgreSQL: A transaction has been running for more than {$ZBXPG.PG.XACT.MAX} | WARNING | 2h | Same. A daily backup of 30 minutes was measured | Query that never ends |
| PostgreSQL: Has been restarted | WARNING | 15m | Unexpected restart | Same as the restart of Zabbix |
| PostgreSQL: Health query fails | WARNING | 5m | The alerts of this table would be blind | Missing permission |
| TimescaleDB: A background job fails | AVERAGE | 10m | Compression or retention stops; names the job | Compression in error |
| TimescaleDB: Background jobs do not run (late by more than {$ZBXPG.TSDB.LATE.MAX}) | AVERAGE | 1h | A job that never starts reports no failure | Scheduler stopped after an update |
| TimescaleDB: Old data is not compressed (late by more than {$ZBXPG.TSDB.COMPRESS.LAG.MAX}) | AVERAGE | 2d | Watches the result, whatever the jobs say. 4 hours measured, one day is normal | Compression turned off |
| TimescaleDB: Old history is not deleted (late by more than {$ZBXPG.TSDB.RETENTION.LAG.MAX}) | WARNING | 3d | The disk fills up | Housekeeper turned off |
| Service {#ZBXPG.SVC} keeps restarting (>={$ZBXPG.SVC.RESTARTS.MAX} in 1h) | HIGH | 5 in 1h | The service often looks active when it is checked | **Seen in production**: Zabbix server started again every 10 seconds for 40 minutes; the counter still showed it hours later |
| Job {#ZBXPG.JOB} failed | HIGH | immediately | There may be no usable copy | Backup disk full |
| Job {#ZBXPG.JOB} has not succeeded for too long | HIGH | limit of each job, set in `JOBS` | A timer that was turned off reports no failure | Backup forgotten after a reinstallation |
| Zabbix server extra exporter: PostgreSQL health is not monitored (old exporter) | INFO | 10m | States what is not watched. This one is raised when the exporter is **not** installed | — |

## When the estimates close

| Estimate | Closes | Checked by `tools/live_forecast.py` |
|---|---|---|
| Caches | At once when the cache falls 10% below its highest value of the last 24 hours (it was enlarged), or within a day when the growth stops | It stays open during a quiet night while the cache is still nearly full |
| Disk | About 2 hours after space was freed, less than 2 days after the growth stops | The line over 2 days must agree with the one over 7 days |

## One failure, sometimes several alerts

Levels of the same measurement exclude each other. These alerts say different things, and are not hidden by one another:

- After a restart loop: "Nothing was stored", "Restarts again and again" and "Service zabbix-server keeps restarting" (all *High*).
- TimescaleDB jobs that do not run: "Background jobs do not run", then "Old data is not compressed" two days later.
- PostgreSQL that crashes, then is restarted by hand: one alert for each.

## Changed alerts

| Alert | Change | Why |
|---|---|---|
| Zabbix server extra exporter: No data from collector | `nodata()` reads `zbxpg.exporter.seq` instead of the master item `vfs.file.contents[...]` | The master item keeps no history, so Zabbix 8.0 reports "item history is disabled" and **the alert never fires**. Seen in production |

When a host moves from the standard version, its old "No data from collector" alert stays on it: delete it by hand.

## With the official templates

- **Zabbix server health**: can be linked to the same host, the keys differ. It has one alert per cache at 75% and per process type at 75%;
  this template adds the estimated dates, the interruptions and the unusual changes. A cache above 85% raises an alert in both.
- **PostgreSQL by Zabbix agent 2**: same remark. This template does not repeat its replication, WAL and checkpoint items.

## What this template cannot see

- **A Zabbix server, or its database, that is stopped now.** When the server monitors itself, nothing is evaluated and nothing is sent. The
  alerts "Nothing was stored", "keeps restarting" and "killed or crashed" are raised *after* it is back; "PostgreSQL is down" is never sent in time.
  Have it watched from outside: see [README.md](README.md#watch-the-server-from-outside).
- **An alert that is raised and never delivered**: no media, or an action turned off. Send yourself a test message.
- The content and the size of a backup: only its result and its age. Restore one from time to time.
- A server that stops before it stores a single value: not counted as a restart, only as an interruption.

## Considered and left out

- **Growth of the database**: it goes up and down by several GB a day because of compression. The estimate on the free disk space is steadier.
- **One alert per process type and per cache at 75%**: the official template already has them.
