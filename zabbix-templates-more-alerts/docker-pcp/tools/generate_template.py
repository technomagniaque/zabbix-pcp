#!/usr/bin/env python3
"""Build the extended alerts version of the Docker PCP templates from the standard ones (see ../../tools/extend.py).

    python3 -B tools/generate_template.py [--check]

Many containers only live for a few minutes (builds, tests). Alerts about lost containers therefore read values of the host, never the items
of a container: these are disabled as soon as it is removed, and a removed container must stay silent.
SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
import extend  # noqa: E402

VERSION = "7.0-1"
FILES = ["template_docker_pcp_agent2.yaml", "template_docker_pcp_agent2_active.yaml"]
FAST = "pcp.fetch[docker-fast]"
RULE = "pcp.discovery[docker.name]"
MISSING, FRESH, CHANGES = "pcp.docker.expected.missing", "pcp.docker.stats.fresh", "pcp.docker.containers.set"
C = "Docker [{#CONTAINER.SHORT_ID}]"

MACROS = [
    ("EXPECTED", "", "Exact names of the containers that must always run, separated by commas, for example 'web,db'. Empty: none. A container created again under the same name is accepted."),
    ("EXPECTED.TIME", "3m", "Time an expected container may be missing, for example while it is updated."),
    ("NONE.TIME", "3m", "Time without any running container before the alert, on a host where at least one always runs."),
    ("USUAL.WINDOW", "24h", "Period whose lowest number of running containers is the usual number, from the hourly trends. Write it in hours: Zabbix cannot evaluate days here."),
    ("FROZEN.TIME", "5m", "Time during which no counter moves before Docker is said not to answer. The PMDA needs 1 to 2 seconds per container to read them all: raise it above 100 containers."),
    ("STOPPED.MAX", "50", "Warning threshold for the stopped containers kept for 1 hour."),
    ("CHURN.WINDOW", "1d", "Period in which the containers created are counted."),
    ("CHURN.MAX", "50", "Warning threshold for the containers created within {$DOCKER.CHURN.WINDOW}, without the names ignored by {$DOCKER.NAME.NOT_MATCHES}."),
    ("FETCH.MAX", "800", "Warning threshold (ms) for the average duration of a collection over 10 minutes. Keep it under {$DOCKER.FAST.INTERVAL}."),
    ("GAPS.MIN.COUNT", "300", "Lowest number of fast samples expected in 10 minutes (600 at a 1s interval). Lower it if {$DOCKER.FAST.INTERVAL} is longer."),
    ("PMDA.CHANGES.MAX", "6", "Warning threshold for the number of times the docker PMDA stopped or came back within 1 hour."),
    ("LOOP.STARTS", "5", "High threshold for the number of times a container started within 15 minutes."),
    ("LOOP.MANY", "3", "High threshold for the number of containers that restart in a loop together."),
    ("PAUSED.LONG", "30m", "Time a container may stay paused before the Warning alert."),
    ("STATS.NODATA", "10m", "Time without statistics of a running container before the alert."),
    ("MAJFAULT.MAX", "50", "Warning threshold for the pages per second that a container reads back from disk, over 10 minutes. Accepts the container name as context."),
    ("MEM.GROWTH.STEP", "100M", "Growth of the lowest memory of a container from each period of 6 hours to the next, three times in a row, before the alert. Accepts the container name as context."),
    ("MEM.GROWTH.MIN", "1G", "Memory of a container under which its growth is not watched. Accepts the container name as context."),
]

READ = """
var d = JSON.parse(value), m = d.metrics || {};
var st = m['pmcd.agent.status'];
var ok = st && st.docker !== undefined ? Number(st.docker) === 0 : m['docker.control.timing'] !== undefined;
if (Number(d.pmcd_ok) !== 1 || !ok) throw 'docker PMDA unavailable';
"""
JS_MISSING = READ + """
var names = m['docker.name'] || {}, running = m['docker.running'] || {}, paused = m['docker.paused'] || {}, up = {};
Object.keys(names).forEach(function (id) {
    if (Number(running[id]) === 1 && !Number(paused[id])) up[String(names[id]).replace(/^\\//, '')] = 1;
});
var lost = '{$DOCKER.EXPECTED}'.split(',').map(function (n) { return n.trim(); }).filter(function (n) { return n && !up[n]; });
return lost.length ? lost.join(', ').slice(0, 250) : 'none';
"""
JS_FRESH = READ + """
var sys = m['docker.cpu_stats.system_cpu_usage'] || {}, running = m['docker.running'] || {};
if (Object.keys(sys).some(function (id) { return Number(sys[id]) > 0; })) return 1;
if (!Object.keys(running).some(function (id) { return Number(running[id]) === 1; })) throw 'no running container';
return 0;
"""
# The macro stands in a regular expression literal: a container name has no slash.
JS_SET = READ + """
var names = m['docker.name'] || {}, ignored = /(?:{$DOCKER.NAME.NOT_MATCHES})/, h = 5381;
Object.keys(names).sort().forEach(function (id) {
    if (ignored.test(String(names[id]).replace(/^\\//, ''))) return;
    for (var i = 0; i < 12; i++) h = (h * 33 + id.charCodeAt(i)) % 4294967296;
});
return h;
"""


def m(name: str, context: bool = False) -> str:
    return "{$DOCKER." + name + (':"{#CONTAINER.NAME}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("docker-pcp", filename)
    rule = next(r for r in x.tpl["discovery_rules"] if r["key"] == RULE)
    nodes = {i["key"]: i for i in x.tpl["items"] + rule["item_prototypes"]}
    last1, last2 = "{ITEM.LASTVALUE1}", "{ITEM.LASTVALUE2}"

    def standard(name: str) -> dict:
        return next(t for n in [*nodes.values(), rule, x.export] for t in n.get("triggers", []) + n.get("trigger_prototypes", []) if t["name"].endswith(name))

    # last() has no value on a host without any data, and the state of this alert was unknown; count(#1) says the same and gives 0. The
    # expression is also written in every dependency on this alert.
    def replace(node, old: str, new: str):
        if isinstance(node, dict):
            return {k: replace(v, old, new) for k, v in node.items()}
        if isinstance(node, list):
            return [replace(v, old, new) for v in node]
        return new if node == old else node

    stalled = standard("docker PMDA collector stalled or Docker daemon unreachable")["expression"]
    known_ok = re.sub(r"last\((/[^()]+?)\)=1", r'count(\1,#1,"eq",1)=1', stalled)
    if known_ok == stalled:
        raise ValueError("the standard alert about a stalled PMDA has changed")
    for part in (x.tpl, x.export):
        part |= {k: replace(v, stalled, known_ok) for k, v in part.items() if k != "templates"}
    rule = next(r for r in x.tpl["discovery_rules"] if r["key"] == RULE)
    nodes = {i["key"]: i for i in x.tpl["items"] + rule["item_prototypes"]}

    # --- corrections of values: see "Corrected values" in COMPARISON.md
    for item in x.tpl["items"]:
        steps = item.get("preprocessing", [])
        if len(steps) == 1 and steps[0]["type"] == "JAVASCRIPT":
            code = steps[0]["parameters"][0]
            for state in ("paused", "restarting"):
                code = code.replace(f"Number({state}[id]) === 1", f"Number({state}[id]) > 0")
            item["preprocessing"] = extend.script(code)
    for state in ("paused", "restarting"):
        nodes[f"docker.{state}[{{#PCP.INST}}]"]["preprocessing"].append({"type": "JAVASCRIPT", "parameters": ["return Number(value) > 0 ? 1 : 0;"]})

    def add_item(key: str, name: str, code: str, value_type: str, description: str, component: str, *steps: dict) -> None:
        nodes[key] = {"uuid": x.uid(f"item/{key}"), "name": name, "type": "DEPENDENT", "key": key, "value_type": value_type, "history": m("HISTORY.FAST"), "trends": "0",
                      "description": description, "master_item": {"key": FAST}, "preprocessing": [*extend.script(code), *steps],
                      "tags": [{"tag": "component", "value": component}, {"tag": "collector", "value": "pcp"}]}
        x.tpl["items"].append(nodes[key])

    def heartbeat(period: str) -> dict:
        return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [period]}

    add_item(MISSING, "Docker: Expected containers that do not run", JS_MISSING, "CHAR",
             "Names of {$DOCKER.EXPECTED} that are absent, stopped or paused; 'none' when all of them run. Follows the name, so a container created again is the same one.",
             "summary", heartbeat("10s"))
    add_item(FRESH, "Docker PCP: Counters are moving", JS_FRESH, "UNSIGNED",
             "1 when a counter moved since the previous sample, 0 when none did; no value without a running container. The PMDA reads the containers in turn, so 0 is usual between two rounds. When Docker stops, the PMDA repeats the last values for ever.",
             "health")
    add_item(CHANGES, "Docker: Fingerprint of the list of containers", JS_SET, "UNSIGNED",
             "A number that changes when a container is created or removed. The names ignored by {$DOCKER.NAME.NOT_MATCHES} are left out.",
             "summary", heartbeat(m("LLD.HEARTBEAT")))

    def r(key: str) -> str:
        if key not in nodes:
            raise KeyError(key)
        return x.ref(key)

    def c(metric: str) -> str:
        return r(f"docker.{metric}[{{#PCP.INST}}]")

    base = tuple(standard(n) for n in ("pmcd unreachable by Agent 2 plugin", "Collector stalled (no data from plugin)", "docker PMDA absent or inactive",
                                       "docker PMDA collector stalled or Docker daemon unreachable"))

    def alert(name: str, expression: str, priority: str, text: str, last: str, *, proto: bool = False, depends: tuple[dict, ...] = (), **kw) -> dict:
        t = x.trigger(name, expression, priority, text, opdata=last, depends=(*base, *depends), **kw)
        used = set(re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or "")))
        home = nodes[used.pop()] if len(used) == 1 else rule if proto else x.export
        home.setdefault("trigger_prototypes" if proto else "triggers", []).append(t)
        return t

    def silence(name: str, by: dict) -> None:
        """The standard alert ``name`` waits for the added one, more serious, about the same cause."""
        standard(name).setdefault("dependencies", []).append(extend.dependency(by))

    def filled(item: str, window: str) -> str:
        """The window is full: otherwise the first value after a start or a gap would stand for all of it."""
        return f"count({item},1m:now-{window})>0"

    running, restarting = r("pcp.docker.containers.running"), r("pcp.docker.containers.restarting")
    usual = m("USUAL.WINDOW")
    # Without it, the trend functions make the state of the alert unknown on a host monitored for less than that period.
    known = f"trendcount({running},1h:now/h-{usual})>0"

    # --- the host
    alert(f"Docker: Expected container does not run (for {m('EXPECTED.TIME')})",
          f'last({r(MISSING)})<>"none" and count({r(MISSING)},{m("EXPECTED.TIME")},"eq","none")=0 and {filled(r(MISSING), m("EXPECTED.TIME"))}', "HIGH",
          "A container listed in {$DOCKER.EXPECTED} is absent, stopped or paused: its service is down. Look at 'docker ps -a' and 'docker logs NAME', then start it again ('docker start NAME' or 'docker compose up -d'). If it was removed on purpose, take its name out of the macro.",
          f"Not running: {last1}", recovery=f'last({r(MISSING)})="none" and count({r(MISSING)},1m,"ne","none")=0')
    none = alert(f"Docker: No container runs any more (for {m('NONE.TIME')})",
                 f"max({running},{m('NONE.TIME')})=0 and {filled(running, m('NONE.TIME'))} and {known} and trendmin({running},{usual}:now/h-1h)>0", "HIGH",
                 "At least one container was always running on this host over the last {$DOCKER.USUAL.WINDOW}, and none is left. Docker was probably restarted and the containers have no restart policy, or they were all stopped. Look at 'systemctl status docker' and 'docker ps -a', then start them. A host that only runs short-lived containers does not raise this alert.",
                 f"Running: {last1}", recovery=f"min({running},2m)>0", manual_close=True)
    alert("Docker: Fewer containers run than usual (for 10m)",
          f"max({running},10m)<trendmin({running},{usual}:now/h-1h) and {filled(running, '10m')} and {known}", "WARNING",
          "Fewer containers run than at any moment of the last {$DOCKER.USUAL.WINDOW}: a permanent container is gone. Short-lived containers do not count, since they were not always there. Look at 'docker ps -a'. If it was removed on purpose, close the problem; it closes by itself after a day.",
          f"Running: {last1}", recovery=f"trendcount({running},{usual}:now/h-{usual})=0 or min({running},5m)>=trendmin({running},{usual}:now/h-{usual})", manual_close=True, depends=(none,))
    many = alert(f"Docker: Several containers restart in a loop (>={m('LOOP.MANY')} for 10m)",
                 f"avg({restarting},10m)>={m('LOOP.MANY')} and {filled(restarting, '10m')}", "HIGH",
                 "Several containers fail and start again without end, so the cause is probably common: full disk, lost network or volume, missing image or database. Look at 'df -h', 'docker ps -a' and the logs of one of them ('docker logs NAME').",
                 f"Restarting: {last1}", recovery=f"max({restarting},5m)<{m('LOOP.MANY')}")
    alert(f"Docker: The daemon no longer answers, values are frozen (for {m('FROZEN.TIME')})",
          f"max({r(FRESH)},{m('FROZEN.TIME')})=0 and {filled(r(FRESH), m('FROZEN.TIME'))}", "HIGH",
          "No counter of any container has moved: the PMDA repeats the last values that Docker gave, so every graph and every other alert of this template is blind. Look at 'systemctl status docker' and 'docker ps'. If Docker answers, restart the PMDA ('systemctl restart pmcd').",
          f"Counters moving: {last1}", recovery=f"max({r(FRESH)},2m)=1")
    alert(f"Docker: Stopped containers pile up (>{m('STOPPED.MAX')} for 1h)",
          f"min({r('pcp.docker.containers.stopped')},1h)>{m('STOPPED.MAX')} and {filled(r('pcp.docker.containers.stopped'), '1h')}", "WARNING",
          "Finished containers are kept with their disk space, and each of them keeps 33 items on the Zabbix server. Start the short-lived ones with 'docker run --rm'. 'docker ps -a --filter status=exited' lists them; 'docker container prune' deletes them all for good.",
          f"Stopped: {last1}", scope="capacity", recovery=f"max({r('pcp.docker.containers.stopped')},10m)<={m('STOPPED.MAX')}*0.8")
    alert(f"Docker: Many short-lived containers are monitored (>{m('CHURN.MAX')} in {m('CHURN.WINDOW')})",
          f"countunique({r(CHANGES)},{m('CHURN.WINDOW')})>{m('CHURN.MAX')}", "WARNING",
          "Containers come and go quickly, and each of them adds 33 items to the Zabbix server until {$DOCKER.LLD.LIFETIME} after its end. In large numbers they can fill its configuration cache and stop it. Give {$DOCKER.NAME.NOT_MATCHES} the names of the build and test containers, for example '^(build-|[a-z]+_[a-z]+[0-9]?$)'.",
          "Limit: {$DOCKER.CHURN.MAX}", scope="capacity", recovery=f"countunique({r(CHANGES)},{m('CHURN.WINDOW')})<{m('CHURN.MAX')}*0.8")
    alert("Docker: Version has changed", f"countunique({r('docker.version')},1h)>1", "INFO",
          "The Docker engine was updated within the last hour. The update restarts the daemon, and the containers too unless 'live-restore' is on: this explains the restarts seen at the same time.",
          f"Version: {last1}", scope="notice", manual_close=True)
    fetch, pmcd, present = r("pcp.docker.collector.fetch_ms"), r("pcp.docker.collector.pmcd.ok"), r("pcp.docker.pmda.present")
    alert(f"Docker PCP: Collection is slow (>{m('FETCH.MAX')}ms on average for 10m)", f"avg({fetch},10m)>{m('FETCH.MAX')} and {filled(fetch, '10m')}", "WARNING",
          "Reading the metrics takes nearly as long as the interval between two readings, so samples are about to be lost. The host is overloaded or pmcd is slow: look at its load and at 'pmcd' in 'top', or use a longer {$DOCKER.FAST.INTERVAL}.",
          f"Last: {last1}", scope="performance", recovery=f"avg({fetch},10m)<{m('FETCH.MAX')}*0.8")
    alert(f"Docker PCP: Data arrives with gaps (<{m('GAPS.MIN.COUNT')} samples in 10m)",
          f"count({pmcd},10m)<{m('GAPS.MIN.COUNT')} and {filled(pmcd, '10m')}", "WARNING",
          "Many samples are missing, so short incidents are not seen. Look at the load of the host, at the log of Zabbix agent 2 and at the network. With {$DOCKER.FAST.INTERVAL} above 1s, lower {$DOCKER.GAPS.MIN.COUNT}.",
          "Limit: {$DOCKER.GAPS.MIN.COUNT}", scope="performance", recovery=f"count({pmcd},10m)>{m('GAPS.MIN.COUNT')}*1.2")
    alert(f"Docker PCP: docker PMDA stops again and again (>={m('PMDA.CHANGES.MAX')} changes in 1h)", f"changecount({present},1h)>={m('PMDA.CHANGES.MAX')} and changecount({present},30m)>0", "WARNING",
          "The part of PCP that reads Docker fails and comes back. Each time, the values of the containers are missing for a while. Read its log in /var/log/pcp/pmcd/docker.log and update PCP.",
          f"Present: {last1}", recovery=f"changecount({present},30m)=0")

    # --- each container; nothing here may sound because a container ends
    pid, state, up = c("pid"), c("restarting"), c("running")
    loop = alert(f"{C}: {{#CONTAINER.NAME}} restarts in a loop",
                 f'(countunique({pid},15m,"gt",0)>={m("LOOP.STARTS")} or avg({state},10m)>=0.5) and {filled(state, "10m")}', "HIGH",
                 "The container fails and Docker starts it again without end: its service does not work, although Docker shows it as running. Read 'docker logs {#CONTAINER.NAME}' and the exit code in 'docker ps -a', then correct the cause; 'docker stop {#CONTAINER.NAME}' ends the loop.",
                 f"PID: {last1}, restarting: {last2}", proto=True, recovery=f'countunique({pid},15m,"gt",0)<=2 and max({state},10m)=0', depends=(many,))
    silence("Container restarted or restarting", loop)
    long_pause = alert(f"{C}: {{#CONTAINER.NAME}} was left paused (for {m('PAUSED.LONG')})",
                       f"min({c('paused')},{m('PAUSED.LONG')})=1 and {filled(c('paused'), m('PAUSED.LONG'))}", "WARNING",
                       "The container is frozen: it keeps its memory and its connections but answers nothing. A pause is meant to be short, for a backup for example, and was probably forgotten. Resume it with 'docker unpause {#CONTAINER.NAME}'.",
                       f"Paused: {last1}", proto=True)
    silence("Container is paused", long_pause)
    usage = c("memory_stats.usage")
    alert(f"{C}: Statistics of {{#CONTAINER.NAME}} no longer arrive",
          f"min({up},{m('STATS.NODATA')})=1 and {filled(up, m('STATS.NODATA'))} and nodata({usage},{m('STATS.NODATA')})=1", "WARNING",
          "The container runs but its memory and processor values are missing, so the alerts about them are blind. Compare with 'docker stats --no-stream {#CONTAINER.NAME}'. If Docker gives values, restart the PMDA ('systemctl restart pmcd').",
          f"Running: {last1}", proto=True)
    fault = c("memory_stats.stats.pgmajfault")
    limit = m("MAJFAULT.MAX", True)
    alert(f"{C}: {{#CONTAINER.NAME}} reads its memory back from disk (>{limit}/s for 10m)", f"avg({fault},10m)>{limit} and {filled(fault, '10m')}", "WARNING",
          "The container lacks memory: the kernel drops parts of its programs and files, and must read them again from disk at once, which slows it down a lot. Compare its memory with its limit ('docker stats {#CONTAINER.NAME}'), then raise the limit or reduce what it does.",
          f"Last: {last1}", proto=True, scope="performance", recovery=f"avg({fault},10m)<{limit}*0.5", depends=(standard("Memory usage critical (>{$DOCKER.MEM.CRIT}%)"),))
    anon = [c("memory_stats.stats.active_anon"), c("memory_stats.stats.inactive_anon")]

    def lowest(shift: str) -> str:
        return "(" + "+".join(f"trendmin({a},6h:now/h{shift})" for a in anon) + ")"

    step, periods = m("MEM.GROWTH.STEP", True), ["", "-6h", "-12h", "-18h"]
    alert(f"{C}: Memory of {{#CONTAINER.NAME}} grows without stopping",
          f"last({anon[0]})+last({anon[1]})>{m('MEM.GROWTH.MIN', True)} and trendcount({anon[0]},1h:now/h-23h)>0 and "
          + " and ".join(f"{lowest(a)}>{lowest(b)}+{step}" for a, b in zip(periods, periods[1:])), "WARNING",
          "For 24 hours, the memory that the programs of this container never give back has been higher in each period of 6 hours than in the one before. This is what a memory leak looks like. Restart the container at a quiet time, look for an update, and give it a memory limit so that it cannot take all the memory of the host.",
          f"Active: {last1}, inactive: {last2}", proto=True, scope="capacity", manual_close=True)

    x.tpl["macros"] += [{"macro": m(n), **({"value": v} if v else {}), "description": d} for n, v, d in MACROS]
    # Disabled items still use the configuration cache (measured: about 50 KiB for each removed container); only their deletion frees it.
    lifetime = next(i for i in x.tpl["macros"] if i["macro"] == m("LLD.LIFETIME"))
    lifetime |= {"value": "1d", "description": "Time before the items of a removed container are deleted with their history. They are disabled at once, but use the configuration cache of the server until then."}
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] += (
        "\n\nExtended alerts version: same items and same keys, more alerts. Link this version OR the standard one to a host, never both (duplicate keys).\n"
        "Set {$DOCKER.EXPECTED} to the containers that must always run, and {$DOCKER.NAME.NOT_MATCHES} to the short-lived ones to ignore.\n"
        "A container that ends and is removed raises no alert.")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
