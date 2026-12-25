# Zabbix templates, extended alerts version

These templates are the ones of [`zabbix-templates/`](../zabbix-templates/) with **more alerts**: same items, same keys, same
macros, plus alerts for outages that the standard version collects data about, or could, without telling anyone.
Each folder has the same name as its standard version.

> **A host takes the standard version OR the extended alerts version of a template, never both.** Their item keys are the same,
> so Zabbix refuses the second one ("item already exists").

## Which version should I choose?

| Your situation | Version |
|---|---|
| You want graphs and a few sure alerts, and other templates already watch the host | Standard |
| The host is important: hypervisor, storage, server that others depend on | Extended alerts |
| You receive alerts on a phone and want to be told before users are | Extended alerts, notifying on *High* and above |
| Container that shares the kernel of a host that is already monitored | Standard (the kernel and hardware counters are those of the host) |
| Not sure | Extended alerts: every threshold is a macro, and an alert can be disabled on one host |

How severities are used in these templates:

| Severity | Meaning |
|---|---|
| Disaster | Data is unavailable and what depends on it is stopped: act now, before anything else |
| High | A service or data is lost or about to be: act now |
| Average | Something is broken or will break: act today |
| Warning | Unusual, worth a look |
| Information | A limit of the monitoring itself |

Each folder has a `COMPARISON.md` that lists every added alert with its severity, its threshold and the reason for it.

## Available templates

| Template | Added alerts | Comparison |
|---|---|---|
| [`cisco-sg300/`](cisco-sg300/) — Cisco SG300 by SNMP | 34 | [COMPARISON.md](cisco-sg300/COMPARISON.md) |
| [`dell-idrac6/`](dell-idrac6/) — Dell iDRAC6 by SNMP | 34 | [COMPARISON.md](dell-idrac6/COMPARISON.md) |
| [`docker-pcp/`](docker-pcp/) — Docker containers by PCP docker PMDA and Zabbix agent 2 (passive and active) | 16 | [COMPARISON.md](docker-pcp/COMPARISON.md) |
| [`linux-hw-gpu/`](linux-hw-gpu/) — Linux Workstation Hardware and AMD GPU by Zabbix agent | 35 | [COMPARISON.md](linux-hw-gpu/COMPARISON.md) |
| [`linux-kernel-hw/`](linux-kernel-hw/) — Linux Kernel and Hardware Telemetry by Zabbix agent (passive and active) | 34 | [COMPARISON.md](linux-kernel-hw/COMPARISON.md) |
| [`linux-pcp/`](linux-pcp/) — Linux PCP Telemetry by pcp2zabbix | 27 | [COMPARISON.md](linux-pcp/COMPARISON.md) |
| [`linux-pcp-atop/`](linux-pcp-atop/) — Linux atop-style Performance by PCP and Zabbix agent 2 (passive and active) | 35 | [COMPARISON.md](linux-pcp-atop/COMPARISON.md) |
| [`linux-workstation-pcp/`](linux-workstation-pcp/) — Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2 (passive and active) | 20 | [COMPARISON.md](linux-workstation-pcp/COMPARISON.md) |
| [`linux-zfs-nas/`](linux-zfs-nas/) — Linux ZFS Storage and File Services by Zabbix agent | 32 | [COMPARISON.md](linux-zfs-nas/COMPARISON.md) |
| [`linux-zfs-pcp/`](linux-zfs-pcp/) — Linux ZFS and Storage PCP Telemetry by Zabbix agent 2 | 29 | [COMPARISON.md](linux-zfs-pcp/COMPARISON.md) |
| [`mikrotik-mib/`](mikrotik-mib/) — MikroTik RouterOS by SNMP (MIKROTIK-MIB) | 43 | [COMPARISON.md](mikrotik-mib/COMPARISON.md) |
| [`nut/`](nut/) — NUT UPS by Zabbix agent | 28 | [COMPARISON.md](nut/COMPARISON.md) |
| [`nut-energy/`](nut-energy/) — NUT Energy and Cost by Zabbix agent | 12 | [COMPARISON.md](nut-energy/COMPARISON.md) |
| [`nvidia-gpu-pcp/`](nvidia-gpu-pcp/) — NVIDIA GPU by PCP nvidia-smi PMDA and Zabbix agent 2 (passive and active) | 13 | [COMPARISON.md](nvidia-gpu-pcp/COMPARISON.md) |
| [`qnap-qts/`](qnap-qts/) — QNAP QTS by SNMP (QTS-MIB) | 37 | [COMPARISON.md](qnap-qts/COMPARISON.md) |
| [`rmon/`](rmon/) — RMON by SNMP (RMON-MIB statistics group) | 16 | [COMPARISON.md](rmon/COMPARISON.md) |
| [`tplink-eap225-outdoor/`](tplink-eap225-outdoor/) — TP-Link EAP225-Outdoor by SNMP | 16 | [COMPARISON.md](tplink-eap225-outdoor/COMPARISON.md) |
| [`ubiquiti-airmax-ac/`](ubiquiti-airmax-ac/) — Ubiquiti airMAX AC by SNMP | 18 | [COMPARISON.md](ubiquiti-airmax-ac/COMPARISON.md) |
| [`xikestor-sks8300/`](xikestor-sks8300/) — XikeStor SKS8300 by SNMP | 24 | [COMPARISON.md](xikestor-sks8300/COMPARISON.md) |
| [`zabbix-server-pg-web/`](zabbix-server-pg-web/) — Zabbix Server PostgreSQL and Web by Zabbix agent | 44 | [COMPARISON.md](zabbix-server-pg-web/COMPARISON.md) |

## Move from one version to the other

The history is kept because the item keys are the same.

1. Import the template file of the version you want.
2. Open the host (*Data collection > Hosts*). In the *Templates* field, click **Unlink** next to the current version.
   Do **not** choose *Unlink and clear*: it deletes the items and their history.
3. In the same form, add the other version, then click *Update*. The existing items are attached to it with their history.
4. From extended to standard only: the added items, discovery rules and alerts stay on the host without a template. The macros
   they use leave with the template, so these items become *not supported*. Delete them by hand.
5. An alert whose expression was corrected in the extended version (listed in its `COMPARISON.md`) counts as a different alert:
   the one of the previous version also stays on the host without a template. Delete it by hand.

Macros set on the host keep their value. Many hosts can be changed at once with *Mass update > Link templates > Replace*,
without the *Clear when unlinking* box.

## For maintainers

An extended template is **generated from the standard one**, so a correction made in the standard version is taken over by
running the generator again.

```bash
python3 -B <name>/tools/generate_template.py          # write the YAML files
python3 -B tools/compare_versions.py                  # fail on any difference without a declared reason
python3 -B tools/test_compare_versions.py             # tests of that check
python3 -B ../zabbix-templates/tools/check_conformity.py .
bash <name>/tools/run_checks.sh --static-only

# Fire and recover every added alert on a disposable Zabbix server (rootless podman, no network)
tools/disposable-zabbix.sh up
tools/disposable-zabbix.sh run python3 -B tools/live_test.py <name>
tools/disposable-zabbix.sh run python3 -B tools/live_errors.py <name>   # unreadable values
tools/disposable-zabbix.sh run python3 -u -B tools/live_defaults.py <name>   # default macros, about 5 minutes per file
tools/disposable-zabbix.sh down
```

Play the live tests of the extended templates **one at a time**: several of them send one document per second and expect the server to
keep up. With six at once on one disposable server, `nut`, `dell-idrac6` and `linux-hw-gpu` reported false failures.

**`tools/live_defaults.py` must pass before a template is merged.** The other live tests shorten some macros, so they do not see a default
value that Zabbix refuses to evaluate: two alerts that could never fire were merged that way. This one changes no macro. On a host without data, with
its first values, then with 26 hours of history, no item may be unsupported and no alert may stay in the unknown state. "Waiting for data" is
normal and ends by itself. The alerts it lists as open come from values that never change: read them, but they are not errors.

- **Send values in the order of time.** After a value of now, older ones are not seen by functions such as `avg(1d:now-1h)`, which then answer
  "not enough data" although the values are in the database.
- **An open alert freezes the state of those that depend on it.** Zabbix does not record it until the first value after the open alert closes.
  An unknown state can thus be hidden, or remain although it has ended. The tool removes the dependencies from its copy.
- **Use a recent server.** Its caches fill up with the hosts of the previous tests. The tool stops when one is full. `ZBX_POD=<name>` in front of
  each command of `disposable-zabbix.sh` starts and uses another server.

With Docker instead of Podman, set `ENGINE=docker` for every command of `disposable-zabbix.sh`. The commands then run in a container of
the image `zbx-live-tools`, which sees this repository only; its recipe is at the top of the script.

`tools/live_standard.py` plays the **standard** templates in the same way. Each scenario reproduces a defect that was corrected:

```bash
export ENGINE=docker
tools/disposable-zabbix.sh run python3 -u -B tools/live_standard.py              # all scenarios, or name some: docker idrac
tools/disposable-zabbix.sh run python3 -u -B tools/live_standard.py --standard DIR docker     # same on another copy: must fail on the old one
tools/disposable-zabbix.sh run python3 -u -B tools/live_standard.py --previous DIR reimport   # old then new version: same item IDs, history kept
```

`DIR` is a copy of `zabbix-templates/` inside this repository, for example
`mkdir -p .cache/old && git archive <commit> zabbix-templates | tar x -C .cache/old` from the root.

To add a template:

1. Create `<name>/tools/generate_template.py` with the helpers of `tools/extend.py` (see `linux-kernel-hw/`). Prefer alerts on
   items that already exist; add an item only when an alert needs it.
2. Write the reason for every added or changed object in `<name>/differences.yaml`. Added alerts are not declared there: they
   must have a row in `COMPARISON.md`.
   `nodata()` must read an item that keeps its history: on a master item with `history: 0`, Zabbix 8.0 never evaluates it.
   An alert about a discovered object that disappears needs `enabled_lifetime_type: DISABLE_NEVER` on its discovery rule, with a
   bounded `lifetime`: by default Zabbix disables the object, and its alert, as soon as it is lost.
   JavaScript steps have no *Custom on fail*: Zabbix drops their `error_handler` at import without a word, and an error makes the
   item unsupported, which also mutes the alerts that read it with other items. Use `extend.script()`, which discards the value in
   a second step; `compare_versions.py` refuses the setting where Zabbix ignores it.
   Zabbix reads a recovery expression only once the problem expression is **false**. "3 times in 24h, closes after 6 quiet hours" thus needs both
   periods in the problem expression: `changecount(x,24h)>=3 and changecount(x,6h)>0`. Without the second part, the alert stays open for up to 24 hours;
   `compare_versions.py` refuses it.
3. Copy `COMPARISON.template.md` to `<name>/COMPARISON.md` and fill it in. The check reads the first two columns.
4. Write `<name>/tools/live_scenarios.py`: every added alert must fire once and recover.
   Add `UNREADABLE`, the values of a source that stops answering: no item may become unsupported (`tools/live_errors.py`).
   Optional: `defaults()`, the values that must open some alerts with the default macros, such as those that read trends (see `linux-pcp/`).
5. Run `tools/live_defaults.py`, which is required before the merge.

Rules for an added alert: it says what to do; it lasts long enough to ignore peaks; it recovers with a margin; one cause raises
one alert (dependencies); its threshold is a macro based on measured values; it has operational data and a `scope` tag.

License: MIT, see the `LICENSE` file of each folder.
