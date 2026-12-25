#!/usr/bin/env python3
"""Play the corrected defects of the standard templates on a disposable Zabbix server (see disposable-zabbix.sh).

    ../tools/disposable-zabbix.sh run python3 -u -B ../tools/live_standard.py [--standard DIR] [SCENARIO ...]

``--standard`` names another copy of ``zabbix-templates/``, such as the previous version: every scenario must fail there.
Each scenario feeds a copy of the template whose collecting items are trappers, and returns the list of what went wrong.
``reimport`` also imports the previous version (``--previous DIR``) then the current one on the same host: no item may change
its ID, which is what keeps the history.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import live_errors as le  # noqa: E402  (new UUIDs at each run)
import live_test as lt  # noqa: E402

STANDARD = lt.cv.STANDARD
le.STAMP = str(time.time_ns())  # several runs may start within the same second
lt.COLLECTED = (*lt.COLLECTED, "SNMP_AGENT", "SNMP_TRAP")  # the test copies must not poll anything by themselves
SEEN: dict[str, object] = {}


def scenarios_of(name: str):
    """live_scenarios.py of the extended version, for its documents."""
    if name not in SEEN:
        for module in ("generate_template", "live_scenarios"):
            sys.modules.pop(module, None)
        path = lt.cv.MORE / name / "tools" / "live_scenarios.py"
        spec = importlib.util.spec_from_file_location("live_scenarios", path)
        SEEN[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(SEEN[name])
    return SEEN[name]


def load(api: lt.Api, text: str, name: str) -> str:
    """Two imports at the same time collide in the database of Zabbix: try again."""
    for _ in range(5):
        try:
            return api.load(text, name)
        except RuntimeError as error:
            if "Database error" not in str(error):
                raise
            time.sleep(3)
    return api.load(text, name)


class Host:
    def __init__(self, api: lt.Api, folder: str, filename: str, macros: dict | None = None) -> None:
        self.api = api
        doc = yaml.safe_load((STANDARD / folder / filename).read_text(encoding="utf-8"))
        old = doc["zabbix_export"]["templates"][0]["template"]
        doc = lt.extend._rename(doc, old, f"{old} {le.STAMP}")
        copy, name = lt.trapper_copy(doc)
        tpl = copy["zabbix_export"]["templates"][0]
        for node in tpl["items"] + [p for r in tpl.get("discovery_rules", []) for p in [r, *r["item_prototypes"]]]:
            node.pop("snmp_oid", None)
        self.name = f"std-{folder}-{time.time_ns()}"
        self.id = api.host(self.name, [load(api, lt.extend.render(copy), name)], macros)
        time.sleep(12)  # configuration cache of the disposable server: 5s

    def push(self, *values: tuple, clock: float | None = None) -> None:
        lt.push(self.api, self.name, [(clock or time.time(), k, v) for k, v in values])

    def feed(self, seconds: float, document) -> None:
        """One document per second, as the collectors do."""
        end = time.time() + seconds
        while time.time() < end:
            self.push(*document())
            time.sleep(1)

    def open(self) -> set[str]:
        return {p["name"] for p in self.api("problem.get", {"hostids": self.id, "output": ["name"]})}

    def wait(self, name: str, opened: bool, timeout: int) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if any(name in p for p in self.open()) == opened:
                return True
            time.sleep(2)
        return False

    def problems(self, name: str) -> int:
        events = self.api("event.get", {"hostids": self.id, "source": 0, "object": 0, "value": 1, "output": ["name"]})
        return sum(name in e["name"] for e in events)

    def items(self, text: str) -> list[dict]:
        return self.api("item.get", {"hostids": self.id, "search": {"key_": text}, "output": ["key_", "itemid", "status", "state", "value_type"]})

    def count(self, item: dict, since: float) -> int:
        return int(self.api("history.get", {"itemids": item["itemid"], "history": item["value_type"], "time_from": int(since), "countOutput": True}))


def silence(api, folder: str, filename: str, macros: dict, feeds: dict[str, tuple]) -> list[str]:
    """``feeds`` = {alert: (master key, document)}. Every source speaks, stops, then speaks again."""
    h, errors = Host(api, folder, filename, macros), []

    def all_documents():
        return [(key, document()) for key, document in feeds.values()]

    h.feed(20, all_documents)
    errors += [f"open while data arrives: {a}" for a in feeds if any(a in p for p in h.open())]
    # An alert that depends on another one is not raised while that one is open: silence the last source alone first.
    for alert, (key, _) in reversed(feeds.items()):
        end, opened = time.time() + 100, False
        while time.time() < end and not opened:
            h.push(*[(k, d()) for k, d in feeds.values() if k != key])
            opened = any(alert in p for p in h.open())
            time.sleep(1)
        if not opened:
            errors.append(f"never opens without data: {alert}")
        h.feed(15, all_documents)
        if not h.wait(alert, False, 45):
            errors.append(f"stays open after the return of the data: {alert}")
    return errors


def nodata_kernel(api, filename="template_linux_kernel_hw_zabbix_agent.yaml") -> list[str]:
    sc = scenarios_of("linux-kernel-hw")
    return silence(api, "linux-kernel-hw", filename, {"{$LKH.NODATA.SLOW}": "40s", "{$LKH.HEARTBEAT}": "5s"}, {
        "No fast telemetry data": ("linux.telemetry[fast]", lambda: sc.fast({})), "No slow telemetry data": ("linux.telemetry[slow]", sc.slow)})


def nodata_kernel_active(api) -> list[str]:
    return nodata_kernel(api, "template_linux_kernel_hw_zabbix_agent_active.yaml")


def nodata_zfs(api) -> list[str]:
    sc = scenarios_of("linux-zfs-nas")
    return silence(api, "linux-zfs-nas", "template_linux_zfs_nas_zabbix_agent.yaml", {"{$LZFS.NODATA.SLOW}": "40s", "{$LZFS.HEARTBEAT}": "5s"}, {
        "No fast data from agent": ("nas.telemetry[fast]", sc.fast), "No slow data from agent": ("nas.telemetry[slow]", sc.slow)})


def nodata_pg(api) -> list[str]:
    sc = scenarios_of("zabbix-server-pg-web")
    return silence(api, "zabbix-server-pg-web", "template_zabbix_server_pg_web_zabbix_agent.yaml", {},
                   {"No data from collector": (sc.g.MASTER, lambda: sc.exporter(time.time()))})


def hw_gpu(api) -> list[str]:
    """Start of the computer, collector stopped, computer switched off, then a frozen collector."""
    sc = scenarios_of("linux-hw-gpu")
    master, exists, mtime = (f'vfs.file.{k}' for k in ('contents["{$LHW.EXPORTER.FILE}"]', 'exists["{$LHW.EXPORTER.FILE}"]', 'time["{$LHW.EXPORTER.FILE}",modify]'))
    macros = {"{$LHW.COLLECTOR.TIME}": "1m", "{$LHW.EXPORTER.FILE}": "/run/linux-hw-gpu-exporter/state.json"}
    h, errors, stalled, silent = Host(api, "linux-hw-gpu", "template_linux_hw_gpu_zabbix_agent.yaml", macros), [], "sequence stalled", "No data from collector"
    has_exists = bool(h.items("vfs.file.exists"))
    agent = lambda present: [(exists, present)] if has_exists else []  # noqa: E731

    def document(frozen: float | None = None):
        now = time.time()
        return [(master, json.dumps(sc.base(frozen or now))), (mtime, int(now)), *agent(1)]

    h.push(*document())
    time.sleep(6)
    h.feed(80, document)
    if h.problems(stalled):
        errors.append(f"false alert at the start: {stalled}")
    time.sleep(75)  # switched off: nobody answers
    if h.problems(silent):
        errors.append(f"open for a computer that is switched off: {silent}")
    before = h.problems(stalled)
    h.push(*document())
    time.sleep(6)
    h.feed(75, document)
    if h.problems(stalled) > before:
        errors.append(f"false alert at the second start: {stalled}")
    if has_exists:
        for _ in range(9):  # the agent answers, the collector does not
            h.push(*agent(0))
            time.sleep(10)
    else:
        time.sleep(90)
    if not h.wait(silent, True, 20):
        errors.append(f"never opens for a stopped collector: {silent}")
    h.feed(15, document)
    if not h.wait(silent, False, 40):
        errors.append(f"stays open after the return of the collector: {silent}")
    h.feed(80, document)
    frozen, count = time.time(), h.problems(stalled)
    h.feed(150, lambda: document(frozen))
    if h.problems(stalled) != count + 1:
        errors.append(f"{h.problems(stalled) - count} alert(s) for a frozen collector, expected 1: {stalled}")
    h.feed(15, document)
    if not h.wait(stalled, False, 30):
        errors.append(f"stays open after the return of the collector: {stalled}")
    return errors + [f"unsupported {u}" for u in lt.unsupported(api, h.id)]


def pg_stalled(api) -> list[str]:
    """Start of the server, a cut shorter and one longer than the window, then a frozen exporter."""
    sc, name = scenarios_of("zabbix-server-pg-web"), "Collector sequence stalled"
    h, errors = Host(api, "zabbix-server-pg-web", "template_zabbix_server_pg_web_zabbix_agent.yaml"), []

    def document():
        return [(sc.g.MASTER, sc.exporter(time.time()))]

    for step, cut in (("start", 0), ("cut of 20s", 20), ("cut of 45s", 45)):
        time.sleep(cut)
        before = h.problems(name)
        h.push(*document())
        time.sleep(5)
        h.feed(40, document)
        if h.problems(name) != before:
            errors.append(f"false alert, {step}: {name}")
    before, frozen = h.problems(name), document()
    h.feed(50, lambda: frozen)
    if h.problems(name) != before + 1:
        errors.append(f"{h.problems(name) - before} alert(s) for a frozen exporter, expected 1")
    h.feed(10, document)
    if not h.wait(name, False, 20):
        errors.append(f"stays open after the return: {name}")
    return errors


WEB, BUILD, FAST = "a" * 64, "b" * 64, "pcp.fetch[docker-fast]"


def fetch(names: dict[str, str], status: int = 0) -> str:
    """Document of the PCP plugin; a metric without any instance is left out."""
    metrics = {"docker.name": names, **{f"docker.{k}": dict.fromkeys(names, v) for k, v in {
        "running": 1, "paused": 0, "restarting": 0, "pid": 7, "cpu_stats.cpu_usage.total_usage": 5e8, "cpu_stats.system_cpu_usage": 4e9}.items()}}
    metrics = {k: v for k, v in metrics.items() if v} if status == 0 else {}
    return json.dumps({"pmcd_ok": 1, "metrics": metrics | {"pmcd.agent.status": {"docker": status}, "docker.control.timing": 1}})


def docker(api, filename="template_docker_pcp_agent2.yaml") -> list[str]:
    """A build container that comes, goes and comes back, a PMDA that stops, then names to ignore."""
    errors = []
    h = Host(api, "docker-pcp", filename)
    rule = api("discoveryrule.get", {"hostids": h.id, "output": ["type"]})[0]
    separate = rule["type"] != "18"  # previous version: the discovery is its own request

    def document(names: dict, status: int = 0):
        def values():
            found = [{"{#PCP.INST}": i, "{#PCP.INST_ID}": 0, "{#PCP.METRIC}": "docker.name"} for i in names]
            return [(FAST, fetch(names, status))] + ([("pcp.discovery[docker.name]", json.dumps(found))] if separate else [])
        return values

    def state(inst: str) -> tuple[int, int]:
        items = h.items(inst)
        return len(items), sum(i["status"] == "0" for i in items)

    both, web = document({WEB: "/web", BUILD: "build-one"}), document({WEB: "/web"})
    h.feed(20, both)
    total, _ = state(BUILD)
    if not total or state(BUILD) != state(WEB):
        errors.append(f"not discovered: {state(WEB)}, {state(BUILD)}")
    h.feed(20, web)
    if state(BUILD) != (total, 0):
        errors.append(f"removed container: {state(BUILD)[1]} of {total} items still enabled")
    since = time.time()
    h.feed(20, web)
    for item in h.items(f"host_pct[{BUILD}"):
        n = h.count(item, since)
        if n:
            errors.append(f"removed container: {n} zeros stored in 20s by {item['key_'][:30]}")
    if not h.count(h.items(f"host_pct[{WEB}")[0], since):
        errors.append("the living container has no CPU value any more")
    h.feed(20, document({}, status=1))
    if state(WEB)[1] != total:
        errors.append(f"PMDA stopped: the containers are taken for removed ones: {state(WEB)}")
    h.feed(15, both)
    if state(BUILD) != (total, total):
        errors.append(f"container back: {state(BUILD)} items enabled, expected {total}")
    h.feed(15, document({}))
    if not separate and state(WEB) != (total, 0):
        errors.append(f"last container removed: {state(WEB)[1]} items still enabled")
    errors += [f"unsupported {u}" for u in lt.unsupported(api, h.id)]
    for value, expected in (("^build-", (total, 0)), ("^$", (total, total)), ("", (0, 0))):
        h = Host(api, "docker-pcp", filename, {"{$DOCKER.NAME.NOT_MATCHES}": value})
        h.feed(20, both)
        got = state(WEB)[0], state(BUILD)[0]
        if got != expected:
            errors.append(f"names ignored with {value!r}: {got} items (web, build), expected {expected}")
    return errors


def docker_active(api) -> list[str]:
    return docker(api, "template_docker_pcp_agent2_active.yaml")


def docker_states(api, filename="template_docker_pcp_agent2.yaml") -> list[str]:
    """Default macros: a host without data, a pause and a restart as the PMDA gives them (2 and 4), pmcd then the PMDA stopped, Docker stopped."""
    errors, slow = [], "pcp.fetch[docker-slow]"
    paused, restarted, frozen = "Container is paused", "Container restarted or restarting", "The daemon no longer answers"
    h = Host(api, "docker-pcp", filename)

    def unknown(step: str) -> list[str]:
        triggers = api("trigger.get", {"hostids": h.id, "output": ["description", "state", "error"]})
        return [f"{step}: unknown state: {t['description']}: {t['error']}" for t in triggers if t["state"] == "1"]

    def document(status: int = 0, pmcd: int = 1, **change):
        def values():
            d = json.loads(fetch({WEB: "/web", BUILD: "/db"}, status))
            for metric, value in change.items():
                d["metrics"]["docker.cpu_stats.system_cpu_usage" if metric == "cpu" else f"docker.{metric}"] = dict.fromkeys((WEB, BUILD), 0) | value
            if not pmcd:
                d = {"pmcd_ok": 0, "metrics": {}}
            return [(FAST, json.dumps(d)), (slow, json.dumps({"pmcd_ok": pmcd, "metrics": {"docker.version": "29.0"} if pmcd else {}}))]
        return values

    def number(key: str) -> str:
        return api("item.get", {"hostids": h.id, "filter": {"key_": key}, "output": ["lastvalue"]})[0]["lastvalue"]

    time.sleep(75)  # nodata() is evaluated every 30s, with windows of 30s and 90s
    errors += unknown("no data")
    h.feed(45, document())
    errors += unknown("running") + [f"open while all is well: {p}" for p in h.open()]
    h.feed(45, document(paused={WEB: 2}))
    if not any(paused in p for p in h.open()):
        errors.append("never opens for a paused container")
    if number("pcp.docker.containers.paused") != "1":
        errors.append(f"paused containers: {number('pcp.docker.containers.paused')}, expected 1")
    h.feed(10, document(restarting={WEB: 4}))
    if not any(restarted in p for p in h.open()):
        errors.append("never opens for a restarting container")
    if any(paused in p for p in h.open()):
        errors.append("stays open after the pause")
    if number("pcp.docker.containers.restarting") != "1":
        errors.append(f"restarting containers: {number('pcp.docker.containers.restarting')}, expected 1")
    for step, doc in (("pmcd stopped", document(pmcd=0)), ("PMDA stopped", document(status=1))):
        h.feed(8, doc)
        errors += [f"{step}: unsupported: {u}" for u in lt.unsupported(api, h.id)]
    h.feed(320, document(running={}, cpu={}, pid={}))  # nothing runs: no counter moves, and nothing is wrong with Docker
    if h.problems(frozen):
        errors.append("opens although no container runs")
    if any(restarted in p for p in h.open()):
        errors.append("stays open after the restart")
    h.feed(30, document())
    h.feed(330, document(cpu={}))  # Docker stopped: the PMDA repeats its last values, so no counter moves
    if not any(frozen in p for p in h.open()):
        errors.append("never opens when Docker stops")
    h.feed(15, document())
    if any(frozen in p for p in h.open()):
        errors.append("stays open after the return of Docker")
    return errors + unknown("end")


def docker_states_active(api) -> list[str]:
    return docker_states(api, "template_docker_pcp_agent2_active.yaml")


def idrac(api) -> list[str]:
    """The controller restarts, then its clock is set: sysUpTime (centiseconds) jumps 409 days ahead."""
    errors, name = [], "Controller has been restarted"
    h = Host(api, "dell-idrac6", "template_dell_idrac6_snmp.yaml")
    engine, sysup = "dell.server.net.uptime[snmpEngineTime]", "dell.server.hw.uptime[sysUpTime]"
    h.push((engine, 40 * 86400), (sysup, 40 * 8640000))
    if h.wait(name, True, 15):
        errors.append(f"open without a restart: {name}")
    h.push((engine, 120), (sysup, 409 * 8640000))
    if not h.wait(name, True, 20):
        errors.append(f"never opens after a restart: {name}")
    h.push((engine, 900), (sysup, 409 * 8640000))
    if not h.wait(name, False, 20):
        errors.append(f"stays open: {name}")
    return errors


def scripts(api) -> list[str]:
    """Values that a script cannot read are discarded: the item must not become unsupported."""
    nut, pg = scenarios_of("nut"), scenarios_of("zabbix-server-pg-web")
    walk = "\n".join((".1.3.6.1.2.1.16.1.1.1.2.7 = OID: .1.3.6.1.2.1.2.2.1.1.7", ".1.3.6.1.2.1.16.1.1.1.21.7 = INTEGER: 1",
                      ".1.3.6.1.2.1.31.1.1.1.1.7 = STRING: \"gi7\"", ".1.3.6.1.2.1.31.1.1.1.15.7 = Gauge32: 1000"))
    gpu = {"nvidiasmi.gpu.name": {"gpu0": "GPU"}, "nvidiasmi.gpu.uuid": {"gpu0": "GPU-1"}, "nvidiasmi.gpu.index": {"gpu0": 0}}
    nvidia = ([(k, json.dumps({"pmcd_ok": 1, "metrics": gpu})) for k in ("pcp.fetch[nvidiasmi-slow]", "pcp.fetch[nvidiasmi-fast]")],
              [("pcp.fetch[nvidiasmi-fast]", json.dumps({"pmcd_ok": 1, "metrics": gpu}))], "nvidiasmi.gpu.memory.used.pct")
    atop = ([], [("pcp.fetch[atop-fast]", '{"pmcd_ok":1,"metrics":{}}'), ("pcp.fetch[atop-slow]", "not JSON")], "pcp.atop.")
    # folder, files, (discovery, unreadable values, keys to look at)
    cases = [("linux-pcp-atop", "template_linux_pcp_atop_agent2.yaml", *atop), ("linux-pcp-atop", "template_linux_pcp_atop_agent2_active.yaml", *atop),
             ("nvidia-gpu-pcp", "template_nvidia_gpu_pcp_agent2.yaml", *nvidia), ("nvidia-gpu-pcp", "template_nvidia_gpu_pcp_agent2_active.yaml", *nvidia),
             ("rmon", "template_rmon_snmp.yaml", [("rmon.ether.control.get", walk)],
              [("rmon.ether.stats.get", ".1.3.6.1.2.1.16.1.1.1.4.7 = Counter32: 5")], "rmon.ether.errors.rate"),
             ("nut", "template_nut_ups_zabbix_agent.yaml", list(nut.DISCOVERY.items()), nut.UNREADABLE, "nut."),
             ("zabbix-server-pg-web", "template_zabbix_server_pg_web_zabbix_agent.yaml", [], pg.UNREADABLE, "zbxpg.pg.cache")]
    errors = []
    for folder, filename, discovery, unreadable, keys in cases:
        doc = yaml.safe_load((STANDARD / folder / filename).read_text(encoding="utf-8"))
        old = doc["zabbix_export"]["templates"][0]["template"]
        doc = lt.extend._rename(doc, old, f"{old} read back {le.STAMP}")
        tpl = doc["zabbix_export"]["templates"][0]
        tpl["name"] = tpl["template"]
        errors += [f"{filename}: {e}" for e in le.dropped_handlers(api, tpl, load(api, lt.extend.render(doc), tpl["template"]))]
        h = Host(api, folder, filename)
        if discovery:
            h.push(*discovery)
            lt.wait("discovery", lambda: h.items(keys))
            time.sleep(15)
        elif not h.items(keys):
            errors.append(f"{filename}: no item {keys}")
        for key, value in unreadable:
            h.push((key, value))
            time.sleep(4)
            errors += [f"{filename}: unsupported: {u}" for u in lt.unsupported(api, h.id)]
    return sorted(set(errors))


SCENARIOS = {f.__name__: f for f in (nodata_kernel, nodata_kernel_active, nodata_zfs, nodata_pg, hw_gpu, pg_stalled, docker, docker_active, docker_states, docker_states_active, idrac, scripts)}


def reimport(api, previous: Path) -> list[str]:
    errors = []
    for new in sorted(STANDARD.glob("*/template_*.yaml")):
        old = previous / new.relative_to(STANDARD)
        if not old.is_file() or old.read_bytes() == new.read_bytes():
            continue
        texts = [p.read_text(encoding="utf-8") for p in (old, new)]
        name = yaml.safe_load(texts[0])["zabbix_export"]["templates"][0]["template"]
        face = {"main": 1, "useip": 1, "ip": "127.0.0.1", "dns": ""}
        hostid = api("host.create", {
            "host": f"reimport-{new.stem}-{le.STAMP}", "groups": [api("hostgroup.get", {"output": ["groupid"], "limit": 1})[0]],
            "templates": [{"templateid": api.load(texts[0], name)}], "status": 1,  # disabled: nothing is polled
            "interfaces": [{**face, "type": 1, "port": "10050"},
                           {**face, "type": 2, "port": "161", "details": {"version": 2, "community": "public"}}]})["hostids"][0]

        def ids() -> dict:
            get = {"hostids": hostid, "output": ["key_"]}
            items = api("item.get", get) + api("discoveryrule.get", get) + api("itemprototype.get", get)
            return {i["key_"]: i["itemid"] for i in items}

        def triggers() -> list[str]:
            get = {"hostids": hostid, "output": ["description"]}
            return sorted(t["description"] for t in api("trigger.get", get) + api("triggerprototype.get", get))

        first, alerts = ids(), triggers()
        api.load(texts[1], name)
        now, after = ids(), triggers()
        changed = [k for k in first if now.get(k) != first[k]]
        double = sorted({t for t in after if after.count(t) > alerts.count(t) and t in alerts})
        print(f"  {new.name}: {len(first)} IDs before, {len(changed)} changed; added items: {sorted(set(now) - set(first))}; "
              f"alerts {len(alerts)} -> {len(after)}, present twice: {double}")
        errors += [f"{new.name}: ID changed: {k}" for k in changed] + [f"{new.name}: alert present twice: {t}" for t in double]
    return errors


def main() -> int:
    global STANDARD
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario", nargs="*", help=", ".join([*SCENARIOS, "reimport"]))
    ap.add_argument("--standard", type=Path, default=STANDARD)
    ap.add_argument("--previous", type=Path, help="previous version of zabbix-templates/, for reimport")
    args = ap.parse_args()
    STANDARD = args.standard.resolve()
    api, failed = lt.Api(), 0
    for name in args.scenario or SCENARIOS:
        errors = reimport(api, args.previous.resolve()) if name == "reimport" else SCENARIOS[name](api)
        print(f"{'FAIL' if errors else 'OK'} {name}")
        for e in errors:
            print("  -", e)
        failed += bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
