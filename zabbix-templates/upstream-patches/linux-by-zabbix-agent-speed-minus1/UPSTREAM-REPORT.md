# Upstream Bug Report — `Linux by Zabbix agent` / `Linux by Zabbix agent active` (Zabbix 8.0)

**Target repository**: `https://github.com/zabbix/zabbix` (`release/8.0`) / Zabbix Jira (`support.zabbix.com`, project `ZBX`)
**Affected files**:
- `templates/os/linux/template_os_linux.yaml`
- `templates/os/linux_active/template_os_linux_active.yaml`
**Patch file**: [`0001-linux-agent-discard-negative-speed-and-exclude-libvirt.patch`](./0001-linux-agent-discard-negative-speed-and-exclude-libvirt.patch)

---

## Summary

On Linux hosts with unplugged/down Ethernet interfaces (or virtual libvirt bridges `virbr*` / `vnet*`), the `Interface {#IFNAME}: Speed` item (`net.if.get.speed["{#IFNAME}"]`, and `vfs.file.contents["/sys/class/net/{#IFNAME}/speed"]` in 7.x) transitions to **Not supported** with:

```text
Value of type "double" is not suitable for value type "Numeric (unsigned)". Value "-1000000"
```

## Root Cause

1. Per the Linux kernel sysfs ABI (`Documentation/ABI/testing/sysfs-class-net`), `/sys/class/net/<iface>/speed` returns **`-1`** (`SPEED_UNKNOWN`) whenever the physical link is down or the driver cannot determine link speed.
2. In `template_os_linux.yaml` and `template_os_linux_active.yaml`, the `net.if.get.speed["{#IFNAME}"]` item prototype extracts `$.speed` and immediately applies `MULTIPLIER 1000000`, turning `-1` into `-1000000`, which fails validation on an `UNSIGNED` (`Numeric (unsigned)`) item.
3. Additionally, `{$NET.IF.IFNAME.NOT_MATCHES}` excludes Docker virtual interfaces (`veth*`, `docker*`, `br-*`) but does not exclude libvirt virtual bridges (`^virbr[0-9]+$`) or KVM/QEMU TAP interfaces (`^vnet[0-9]+$`).

## Proposed Fix

1. Add an `IN_RANGE` preprocessing step (`min: 0`, `max: ''`, `error_handler: DISCARD_VALUE`) **before** the `MULTIPLIER 1000000` step on `net.if.get.speed["{#IFNAME}"]` in both `template_os_linux.yaml` and `template_os_linux_active.yaml`, so unknown/down speeds (`-1`) are cleanly discarded instead of marking the item Not supported.
2. Extend `{$NET.IF.IFNAME.NOT_MATCHES}` with `|^virbr[0-9]+$|^vnet[0-9]+$`.

## Verification

- `git apply --check 0001-linux-agent-discard-negative-speed-and-exclude-libvirt.patch` passes cleanly on `release/8.0`.
- `python3 test_speed_minus1.py` verifies:
  - `{"speed": -1}` is discarded cleanly (`None`),
  - `{"speed": 1000}` yields `1000000000` bps,
  - `virbr0` and `vnet2` are excluded by `{$NET.IF.IFNAME.NOT_MATCHES}` while physical NICs (`eno1`, `ens5f4`) remain discovered.
