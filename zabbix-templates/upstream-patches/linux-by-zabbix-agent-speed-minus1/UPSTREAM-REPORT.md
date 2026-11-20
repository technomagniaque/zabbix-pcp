# Upstream Patch — `Linux by Zabbix agent` / `active` (Zabbix 8.0)

**Target**: `https://github.com/zabbix/zabbix` (`release/8.0`) / `https://support.zabbix.com` (`ZBX`)
**Patch**: [`0001-linux-agent-discard-negative-speed-and-exclude-libvirt.patch`](./0001-linux-agent-discard-negative-speed-and-exclude-libvirt.patch)

## Problem
On Linux hosts with unplugged Ethernet NICs, virtio VM NICs (`speed = -1`), or drivers that omit `/sys/class/net/<iface>/speed`, `net.if.get.speed["{#IFNAME}"]` stays **Not supported** (`Value "-1000000" is not suitable for value type "Numeric (unsigned)"`). Libvirt interfaces (`virbr*`, `vnet*`) are also not excluded by `{$NET.IF.IFNAME.NOT_MATCHES}`.

## Root Cause
1. Linux sysfs returns `-1` (`SPEED_UNKNOWN`) or an error when a link is down or virtual; multiplying `-1` by `1000000` fails on an `UNSIGNED` item.
2. `DISCARD_VALUE` alone does not clear a `Not supported` item when a link never reports a valid speed (e.g. virtio VM).
3. `{$NET.IF.IFNAME.NOT_MATCHES}` excludes Docker (`docker*`, `veth*`, `br-*`) but not libvirt (`^virbr[0-9]+$`, `^vnet[0-9]+$`).

## Fix
1. In `net.if.get.discovery`, extract `{#IFSPEED}` (`$.speed`), set `net.if.get.speed["{#IFNAME}"]` to `discover: NO_DISCOVER` by default, and add an LLD override (`{#IFSPEED}` matching `^[0-9]+$` → `discover: DISCOVER`, `status: ENABLED`). Unplugged/virtual NICs never create a failing item; plugging in a cable automatically discovers and enables recording on the next `net.if.get` poll (3 min).
2. Set `error_handler: CUSTOM_VALUE` (`0`) on `JSONPATH $.speed` and add `IN_RANGE` (`0`..`''`, `error_handler: CUSTOM_VALUE`, `0`) before `MULTIPLIER 1000000` so an already-discovered interface cleanly drops to `0` bps when unplugged (and recovers from `Not supported` automatically) without triggering false "lower speed" alerts (`last(...)>0`).
3. Extend `{$NET.IF.IFNAME.NOT_MATCHES}` with `|^virbr[0-9]+$|^vnet[0-9]+$`.

## Test
- `git apply --check` passes on `release/8.0` (`linux` and `linux_active`).
- `python3 test_speed_minus1.py` verifies all 3 real cases: virtio VM (`<ABSENT>` / `-1`), unplugged→plugged physical NIC (`-1` → `1000` / `10000`), and libvirt exclusion (`virbr0`, `vnet2`).
