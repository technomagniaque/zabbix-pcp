"""Changes to ../../tools/live_test.py that an SNMP template with discovery and calculated items needs. SPDX-License-Identifier: MIT

SNMP and calculated items become trappers in the test copy; the hosts get an SNMP interface; the walks are pushed one clock at a time,
because the items of a trigger would otherwise not move at the same pace.
"""
import itertools
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import live_test  # noqa: E402

started: set[str] = set()
send, trapper_copy = live_test.push, live_test.trapper_copy


def copy_without_oid(doc):
    out, name = trapper_copy(doc)
    for i in out["zabbix_export"]["templates"][0]["items"]:
        if i.get("type") == "TRAP":
            i.pop("snmp_oid", None)
            i.pop("params", None)
    return out, name


def new_host(api, name, templates, macros=None, port=161):
    group = api("hostgroup.get", {"output": ["groupid"], "limit": 1})[0]
    return api("host.create", {
        "host": name, "groups": [group], "templates": [{"templateid": t} for t in templates],
        "macros": [{"macro": k, "value": v} for k, v in (macros or {}).items()],
        "interfaces": [{"main": 1, "useip": 1, "ip": "127.0.0.1", "dns": "", "type": 2, "port": "161",
                        "details": {"version": 2, "bulk": 1, "community": "{$SNMP_COMMUNITY}"}}]})["hostids"][0]


def push(api, host, values):
    if host not in started:  # the walk that feeds the discovery rule: older than the whole timeline
        started.add(host)
        send(api, host, [(time.time() - 40 * 86400, k, v) for _, k, v in values])
        return
    clocks = [list(part) for _, part in itertools.groupby(values, key=lambda v: v[0])]
    for before, part in zip([None, *clocks], clocks):
        send(api, host, part)
        if len(clocks) > 1:
            time.sleep(1 if before and part[0][0] - before[0][0] < 3600 else 0.25)


def install() -> None:
    live_test.COLLECTED = (*live_test.COLLECTED, "SNMP_AGENT", "CALCULATED")
    live_test.trapper_copy, live_test.push, live_test.Api.host = copy_without_oid, push, new_host
