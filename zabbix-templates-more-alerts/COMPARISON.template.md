# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/NAME/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes | the same (say here what differs) |
| Added alerts | — | NUMBER |
| Added items | — | NUMBER |
| Changes on the monitored host | — | none / what to install |
| Suits | WHO | WHO |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

## Added alerts

<!-- One row per added trigger. The first two columns are read by ../tools/compare_versions.py:
     exact trigger name, then WARNING, AVERAGE, HIGH... Say "Seen in production" only for a real outage. -->

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|

## What this template cannot see
