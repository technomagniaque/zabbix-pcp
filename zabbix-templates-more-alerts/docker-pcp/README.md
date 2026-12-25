# Docker containers by PCP docker PMDA and Zabbix agent 2, extended alerts

Zabbix template (export `7.0`) that watches Docker and its containers through PCP, and tells you when something goes wrong.
It is the [standard template](../../zabbix-templates/docker-pcp/) with the same items and keys and **16 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## What it warns about

- **Services**: an expected container that does not run, no container left, fewer containers than usual, restart loops, forgotten pause.
- **Docker itself**: daemon that no longer answers, engine updated.
- **Memory**: use that grows without stopping, memory read back from disk.
- **Clutter**: stopped containers that pile up, short-lived containers that fill the Zabbix server.
- **Collection**: slow or irregular data, PMDA that fails, missing statistics.

A container that ends and is removed raises **no** alert, and its items are disabled at once, then deleted after a day.

## Requirements and installation

Same as the [standard version](../../zabbix-templates/docker-pcp/README.md#deployment--validation): the `docker` PMDA of PCP,
`zabbix-agent2-plugin-pcp`, and the two profiles of `files/` in `/etc/zabbix/pcp-profiles/`. The profiles are identical in both versions.

| File | Use |
|---|---|
| `template_docker_pcp_agent2.yaml` | Passive checks: the server connects to the agent on port 10050 |
| `template_docker_pcp_agent2_active.yaml` | Active checks: the agent connects to the server (`ServerActive=` and `Hostname=` required) |

## Two macros to set on each host

| Macro | Example | Effect |
|---|---|---|
| `{$DOCKER.EXPECTED}` | `web,db` | Exact names of the containers that must always run. Without it, a lost container only raises the *Warning* "Fewer containers run than usual" |
| `{$DOCKER.NAME.NOT_MATCHES}` | `^(build-\|[a-z]+_[a-z]+[0-9]?$)` | Short-lived containers to ignore: they add no item to the server. The second part matches the names that Docker makes up |

`{$DOCKER.NAME.NOT_MATCHES}` is also read by a script here: use plain regular expressions, without `/` and without `(?i)`.

## Added macros

The macros of the standard version are unchanged, except `{$DOCKER.LLD.LIFETIME}`: `1d` instead of `7d`, because the items of a removed
container use the configuration cache of the server until they are deleted, even disabled.

| Macro | Default | Description |
| --- | --- | --- |
| `{$DOCKER.EXPECTED}` | empty | Exact names of the containers that must always run, separated by commas, for example 'web,db'. Empty: none. A container created again under the same name is accepted. |
| `{$DOCKER.EXPECTED.TIME}` | `3m` | Time an expected container may be missing, for example while it is updated. |
| `{$DOCKER.NONE.TIME}` | `3m` | Time without any running container before the alert, on a host where at least one always runs. |
| `{$DOCKER.USUAL.WINDOW}` | `24h` | Period whose lowest number of running containers is the usual number, from the hourly trends. Write it in hours: Zabbix cannot evaluate days here. |
| `{$DOCKER.FROZEN.TIME}` | `5m` | Time during which no counter moves before Docker is said not to answer. The PMDA needs 1 to 2 seconds per container to read them all: raise it above 100 containers. |
| `{$DOCKER.STOPPED.MAX}` | `50` | Warning threshold for the stopped containers kept for 1 hour. |
| `{$DOCKER.CHURN.WINDOW}` | `1d` | Period in which the containers created are counted. |
| `{$DOCKER.CHURN.MAX}` | `50` | Warning threshold for the containers created within {$DOCKER.CHURN.WINDOW}, without the names ignored by {$DOCKER.NAME.NOT_MATCHES}. |
| `{$DOCKER.FETCH.MAX}` | `800` | Warning threshold (ms) for the average duration of a collection over 10 minutes. Keep it under {$DOCKER.FAST.INTERVAL}. |
| `{$DOCKER.GAPS.MIN.COUNT}` | `300` | Lowest number of fast samples expected in 10 minutes (600 at a 1s interval). Lower it if {$DOCKER.FAST.INTERVAL} is longer. |
| `{$DOCKER.PMDA.CHANGES.MAX}` | `6` | Warning threshold for the number of times the docker PMDA stopped or came back within 1 hour. |
| `{$DOCKER.LOOP.STARTS}` | `5` | High threshold for the number of times a container started within 15 minutes. |
| `{$DOCKER.LOOP.MANY}` | `3` | High threshold for the number of containers that restart in a loop together. |
| `{$DOCKER.PAUSED.LONG}` | `30m` | Time a container may stay paused before the Warning alert. |
| `{$DOCKER.STATS.NODATA}` | `10m` | Time without statistics of a running container before the alert. |
| `{$DOCKER.MAJFAULT.MAX}` | `50` | Warning threshold for the pages per second that a container reads back from disk, over 10 minutes. Accepts the container name as context. |
| `{$DOCKER.MEM.GROWTH.STEP}` | `100M` | Growth of the lowest memory of a container from each period of 6 hours to the next, three times in a row, before the alert. Accepts the container name as context. |
| `{$DOCKER.MEM.GROWTH.MIN}` | `1G` | Memory of a container under which its growth is not watched. Accepts the container name as context. |

To change a threshold for one container only, add its name as context, for example `{$DOCKER.MEM.GROWTH.STEP:"db"}`.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"     # import checks, needs php-cli and network access
../tools/disposable-zabbix.sh up
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .         # fire and recover every added alert
../tools/disposable-zabbix.sh run python3 -u -B tools/live_ephemeral.py     # 240 short-lived containers, default macros
../tools/disposable-zabbix.sh run python3 -u -B tools/live_defaults.py      # default macros, without data and with two days of trends
../tools/disposable-zabbix.sh down
```

The thresholds were not compared with the history of a production server.

## License

MIT — see [`LICENSE`](LICENSE).
