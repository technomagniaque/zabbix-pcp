#!/bin/sh
# Detailed state of one ZFS pool for Zabbix: devices, error counters, scrub, and space that datasets can really use.
# Runs as the agent's own user, reads only, never as root. Requires OpenZFS 2.3 or later (zpool status -j).
# Usage: nas-zpool-status.sh
#
# Output: {"space":{"used_b":N,"usable_b":N},"status":<output of zpool status -j --json-int>}
# Any failing command makes the script fail: the item turns unsupported instead of reporting a healthy pool.
#
# SPDX-License-Identifier: MIT
set -eu

export LC_ALL=C

# Pool name: same file as nas-telemetry.sh
POOL="tank"
CONFIG_FILE="${CONFIG_FILE:-/etc/default/zabbix-telemetry}"
# shellcheck disable=SC1090
[ -r "$CONFIG_FILE" ] && . "$CONFIG_FILE"

# zpool can hang in the kernel when a pool has a serious problem. The lock (on this script, nothing is
# written) is inherited by the hung command, so that hung commands do not pile up every minute.
exec 9<"$0"
flock -n 9 || { echo "a previous zpool command has not finished: the pool may be hung" >&2; exit 1; }

status=$(zpool status -j --json-int "$POOL")
[ -n "$status" ] || { echo "zpool status returned nothing for pool $POOL" >&2; exit 1; }

# Raw free space (zpool list) ignores parity and reservations. What counts is what a dataset can still write:
# the smallest "available" of the root dataset and its children, without those limited by their own quota.
datasets=$(zfs list -Hp -d 1 -t filesystem -o used,avail,quota,refquota "$POOL")
space=$(printf '%s\n' "$datasets" | awk '
  NR == 1 { used = $1; usable = $2 }
  NR > 1 && $3 + 0 == 0 && $4 + 0 == 0 && $2 + 0 < usable + 0 { usable = $2 }
  END { if (used == "") exit 1; printf "\"used_b\":%.0f,\"usable_b\":%.0f", used, usable }
')

printf '{"space":{%s},"status":%s}\n' "$space" "$status"
