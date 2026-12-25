# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/docker-pcp/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh`; some [values are corrected](#corrected-values) |
| Alerts of the standard version | yes | the same; two of them [wait for a more serious one](#changed-alerts) |
| Added alerts | — | 16 (11 on the host, 5 on each container) |
| Added items | — | 3 on the host, none per container |
| Items of a removed container | disabled at once, deleted after 7 days | disabled at once, deleted after **1 day** |
| Changes on the monitored host | — | none |
| Suits | build and test hosts, containers that nobody waits for | hosts whose containers give a service |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

## A container that ends must stay silent

Many containers only live for a few minutes. The items of a removed container are disabled at once, as in the standard version, so none of its
alerts can sound. This also means that the items of a container can never tell that it is gone. The alerts about lost containers therefore read
values of the **host**: the list of the names you expect, and the usual number of running containers.

`tools/live_ephemeral.py` starts and removes 240 containers with the default macros: no alert, no item left enabled.

Disabling is not enough for the server: in that test, the disabled items of the 240 removed containers still used 11 to 14 MiB of the
configuration cache in two runs (46 and 58 KiB each; 38 and 50 KiB with the standard version), and only their deletion gave it back. This version therefore deletes them after **1 day** instead of 7
(`{$DOCKER.LLD.LIFETIME}`). The history of a removed container goes with its items: raise the macro to keep it longer. The best protection
is to ignore the short-lived containers with `{$DOCKER.NAME.NOT_MATCHES}`: they then use nothing.

The **trend cache** of the server matters too: every number keeps an entry there until the end of the hour, even if its container has ended.
With the default `TrendCacheSize` of 4 MiB, a test server stopped ("out of memory") after a few of these tests within one hour, at about
41,000 blocks. On a server that monitors many short-lived containers, watch `zabbix[wcache,trend,pused]`.

## Added alerts

The threshold column gives the default value of each macro. "Seen in production" means that a real outage of this kind happened without an alert
on a host that used the standard version; "measured" means that the case was reproduced with the real PMDA.

### Host

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Docker: Expected container does not run (for {$DOCKER.EXPECTED.TIME}) | HIGH | a name of `{$DOCKER.EXPECTED}` for 3m; silent while the macro is empty | A service is down. The name is followed, not the ID, so an update that creates the container again within 3m is silent | Container removed or not started after an update |
| Docker: No container runs any more (for {$DOCKER.NONE.TIME}) | HIGH | 0 for 3m, when at least one always ran over 24h | Every service of the host is down | Docker restarted, containers without a restart policy |
| Docker: Several containers restart in a loop (>={$DOCKER.LOOP.MANY} for 10m) | HIGH | 3 for 10m | A common cause: disk, network, database. Replaces the alert of each container | Full disk, lost volume |
| Docker: The daemon no longer answers, values are frozen (for {$DOCKER.FROZEN.TIME}) | HIGH | no counter moves for 5m | When Docker stops, the PMDA repeats its last values, the version included, so nothing else shows it | Measured with PCP 6.3.8: Docker stopped, every value unchanged, the standard "Docker daemon unreachable" alert has no reason to open |
| Docker: Fewer containers run than usual (for 10m) | WARNING | under the lowest number of the last 24h, for 10m | A permanent container is gone, even if nobody listed it. Short-lived ones are not in the lowest number | Container stopped by mistake |
| Docker: Many short-lived containers are monitored (>{$DOCKER.CHURN.MAX} in {$DOCKER.CHURN.WINDOW}) | WARNING | 50 in 1 day | Each one adds 33 items to the Zabbix server until it is deleted | **Seen in production**: about 200 build containers a day filled the configuration cache and stopped the Zabbix server |
| Docker: Stopped containers pile up (>{$DOCKER.STOPPED.MAX} for 1h) | WARNING | 50 for 1h | They keep disk space and items | Disk filled by builds without `--rm` |
| Docker PCP: Collection is slow (>{$DOCKER.FETCH.MAX}ms on average for 10m) | WARNING | 800ms for 10m | Samples are about to be lost | Overloaded host |
| Docker PCP: Data arrives with gaps (<{$DOCKER.GAPS.MIN.COUNT} samples in 10m) | WARNING | under half of the samples | Short incidents are missed | Overloaded host or agent |
| Docker PCP: docker PMDA stops again and again (>={$DOCKER.PMDA.CHANGES.MAX} changes in 1h) | WARNING | 6 changes in 1h | Each stop is too short for the standard alert | PMDA that crashes |
| Docker: Version has changed | INFO | open for 1h | Explains the restarts seen at the same time | — |

### Each container

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Docker [{#CONTAINER.SHORT_ID}]: {#CONTAINER.NAME} restarts in a loop | HIGH | restarting half of the time for 10m, or 5 starts in 15m | The service does not work, yet Docker says that the container runs | Measured: `running` stays at 1 during the whole loop |
| Docker [{#CONTAINER.SHORT_ID}]: {#CONTAINER.NAME} was left paused (for {$DOCKER.PAUSED.LONG}) | WARNING | 30m | A pause for a backup was forgotten | Backup script that failed before `unpause` |
| Docker [{#CONTAINER.SHORT_ID}]: Memory of {#CONTAINER.NAME} grows without stopping | WARNING | lowest use +100M in each period of 6h, three times in a row, above 1G | Memory leak, seen days before the memory runs out | Leak in a container without a limit |
| Docker [{#CONTAINER.SHORT_ID}]: {#CONTAINER.NAME} reads its memory back from disk (>{$DOCKER.MAJFAULT.MAX:"{#CONTAINER.NAME}"}/s for 10m) | WARNING | 50 pages/s for 10m | The real effect of a memory limit that is too low; the use in % also counts the file cache. This threshold is not based on measurements | Service that became very slow |
| Docker [{#CONTAINER.SHORT_ID}]: Statistics of {#CONTAINER.NAME} no longer arrive | WARNING | 10m while it runs | The memory alerts would be blind | — |

## Corrected values

| Item | Standard version | This version |
|---|---|---|
| Paused, Restarting | the raw value of the PMDA: **2** when paused, **4** when restarting (measured with PCP 7.2.4). The standard alerts wait for 1 and stay silent | 0 or 1, as the description of the item says |
| Number of paused and restarting containers | always 0, for the same reason | the real number |
| PMDA present, PMDA status, numbers of containers | not supported while pmcd or the PMDA does not work | no value |

## Changed alerts

| Alert | Change | Why |
|---|---|---|
| Container restarted or restarting | Depends on "restarts in a loop" | One failure raises one alert |
| Container is paused | Depends on "was left paused" | One pause raises one alert |
| docker PMDA collector stalled or Docker daemon unreachable | `count(…,#1,"eq",1)=1` instead of `last(…)=1` | Same meaning, but its state was unknown on a host without any data |

## What this template cannot see

- **Processor**: no alert was added. The PMDA keeps only 32 bits of the counters of Docker (measured with PCP 6.3.8 and 7.2.4). The processor time
  of a container therefore starts again from 0 every 4.3 seconds of use and the total of the host is meaningless: the values are too low or wrong.
- **CPU throttling**: always 0. The PMDA reads a misspelled field, `trottling_data`.
- **Memory above 4 GiB**: same limit of 32 bits. A container without a limit on a host with 64 GiB is shown with a limit of 2.5 GiB, so the
  standard "Memory usage" alerts can be false. The added memory alerts do not use the limit; growth is seen up to 4 GiB.
- **Health check, exit code, OOM kill of a container**: not given by the PMDA. Processes killed for lack of memory: *linux-kernel-hw*.
- **Load, memory, disks and network of the host**: *linux-kernel-hw*, *linux-pcp* and *Linux by Zabbix agent*. **State of the Docker service**:
  *Systemd by Zabbix agent 2*. **Free space of `/var/lib/docker`**: *Linux by Zabbix agent*.
- A container that lives for less than one round of the PMDA (1 to 2 seconds per container) may never be seen.
