#!/usr/bin/env python3
"""Generate the "extended alerts" version of the Zabbix Server PostgreSQL and Web template.

Starts from ../../zabbix-templates/zabbix-server-pg-web/ (never modified) and adds alerts, plus the
items they need. Every threshold and window is a {$ZBXPG.*} macro.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
import extend  # noqa: E402

FILES = ["template_zabbix_server_pg_web_zabbix_agent.yaml"]
VERSION = "7.0-1"
MASTER = 'vfs.file.contents["{$ZBXPG.EXPORTER.FILE}"]'
SEQ = "zbxpg.exporter.seq"
STATS = "zabbix[stats,{$ZBXPG.SERVER.HOST},{$ZBXPG.SERVER.PORT}]"
QUEUE = "zabbix[stats,{$ZBXPG.SERVER.HOST},{$ZBXPG.SERVER.PORT},queue,10m]"
FREE, PFREE = ('vfs.fs.size["{$ZBXPG.DATA.PATH}",%s]' % m for m in ("free", "pfree"))
WEB = 'web.page.regexp["{$ZBXPG.WEB.URL}",,,"{$ZBXPG.WEB.PATTERN}"]'
CERT = 'web.certificate.get["{$ZBXPG.CERT.HOST}",{$ZBXPG.CERT.PORT}]'
MINUTE = "{$ZBXPG.INTERVAL.SERVER}"

MACROS = [
    ("INTERVAL.SERVER", "1m", "Polling interval of the internal statistics of Zabbix, the web page and the free disk space."),
    ("SERVER.HOST", "127.0.0.1", "Address of the Zabbix server, seen from the server that monitors this host. StatsAllowedIP must allow the latter."),
    ("SERVER.PORT", "10051", "Port of the Zabbix server."),
    ("NODATA.SERVER", "5m", "Window without internal statistics of Zabbix before raising a HIGH trigger."),
    ("NODATA.HEALTH", "10m", "Window without the extended fields of the exporter before saying so."),
    ("CACHE.MAX.HIGH", "85", "High threshold (%) for the configuration, trend and history index caches."),
    ("CACHE.FULL.TIME.HIGH", "1d", "High threshold for the estimated time before the configuration or trend cache is full."),
    ("CACHE.FULL.TIME.AVG", "7d", "Average threshold for the estimated time before the configuration or trend cache is full."),
    ("CACHE.HISTORY.MAX.HIGH", "50", "High threshold (%) for the history write cache over 5m."),
    ("LOST.MAX", "15m", "High threshold for the time during which Zabbix stored nothing."),
    ("RESTARTS.MAX", "3", "High threshold for the starts of the Zabbix server within 1h."),
    ("VALUES.MIN.PCT", "20", "Average threshold (%) for the values processed over 15m, compared with the previous day."),
    ("QUEUE.MAX", "100", "Average threshold for the items late by more than 10 minutes."),
    ("PREPROC.QUEUE.MAX", "50000", "Average threshold for the values waiting for preprocessing over 10m."),
    ("BUSY.MAX", "90", "Average threshold (%) for the busiest type of Zabbix process over 15m."),
    ("BUSY.IGNORE", "^housekeeper$", "Regex of the Zabbix process types that may stay busy for a long time."),
    ("ITEMS.GROWTH.MAX", "10", "Warning threshold (%) for the increase of the number of monitored items within 24h."),
    ("ITEMS.GROWTH.MIN", "1000", "Smallest increase of the number of monitored items that is reported."),
    ("UNSUPPORTED.RISE.MAX", "100", "Warning threshold for the items that became not supported within 1h."),
    ("DATA.PATH", "/var/lib", "Any path on the file system of the database that the agent can reach. /var/lib suits hosts where PostgreSQL has no file system of its own."),
    ("DISK.MIN.HIGH", "5", "High threshold (%) for the free space on the file system of the database."),
    ("DISK.FULL.TIME.HIGH", "7d", "High threshold for the estimated time before the file system of the database is full."),
    ("DISK.FULL.TIME.AVG", "30d", "Average threshold for the estimated time before the file system of the database is full."),
    ("WEB.URL", "http://127.0.0.1/", "Login page of the Zabbix web interface, seen from the agent."),
    ("WEB.PATTERN", "name=.password.", "Regex that the login page contains only when PHP and the database answer."),
    ("CERT.HOST", "", "Name of the HTTPS site whose certificate is checked (Zabbix agent 2 only). Empty: not checked."),
    ("CERT.PORT", "443", "Port of the HTTPS site."),
    ("CERT.DAYS.WARN", "21d", "Warning threshold for the time before the certificate expires."),
    ("CERT.DAYS.HIGH", "7d", "High threshold for the time before the certificate expires."),
    ("PG.CONNS.PCT.HIGH", "90", "High threshold (%) for the connections in use, all databases, compared with those that ordinary users may open."),
    ("PG.LOCK.MAX", "5m", "Average threshold for the longest wait for a lock."),
    ("PG.XACT.MAX", "2h", "Warning threshold for the oldest transaction. Must be longer than a backup with pg_dump."),
    ("PG.IDLE_XACT.MAX", "30m", "Average threshold for a transaction left open by a session that does nothing."),
    ("PG.XID.PCT.AVG", "40", "Average threshold (%) for the transaction identifiers used before wraparound."),
    ("PG.XID.PCT.HIGH", "75", "High threshold (%) for the transaction identifiers used before wraparound."),
    ("TSDB.LATE.MAX", "1h", "Average threshold for the delay of a TimescaleDB background job."),
    ("TSDB.COMPRESS.LAG.MAX", "2d", "Average threshold for the delay of compression."),
    ("TSDB.RETENTION.LAG.MAX", "3d", "Warning threshold for history kept longer than the housekeeping settings of Zabbix."),
    ("SVC.RESTARTS.MAX", "5", "High threshold for the automatic restarts of a service within 1h."),
]

JS_BUSY = """var p = JSON.parse(value).data.process || {}, ignore = new RegExp('{$ZBXPG.BUSY.IGNORE}'), out = {max: 0, names: ''}, names = [];
Object.keys(p).sort().forEach(function (n) {
    var busy = p[n].busy ? Number(p[n].busy.avg) : 0;
    if (ignore.test(n)) {
        return;
    }
    out.max = Math.max(out.max, busy);
    if (busy > Number('{$ZBXPG.BUSY.MAX}')) {
        names.push(n);
    }
});
out.names = names.join(', ') || 'none';
return JSON.stringify(out);"""
JS_STATS = """var a = JSON.parse(value);
if (a.response !== 'success') {
    throw a.info || 'no statistics';
}
return value;"""
JS_CLOCK = """var d = JSON.parse(value).data;
return d.boottime + d.uptime;"""
JS_QUEUE = """var a = value.charAt(0) === '{' ? JSON.parse(value).queue : value;
if (a === undefined || isNaN(a)) {
    throw 'no queue in the answer';
}
return a;"""
JS_JOBS = """var jobs = JSON.parse(value).jobs || {};
return JSON.stringify(Object.keys(jobs).sort().map(function (n) {
    return {'{#ZBXPG.JOB}': n, '{#ZBXPG.JOB.MAX_AGE}': String(jobs[n].max_age)};
}));"""


def js(code: str) -> dict:
    return {"type": "JAVASCRIPT", "parameters": [code]}


def path(expr: str, discard: bool = False) -> dict:
    return {"type": "JSONPATH", "parameters": [expr]} | ({"error_handler": "DISCARD_VALUE"} if discard else {})


HEARTBEAT = {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$ZBXPG.HEARTBEAT}"]}
HOURLY = {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$ZBXPG.LLD.HEARTBEAT}"]}


def fix_nodata(x: extend.Extended) -> None:
    """nodata() needs an item that keeps its history; the master item keeps none (history: 0).

    Zabbix 8.0 then answers "item history is disabled" and the alert never fires.
    """
    def walk(node):
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node.replace(f"nodata({x.ref(MASTER)},", f"nodata({x.ref(SEQ)},") if isinstance(node, str) else node

    fixed = walk(x.export)
    x.export.clear()
    x.export.update(fixed)
    x.tpl = x.export["templates"][0]
    x.item(SEQ)["triggers"] += x.item(MASTER).pop("triggers")


def build(filename: str) -> dict:
    x = extend.Extended(ROOT.name, filename)
    fix_nodata(x)
    r = x.ref
    items = x.tpl["items"]
    multi: list[dict] = []  # triggers that read several items

    def item(key, name, description, component, *steps, master=None, delay=MINUTE, itype=None, unit="", kind="", triggers=(), tags=(), proto=False):
        i = {"uuid": x.uid(f"item/{key}"), "name": name}
        i |= {"type": "DEPENDENT", "key": key, "delay": "0"} if master else {**({"type": itype} if itype else x.agent_type()), "key": key, "delay": delay}
        i |= {"history": "{$ZBXPG.HISTORY.SLOW}", "trends": "0" if kind == "CHAR" else "{$ZBXPG.TRENDS}"}
        if kind:
            i["value_type"] = kind
        if unit:
            i["units"] = unit
        i["description"] = description
        if steps:
            i["preprocessing"] = list(steps)
        if master:
            i["master_item"] = {"key": master}
        i["tags"] = [{"tag": "component", "value": component}, *tags]
        if triggers:
            i["trigger_prototypes" if proto else "triggers"] = list(triggers)
        return i

    def named(t: dict, key: str) -> dict:
        """Put a text value in the event name, hence in the notification."""
        out = {}
        for k, v in t.items():
            out[k] = v
            if k == "name":
                out["event_name"] = f"{v}: {{?last(/{{HOST.HOST}}/{key})}}"
        return out

    # ------------------------------------------------ Zabbix server: internal statistics, nothing to install
    items.append({
        "uuid": x.uid("item/stats"), "name": "Zabbix server: Get internal statistics", "type": "INTERNAL", "key": STATS, "delay": MINUTE,
        "history": "0", "trends": "0", "value_type": "TEXT",
        "description": "Caches, processes and counters of the Zabbix server (request zabbix.stats). StatsAllowedIP in zabbix_server.conf must allow the server that monitors this host; 127.0.0.1 is allowed in the file of the packages, not in the official container images.",
        "preprocessing": [js(JS_STATS)], "tags": [{"tag": "component", "value": "raw"}]})

    def stat(key, expr, name, description, *steps, component="zabbix", beat=HEARTBEAT, **kw):
        first = js(expr) if "return" in expr else path(f"$.data.{expr}")
        items.append(item(f"zbxpg.server.{key}", name, description, component, first, *steps, *([beat] if beat else []), master=STATS, **kw))

    def s(key: str) -> str:
        return r(f"zbxpg.server.{key}")

    clock, up, boot = s("clock"), s("uptime"), s("boottime")
    silent = x.trigger(
        "Zabbix server: No internal statistics for {$ZBXPG.NODATA.SERVER}", f"nodata({clock},{{$ZBXPG.NODATA.SERVER}})=1", "HIGH",
        "The Zabbix server at {$ZBXPG.SERVER.HOST} does not answer. If another Zabbix server raised this alert, that server is down: read 'journalctl -u zabbix-server' and /var/log/zabbix/zabbix_server.log. If it was raised by the server itself, the server runs but refuses the request: add 127.0.0.1 to StatsAllowedIP in zabbix_server.conf; until then its caches are not watched.",
        opdata="Last answer: {ITEM.LASTVALUE1}")
    lost = x.trigger(
        "Zabbix server: Nothing was stored for more than {$ZBXPG.LOST.MAX}", f"last({clock})-last({clock},#2)>{{$ZBXPG.LOST.MAX}}", "HIGH",
        "Zabbix was stopped, or stored nothing, and has just come back: no host was monitored in the meantime and no alert could be sent. Look for the cause in /var/log/zabbix/zabbix_server.log ('out of memory' means that a cache is too small), 'journalctl -u zabbix-server -u postgresql' and 'journalctl -k' (process killed for lack of memory). Closes after about one hour without another interruption.",
        opdata="Back at: {ITEM.LASTVALUE1}", recovery=f"count({clock},1h)>=50", manual_close=True)
    stat("clock", JS_CLOCK, "Zabbix server: Time of the last statistics", "Clock of the Zabbix server when it answered. A jump shows how long nothing was stored.",
         beat=None, unit="unixtime", triggers=[silent, lost])
    loop = x.trigger(
        "Zabbix server: Restarts again and again (>={$ZBXPG.RESTARTS.MAX} in 1h)", f"changecount({boot},1h)>={{$ZBXPG.RESTARTS.MAX}}", "HIGH",
        "The Zabbix server stops by itself and systemd starts it again. Read the last lines before each stop in /var/log/zabbix/zabbix_server.log: 'out of memory' names the cache to raise in zabbix_server.conf. A server that stops before it can store anything does not show here, but in \"Nothing was stored\" once it is back.",
        opdata="Started: {ITEM.LASTVALUE1}")
    stat("boottime", "boottime", "Zabbix server: Start time", "Time at which the Zabbix server was started.", unit="unixtime", triggers=[loop])
    stat("uptime", "uptime", "Zabbix server: Uptime", "Time since the Zabbix server was started.", beat=None, unit="uptime")
    multi.append(x.trigger(
        "Zabbix server: Has been restarted",
        f"last({up})<10m and last({clock})-last({clock},#2)<={{$ZBXPG.LOST.MAX}} and changecount({boot},1h)<{{$ZBXPG.RESTARTS.MAX}}", "WARNING",
        "The Zabbix server started less than 10 minutes ago. If nobody restarted it, read /var/log/zabbix/zabbix_server.log and 'journalctl -u zabbix-server'.",
        opdata="Uptime: {ITEM.LASTVALUE1}", scope="notice", manual_close=True, recovery=f"last({up})>=10m", depends=(lost, loop)))

    # --- caches. The server stops when the configuration or trend cache is full.
    def forecast(subject, windows, key, limit, macro, texts, below, guard="", release="", depends=(), opdata=""):
        """Two levels of the estimated time before a value reaches a limit; a day of data is needed first.

        Every estimate ("windows") must agree to open; one of them above the threshold is enough to close. The two levels, and the
        alert on the level itself ("below" is false when it is due), exclude each other: a dependency does not always hold back an
        alert that becomes true at the same time.
        """
        estimates = [f"timeleft({key},{w},{limit})" for w in windows]
        made: list[dict] = []
        for level, prio in (("HIGH", "HIGH"), ("AVG", "AVERAGE")):
            m = f"{{$ZBXPG.{macro}.{level}}}"
            near = " and ".join(f"{e}>=0 and {e}<{m}" for e in estimates)
            above = " and (" + " or ".join(f"{e}>={{$ZBXPG.{macro}.HIGH}}" for e in estimates) + ")" if made else ""
            made.append(x.trigger(f"{subject} full in less than {m} at the current pace", f"count({key},1h:now-1d)>0 and {below}{guard} and {near}{above}", prio, texts[level],
                                  opdata=opdata, scope="capacity", recovery=" or ".join(f"{e}>{m}*1.3" for e in estimates) + release, depends=(*depends, *made)))
        return made

    def cache(key, field, label, parameter, stops, what, ahead):
        k = s(f"cache.{key}")
        full = x.trigger(
            f"Zabbix server: {label} cache is almost full (>{{$ZBXPG.CACHE.MAX.HIGH}}%)", f"min({k},3m)>{{$ZBXPG.CACHE.MAX.HIGH}}", "HIGH",
            f"{stops} Raise {parameter} in zabbix_server.conf now, then restart zabbix-server (about one minute without monitoring). {what}",
            opdata="Used: {ITEM.LASTVALUE1}", scope="capacity", recovery=f"max({k},3m)<{{$ZBXPG.CACHE.MAX.HIGH}}*0.9")
        text = {"HIGH": f"At the pace of the last 24 hours, this cache is full within a day. {stops} Raise {parameter} in zabbix_server.conf and restart zabbix-server today. {what}",
                "AVG": f"At the pace of the last 24 hours, this cache is full within days. {stops} {what} Otherwise raise {parameter} in zabbix_server.conf."}
        # The line fitted over 24 hours keeps going up for hours after the cache was enlarged: a drop closes the alert at once. A shorter
        # line would close it as well, but also during every quiet night, with the cache still nearly full.
        dropped = f"last({k})<max({k},1d)*0.9"
        after = forecast(f"Zabbix server: {label} cache", ("1d",), k, 100, "CACHE.FULL.TIME", text, f"last({k})<={{$ZBXPG.CACHE.MAX.HIGH}}", depends=(full,), opdata="Used: {ITEM.LASTVALUE1}",
                         guard=f" and last({k})>=max({k},1d)*0.9", release=f" or {dropped}") if ahead else []
        stat(f"cache.{key}", f"{field}.pused", f"Zabbix server: {label} cache, used", f"Used part of the cache set by {parameter}.", unit="%", kind="FLOAT",
             beat=None, triggers=[full, *after])

    grown = "Then look for what adds items: a discovery rule that keeps short-lived objects (containers, interfaces) is the usual cause."
    cache("config", "rcache", "Configuration", "CacheSize", "When this cache is full, the Zabbix server stops and cannot start again: nothing is monitored any more.", grown, True)
    cache("trend", "wcache.trend", "Trend", "TrendCacheSize", "When this cache is full, the Zabbix server stops.", grown, True)
    cache("index", "wcache.index", "History index", "HistoryIndexCacheSize", "When this cache is full, the Zabbix server can no longer accept values.", "It grows with the number of items and when the database is slow.", False)
    hist = s("cache.history")
    stat("cache.history", "wcache.history.pused", "Zabbix server: History write cache, used", "Used part of the cache set by HistoryCacheSize: values that wait to be written to the database.",
         unit="%", kind="FLOAT", beat=None, triggers=[x.trigger(
             "Zabbix server: Values wait to be written to the database (>{$ZBXPG.CACHE.HISTORY.MAX.HIGH}% for 5m)", f"min({hist},5m)>{{$ZBXPG.CACHE.HISTORY.MAX.HIGH}}", "HIGH",
             "The database does not keep up. When this cache is full, collection stops. Look for a slow disk ('iostat -x 5'), blocked queries (pg_stat_activity) or a running backup, and for 'slow query' in /var/log/zabbix/zabbix_server.log. Raising HistoryCacheSize only gains time.",
             opdata="Used: {ITEM.LASTVALUE1}", scope="performance", recovery=f"max({hist},5m)<{{$ZBXPG.CACHE.HISTORY.MAX.HIGH}}*0.5")])
    mode = s("vcache.mode")
    stat("vcache.mode", "vcache.cache.mode", "Zabbix server: Value cache mode", "0 in normal operation, 1 when the value cache is too small (low memory mode).", triggers=[x.trigger(
        "Zabbix server: Value cache is too small (low memory mode)", f"min({mode},10m)=1", "WARNING",
        "Triggers and graphs read the database instead of memory, so the whole server slows down. Raise ValueCacheSize in zabbix_server.conf and restart zabbix-server.",
        opdata="Mode: {ITEM.LASTVALUE1}", scope="performance")])

    # --- work
    rate = s("values.rate")
    stat("values.rate", "wcache.values.all", "Zabbix server: Values processed/s", "Values received and processed per second, all hosts.", {"type": "CHANGE_PER_SECOND"}, kind="FLOAT", beat=None, triggers=[x.trigger(
        "Zabbix server: Receives far fewer values than usual (<{$ZBXPG.VALUES.MIN.PCT}% of the previous day)",
        f"count({rate},1h:now-1d)>0 and count({rate},15m)>=10 and avg({rate},15m)*100<avg({rate},1d:now-1h)*{{$ZBXPG.VALUES.MIN.PCT}}", "AVERAGE",
        "Most of the collection stopped while the server itself runs: agents or proxies unreachable, network cut, pollers stuck. Look at the hosts whose availability icon is red and at Reports > Queue. If hosts were removed on purpose, close the alert by hand.",
        opdata="Values/s: {ITEM.LASTVALUE1}", manual_close=True, recovery=f"avg({rate},15m)*100>avg({rate},1d:now-1h)*{{$ZBXPG.VALUES.MIN.PCT}}*1.5")])
    items.append(item(QUEUE, "Zabbix server: Items late by more than 10 minutes", "Number of items that wait to be collected for more than 10 minutes.", "zabbix",
                      js(JS_QUEUE), HEARTBEAT, itype="INTERNAL", triggers=[x.trigger(
                          "Zabbix server: Many items are late (>{$ZBXPG.QUEUE.MAX} for 10m)", f"min({r(QUEUE)},10m)>{{$ZBXPG.QUEUE.MAX}}", "AVERAGE",
                          "Values no longer arrive on time, so alerts are late or missing. Reports > Queue tells which type of item or which proxy is late: raise the matching Start...Pollers parameter, or repair the host that does not answer.",
                          opdata="Late items: {ITEM.LASTVALUE1}", scope="performance", recovery=f"max({r(QUEUE)},10m)<{{$ZBXPG.QUEUE.MAX}}*0.8")]))
    pre = s("preproc.queue")
    stat("preproc.queue", "preprocessing_queue", "Zabbix server: Values waiting for preprocessing", "Values that wait for a preprocessing worker.", triggers=[x.trigger(
        "Zabbix server: Preprocessing does not keep up (>{$ZBXPG.PREPROC.QUEUE.MAX} values for 10m)", f"min({pre},10m)>{{$ZBXPG.PREPROC.QUEUE.MAX}}", "AVERAGE",
        "Values pile up in memory before they are stored; the server may end up killed for lack of memory. Raise StartPreprocessors, and look for a heavy JavaScript step or a master item with very many dependent items.",
        opdata="Waiting: {ITEM.LASTVALUE1}", scope="performance", recovery=f"max({pre},10m)<{{$ZBXPG.PREPROC.QUEUE.MAX}}*0.5")])
    items.append({
        "uuid": x.uid("item/zbxpg.server.busy"), "name": "Zabbix server: Busiest processes", "type": "DEPENDENT", "key": "zbxpg.server.busy", "delay": "0",
        "history": "0", "trends": "0", "value_type": "TEXT", "description": "Busiest type of process and names of the saturated ones, computed from the internal statistics.",
        "preprocessing": [js(JS_BUSY)], "master_item": {"key": STATS}, "tags": [{"tag": "component", "value": "raw"}]})
    busy = s("busy.max")
    items.append(item("zbxpg.server.busy.max", "Zabbix server: Busiest type of process", "Highest average load among the types of Zabbix processes, except {$ZBXPG.BUSY.IGNORE}.", "zabbix",
                      path("$.max"), master="zbxpg.server.busy", unit="%", kind="FLOAT", triggers=[named(x.trigger(
                          "Zabbix server: Processes are saturated (>{$ZBXPG.BUSY.MAX}% for 15m)", f"min({busy},15m)>{{$ZBXPG.BUSY.MAX}}", "AVERAGE",
                          "A type of Zabbix process works without a pause, so what it does is late. Raise its Start... parameter in zabbix_server.conf; for 'history syncer', the database is too slow: more processes rarely help.",
                          opdata="Load: {ITEM.LASTVALUE1}", scope="performance", recovery=f"max({busy},5m)<{{$ZBXPG.BUSY.MAX}}*0.8"), "zbxpg.server.busy.names")]))
    items.append(item("zbxpg.server.busy.names", "Zabbix server: Saturated processes", "Types of Zabbix processes above {$ZBXPG.BUSY.MAX}% load, or \"none\".", "zabbix",
                      path("$.names"), HEARTBEAT, master="zbxpg.server.busy", kind="CHAR"))
    count, uns = s("items"), s("items.unsupported")
    stat("items", "items", "Zabbix server: Monitored items", "Number of enabled items on monitored hosts.", triggers=[x.trigger(
        "Zabbix server: Unusual increase of the number of items (>{$ZBXPG.ITEMS.GROWTH.MAX}% in 24h)",
        f"last({count})-min({count},1d)>{{$ZBXPG.ITEMS.GROWTH.MIN}} and (last({count})-min({count},1d))*100>min({count},1d)*{{$ZBXPG.ITEMS.GROWTH.MAX}}", "WARNING",
        "A discovery rule probably adds short-lived objects (containers, network interfaces, sessions). They fill the configuration cache and the disk. Find the host with the most items under Data collection > Hosts, then filter the rule or shorten its 'Delete lost resources' period. After a host or template was added on purpose, close the alert by hand.",
        opdata="Items: {ITEM.LASTVALUE1}", scope="capacity", manual_close=True)])
    stat("items.unsupported", "items_unsupported", "Zabbix server: Items not supported", "Number of enabled items that return an error.", triggers=[x.trigger(
        "Zabbix server: Many items stopped working (>{$ZBXPG.UNSUPPORTED.RISE.MAX} in 1h)", f"last({uns})-min({uns},1h)>{{$ZBXPG.UNSUPPORTED.RISE.MAX}}", "WARNING",
        "Many items became not supported at the same time: an agent plugin, a collector, a permission or a template changed. Filter Data collection > Items by state 'Not supported' and read the errors. The alerts based on these items are blind.",
        opdata="Not supported: {ITEM.LASTVALUE1}", manual_close=True)])

    # ------------------------------------------------ disk of the database, web interface: native agent keys
    free, pfree = r(FREE), r(PFREE)
    low = x.trigger(
        "PostgreSQL: Disk of the database is almost full (<{$ZBXPG.DISK.MIN.HIGH}%)", f"max({pfree},3m)<{{$ZBXPG.DISK.MIN.HIGH}}", "HIGH",
        "PostgreSQL stops when it can no longer write, and Zabbix with it. Free space now: old backups or logs on the same disk ('du -xh / | sort -h | tail'), or extend the disk. Never delete files inside the data directory by hand.",
        opdata="Free: {ITEM.LASTVALUE1}", scope="capacity", recovery=f"min({pfree},3m)>{{$ZBXPG.DISK.MIN.HIGH}}*1.25")
    items.append(item(PFREE, "PostgreSQL: Disk of the database, free space in percent", "Free part of the file system that holds {$ZBXPG.DATA.PATH}.", "storage", unit="%", kind="FLOAT", triggers=[low]))
    items.append(item(FREE, "PostgreSQL: Disk of the database, free space", "Free space on the file system that holds {$ZBXPG.DATA.PATH}.", "storage", unit="B"))
    # Two days follow freed space within hours, and still smooth out a nightly backup.
    multi.extend(forecast(
        "PostgreSQL: Disk of the database", ("7d", "2d"), free, 0, "DISK.FULL.TIME", {
            "HIGH": "At the pace of the last 7 days, confirmed by the last 2 days, PostgreSQL will soon be unable to write and Zabbix will stop. Free space now: backups kept on the same disk, logs, or shorter history in Administration > Housekeeping.",
            "AVG": "At the pace of the last 7 days, confirmed by the last 2 days, the disk will be full within weeks. Check that TimescaleDB compression works, move the backups to another disk, shorten the history or extend the disk."},
        f"last({pfree})>={{$ZBXPG.DISK.MIN.HIGH}}", depends=(low,), opdata="Free: {ITEM.LASTVALUE1}"))
    web = r(WEB)
    down = x.trigger(
        "Zabbix web interface does not answer", f"max({web},5m)=0 and max({web},7d)=1", "HIGH",
        "The login page {$ZBXPG.WEB.URL} no longer shows its form: nobody can look at the alerts. Check nginx or Apache, php-fpm ('systemctl status nginx php-fpm') and their logs. A web server that answers without the form means that PHP or its database connection fails.",
        opdata="Answers: {ITEM.LASTVALUE1}", recovery=f"last({web})=1")
    items.append(item(WEB, "Zabbix web interface: Login page works", "1 when the login page contains {$ZBXPG.WEB.PATTERN}, 0 otherwise. The form is only shown when the web server, PHP and the database answer.", "web",
                      {"type": "CHECK_NOT_SUPPORTED", "parameters": ["-1"], "error_handler": "CUSTOM_VALUE", "error_handler_params": "0"},
                      js("return value === '' || value === '0' ? 0 : 1;"), HEARTBEAT, triggers=[down, x.trigger(
                          "Zabbix web interface is not monitored (no login page at {$ZBXPG.WEB.URL})", f"max({web},10m)=0 and max({web},7d)=0", "INFO",
                          "The login page was never seen at this address. Set {$ZBXPG.WEB.URL} on the host (for example http://127.0.0.1/zabbix/), and {$ZBXPG.WEB.PATTERN} if the page was changed. If the web interface runs on another host, disable this item.",
                          opdata="Answers: {ITEM.LASTVALUE1}", scope="notice", manual_close=True)]))
    cert = r(CERT)
    soon = x.trigger(
        "Web certificate expires in less than {$ZBXPG.CERT.DAYS.HIGH}", f"count({cert},#1)>0 and last({cert})-now()<{{$ZBXPG.CERT.DAYS.HIGH}}", "HIGH",
        "Browsers and API clients will refuse the site {$ZBXPG.CERT.HOST}, or already do. Renew the certificate now, reload the web server, and find out why the automatic renewal did not work.",
        opdata="Expires: {ITEM.LASTVALUE1}", scope="notice")
    items.append(item(CERT, "Zabbix web interface: Certificate expiry", "End of validity of the certificate of {$ZBXPG.CERT.HOST}. Zabbix agent 2 only; no value while the macro is empty.", "web",
                      {"type": "CHECK_NOT_SUPPORTED", "parameters": ["-1"], "error_handler": "DISCARD_VALUE"}, path("$.x509.not_after.timestamp"), delay="1h", unit="unixtime", triggers=[soon, x.trigger(
                          "Web certificate expires in less than {$ZBXPG.CERT.DAYS.WARN}", f"count({cert},#1)>0 and last({cert})-now()<{{$ZBXPG.CERT.DAYS.WARN}} and last({cert})-now()>={{$ZBXPG.CERT.DAYS.HIGH}}", "WARNING",
                          "An automatic renewal normally happens earlier than this. Check its timer and log (certbot, acme.sh) or renew the certificate by hand.",
                          opdata="Expires: {ITEM.LASTVALUE1}", scope="notice", depends=(soon,))]))

    # ------------------------------------------------ PostgreSQL and TimescaleDB: extended exporter
    no_data, stale = x.trigger_named("Zabbix server extra exporter: No data from collector"), x.trigger_named("Zabbix server extra exporter: Output file is stale")

    def h(key: str) -> str:
        return r(f"zbxpg.health.{key}")

    def health(key, name, description, *triggers, group="health", component="database", beat=HEARTBEAT, **kw):
        items.append(item(f"zbxpg.{group}.{key}", name, description, component, path(f"$.{group}.{key}", True), beat, master=MASTER, triggers=triggers, **kw))

    ok = h("ok")
    health("ok", "PostgreSQL: Health query status", "1 when the health query of the exporter succeeded, 0 on error.", x.trigger(
        "Zabbix server extra exporter: PostgreSQL health is not monitored (old exporter)", f"nodata({ok},{{$ZBXPG.NODATA.HEALTH}})=1", "INFO",
        "The exporter does not send the extended fields, so crashes, locks, long transactions, TimescaleDB jobs and backups are not watched. Install files/zabbix-server-extra-exporter of the extended alerts version, or close this alert by hand.",
        opdata="Last status: {ITEM.LASTVALUE1}", scope="notice", manual_close=True, depends=(no_data, stale)), component="health")
    health("error", "PostgreSQL: Health query error", "Error of the health query, empty when it works.", component="health", kind="CHAR")
    multi.append(named(x.trigger(
        "PostgreSQL: Health query fails", f"max({ok},5m)=0 and last({r('zbxpg.pg.ok')})=1", "WARNING",
        "The exporter reaches PostgreSQL but cannot read its state, so the alerts on crashes, locks, transactions and TimescaleDB jobs are blind. A missing permission is repaired with 'GRANT pg_monitor TO zabbix;'. A timeout means that the database is very slow.",
        opdata="Status: {ITEM.LASTVALUE1}", recovery=f"last({ok})=1"), "zbxpg.health.error"))
    start, crash = h("postmaster_start"), h("crash_time")
    crashed = x.trigger(
        "PostgreSQL: A server process was killed or crashed", f"count({crash},#1)>0 and last({crash})>0 and now()-last({crash})<1h", "HIGH",
        "PostgreSQL closed every connection and recovered by itself. The usual cause is the kernel that kills a process for lack of memory: look for 'Out of memory' in 'journalctl -k', and for 'was terminated by signal' in the PostgreSQL log. Give the host more memory, or lower shared_buffers and work_mem, before it happens again.",
        opdata="Crash: {ITEM.LASTVALUE1}", manual_close=True)
    health("crash_time", "PostgreSQL: Last crash recovery", "Time at which PostgreSQL started its processes again after one of them was killed or crashed, 0 when this did not happen since it was started.", crashed, unit="unixtime")
    health("postmaster_start", "PostgreSQL: Start time", "Time at which PostgreSQL was started.", x.trigger(
        "PostgreSQL: Has been restarted", f"count({start},#1)>0 and now()-last({start})<15m", "WARNING",
        "PostgreSQL was started less than 15 minutes ago. If nobody restarted it, read its log, 'journalctl -u postgresql' and 'journalctl -k' (process killed for lack of memory).",
        opdata="Started: {ITEM.LASTVALUE1}", scope="notice", manual_close=True), unit="unixtime")
    conns = h("conns_pct")
    health("conns_pct", "PostgreSQL: Connections in use", "Connections to all databases, compared with max_connections less the reserved ones.", x.trigger(
        "PostgreSQL: Connections are almost exhausted (>{$ZBXPG.PG.CONNS.PCT.HIGH}% for 2m)", f"min({conns},2m)>{{$ZBXPG.PG.CONNS.PCT.HIGH}}", "HIGH",
        "Zabbix and its web interface will soon be refused by PostgreSQL. See who uses the connections with 'SELECT datname, usename, application_name, count(*) FROM pg_stat_activity GROUP BY 1,2,3 ORDER BY 4 DESC;', stop what does not close them, or raise max_connections (restart needed).",
        opdata="In use: {ITEM.LASTVALUE1}", scope="capacity", recovery=f"max({conns},2m)<{{$ZBXPG.PG.CONNS.PCT.HIGH}}*0.9"), unit="%", kind="FLOAT")
    lock, xact, idle = h("lock_wait_s"), h("xact_s"), h("idle_xact_s")
    forgotten = x.trigger(
        "PostgreSQL: A transaction was left open for more than {$ZBXPG.PG.IDLE_XACT.MAX}", f"last({idle})>{{$ZBXPG.PG.IDLE_XACT.MAX}}", "AVERAGE",
        "A session opened a transaction and does nothing. Until it ends, deleted rows are not cleaned and the database grows. Find it with 'SELECT pid, usename, application_name, state_change FROM pg_stat_activity WHERE state LIKE 'idle in transaction%';' and end it with pg_terminate_backend(pid).",
        opdata="Idle for: {ITEM.LASTVALUE1}", scope="performance")
    health("lock_wait_s", "PostgreSQL: Longest wait for a lock", "Time for which a query has been waiting for a lock held by another one.", x.trigger(
        "PostgreSQL: A query has been blocked for more than {$ZBXPG.PG.LOCK.MAX}", f"last({lock})>{{$ZBXPG.PG.LOCK.MAX}}", "AVERAGE",
        "A session holds a lock that others need; if it blocks the Zabbix server, values pile up in its cache. Find the culprit with 'SELECT pid, pg_blocking_pids(pid), query FROM pg_stat_activity WHERE wait_event_type = 'Lock';' and end it with pg_terminate_backend(pid).",
        opdata="Waiting for: {ITEM.LASTVALUE1}", scope="performance"), unit="s")
    health("idle_xact_s", "PostgreSQL: Longest idle transaction", "Time for which a session of the monitored database has kept a transaction open without working, when it prevents the cleaning of old rows.", forgotten, unit="s")
    health("xact_s", "PostgreSQL: Oldest working transaction", "Age of the oldest transaction of the monitored database that works and prevents the cleaning of old rows. Idle transactions have their own item.", x.trigger(
        "PostgreSQL: A transaction has been running for more than {$ZBXPG.PG.XACT.MAX}", f"last({xact})>{{$ZBXPG.PG.XACT.MAX}}", "WARNING",
        "A very long query or backup prevents the cleaning of old rows. See 'SELECT pid, application_name, xact_start, query FROM pg_stat_activity ORDER BY xact_start;'. If it is a backup that takes longer and longer, raise {$ZBXPG.PG.XACT.MAX}.",
        opdata="Age: {ITEM.LASTVALUE1}", scope="performance"), unit="s")
    xid = h("xid_pct")
    wrap = x.trigger(
        "PostgreSQL: Transaction identifiers are running out (>{$ZBXPG.PG.XID.PCT.HIGH}%)", f"last({xid})>{{$ZBXPG.PG.XID.PCT.HIGH}}", "HIGH",
        "When they are exhausted, PostgreSQL refuses all writes. Find the database with 'SELECT datname, age(datfrozenxid) FROM pg_database ORDER BY 2 DESC;', end old transactions, prepared transactions and unused replication slots, then run 'vacuumdb --all --freeze'.",
        opdata="Used: {ITEM.LASTVALUE1}", scope="capacity")
    health("xid_pct", "PostgreSQL: Transaction identifiers used", "Age of the oldest unfrozen transaction or multixact identifier, compared with the limit of 2^31.", wrap, x.trigger(
        "PostgreSQL: Old transaction identifiers are not cleaned (>{$ZBXPG.PG.XID.PCT.AVG}%)", f"last({xid})>{{$ZBXPG.PG.XID.PCT.AVG}} and last({xid})<={{$ZBXPG.PG.XID.PCT.HIGH}}", "AVERAGE",
        "Autovacuum should have cleaned them long ago (at about 10% with default settings). Something prevents it: a very old transaction, a prepared transaction, an unused replication slot, or autovacuum turned off. Repair this before writes are refused.",
        opdata="Used: {ITEM.LASTVALUE1}", scope="capacity", depends=(wrap,)), unit="%", kind="FLOAT")
    dead = r("zbxpg.pg.deadlocks.rate")
    x.item("zbxpg.pg.deadlocks.rate").setdefault("triggers", []).append(x.trigger(
        "PostgreSQL: Deadlock detected", f"max({dead},10m)>0", "WARNING",
        "Two sessions waited for each other and PostgreSQL cancelled one of them, so some work was lost or done again. The PostgreSQL log shows both queries. Zabbix alone rarely causes one: look for a script that writes to its database.",
        opdata="Deadlocks/s: {ITEM.LASTVALUE1}", scope="performance", manual_close=True))

    def tsdb(key, name, description, *triggers, **kw):
        health(key, name, description, *triggers, group="tsdb", component="storage", **kw)

    def t(key: str) -> str:
        return r(f"zbxpg.tsdb.{key}")

    tsdb("jobs_failed", "TimescaleDB: Jobs whose last run failed", "Number of background jobs (compression, retention, continuous aggregates) whose last run failed.", named(x.trigger(
        "TimescaleDB: A background job fails", f"min({t('jobs_failed')},10m)>0", "AVERAGE",
        "Compression, retention or a continuous aggregate no longer works, so the database grows. Read the error with 'SELECT * FROM timescaledb_information.job_errors ORDER BY start_time DESC LIMIT 5;', repair the cause, then 'CALL run_job(job_id);'.",
        opdata="Failed jobs: {ITEM.LASTVALUE1}", recovery=f"last({t('jobs_failed')})=0"), "zbxpg.tsdb.jobs_failed_names"))
    tsdb("jobs_failed_names", "TimescaleDB: Names of the failed jobs", "Procedure and hypertable of the jobs whose last run failed.", kind="CHAR")
    late = x.trigger(
        "TimescaleDB: Background jobs do not run (late by more than {$ZBXPG.TSDB.LATE.MAX})", f"last({t('jobs_late_s')})>{{$ZBXPG.TSDB.LATE.MAX}}", "AVERAGE",
        "A job should have started and did not: the scheduler of TimescaleDB is stopped, or no worker is free. Check timescaledb.max_background_workers and max_worker_processes, the PostgreSQL log, then 'SELECT _timescaledb_functions.start_background_workers();'.",
        opdata="Late by: {ITEM.LASTVALUE1}")
    tsdb("jobs_late_s", "TimescaleDB: Delay of the latest job", "Time since a scheduled job should have started; 0 when none is late.", late, unit="s")
    tsdb("compress_lag_s", "TimescaleDB: Compression lag", "Age beyond the compression threshold of the oldest chunk that is not compressed. Up to one or two days is normal: jobs run once a day.", x.trigger(
        "TimescaleDB: Old data is not compressed (late by more than {$ZBXPG.TSDB.COMPRESS.LAG.MAX})", f"last({t('compress_lag_s')})>{{$ZBXPG.TSDB.COMPRESS.LAG.MAX}}", "AVERAGE",
        "Chunks that should be compressed are not, so the database takes several times more space. Check the compression jobs in timescaledb_information.job_stats and job_errors. After a pause of several days (server stopped), it closes by itself at the next daily run.",
        opdata="Late by: {ITEM.LASTVALUE1}", scope="capacity"), unit="s")
    tsdb("retention_lag_s", "TimescaleDB: History kept too long", "Age of the oldest history chunk beyond the period set in Administration > Housekeeping. No value when this period is not global.", x.trigger(
        "TimescaleDB: Old history is not deleted (late by more than {$ZBXPG.TSDB.RETENTION.LAG.MAX})", f"last({t('retention_lag_s')})>{{$ZBXPG.TSDB.RETENTION.LAG.MAX}}", "WARNING",
        "The housekeeper of Zabbix no longer drops old history, so the disk fills up. Look for 'housekeeper' in /var/log/zabbix/zabbix_server.log and check HousekeepingFrequency and Administration > Housekeeping.",
        opdata="Late by: {ITEM.LASTVALUE1}", scope="capacity"), unit="s")

    # --- services and timer jobs
    svc = "{#ZBXPG.SVC}"
    restarts = f'zbxpg.svc.restarts["{svc}"]'
    rule = next(d for d in x.tpl["discovery_rules"] if d["key"] == "zbxpg.service.discovery")
    rule["item_prototypes"].append(item(
        restarts, f"Service {svc}: Automatic restarts", "Number of times systemd started this unit again by itself (NRestarts). Needs the extended exporter.", "health",
        path(f"$.services['{svc}'].restarts", True), HEARTBEAT, master=MASTER, proto=True, tags=[{"tag": "service", "value": svc}], triggers=[x.trigger(
            f"Service {svc} keeps restarting (>={{$ZBXPG.SVC.RESTARTS.MAX}} in 1h)", f"last({r(restarts)})-min({r(restarts)},1h)>={{$ZBXPG.SVC.RESTARTS.MAX}}", "HIGH",
            f"The service stops and systemd starts it again, so it may look active each time it is checked. Read 'journalctl -u {svc}' and repair the cause of the stop. For zabbix-server and postgresql, this alert can only be raised once they run again.",
            opdata="Restarts since the last manual start: {ITEM.LASTVALUE1}")]))
    job, age = "{#ZBXPG.JOB}", "{#ZBXPG.JOB.MAX_AGE}"
    res, good = f'zbxpg.job.result["{job}"]', f'zbxpg.job.last_success["{job}"]'
    jt = [{"tag": "job", "value": job}]
    failed = x.trigger(
        f"Job {job} failed", f'last({r(res)})<>"success"', "HIGH",
        f"The last run of this backup or archive did not end well, so there may be no usable copy. Read 'journalctl -u {job}', repair the cause (disk full, password, network share), then start it again with 'systemctl start {job}'. \"unit not-found\" means a wrong name in JOBS.",
        opdata="Result: {ITEM.LASTVALUE1}")
    x.tpl["discovery_rules"].append({
        "uuid": x.uid("discovery/jobs"), "name": "Backup and archive jobs discovery", "type": "DEPENDENT", "key": "zbxpg.job.discovery", "delay": "0", "lifetime": "7d",
        # A lost object must keep its alerts until it is deleted: see ../README.md.
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers the units listed in JOBS of zabbix-server-extra-exporter.conf. Needs the extended exporter.",
        "item_prototypes": [
            item(res, f"Job {job}: Result", "Result of the last run given by systemd (success, exit-code, timeout...). No value during a run.", "backup",
                 path(f"$.jobs['{job}'].result", True), HEARTBEAT, master=MASTER, kind="CHAR", proto=True, tags=jt, triggers=[failed]),
            item(good, f"Job {job}: Last success", "End of the last successful run. systemd forgets it at a reboot; Zabbix keeps the previous value until the next run.", "backup",
                 path(f"$.jobs['{job}'].last_success", True), HOURLY, master=MASTER, unit="unixtime", proto=True, tags=jt)],
        "trigger_prototypes": [x.trigger(
            f"Job {job} has not succeeded for too long", f'count({r(good)},#1)>0 and now()-last({r(good)})>{age} and last({r(res)})="success"', "HIGH",
            f"The last good backup or archive is older than the limit set in JOBS. Check that its timer is enabled ('systemctl list-timers --all'), read 'journalctl -u {job}', then start it with 'systemctl start {job}'.",
            opdata="Last success: {ITEM.LASTVALUE1}")],
        "master_item": {"key": MASTER}, "preprocessing": [js(JS_JOBS), HOURLY]})

    x.export["triggers"] = x.export.get("triggers", []) + multi
    x.tpl["macros"] += [{"macro": "{$ZBXPG." + n + "}", "value": v, "description": d} for n, v, d in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "A Zabbix server that is stopped cannot report its own failure: watch it from outside as well (second Zabbix server or a small script, see README.md).\n\n"
        "Added alerts: Zabbix caches almost full and estimated date, nothing stored, restart loop, late items, saturated processes, unusual number of items; disk of the database; web interface and certificate; PostgreSQL crash, connections, locks, long transactions, wraparound; TimescaleDB jobs, compression and retention; failed or old backup.\n"
        "The PostgreSQL, TimescaleDB, restart counter and backup alerts need files/zabbix-server-extra-exporter of this version. The others need nothing more than the standard version.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
