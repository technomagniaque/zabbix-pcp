#!/usr/bin/env bash
# install.sh - installs zabbix-nut-exporter next to a Zabbix agent (agent 1 and/or agent 2).
# Run as root on the host of the agent, from this directory:
#
#   ./install.sh                  install or update (idempotent), then verify
#   ./install.sh --check          read-only verification (alias: --verifier)
#   ./install.sh --rollback       restore the state saved by the last install (alias: --retour-arriere)
#
# Environment (optional):
#   NUT_SERVERS=host[:port],...   initial 'servers' of /etc/zabbix-nut-exporter.conf (only when the file is created)
#   AGENT_CONF=/path/zabbix_agentd.conf   force the agent configuration file (default: auto-detection)
#   NO_AGENT_RESTART=1            do not restart the agent (the UserParameter is active after the next restart)
#
# What it changes:
#   /usr/local/sbin/zabbix-nut-exporter               the exporter (Python 3 standard library only)
#   /etc/systemd/system/zabbix-nut-exporter.service   the service (runs as user zabbix, sandboxed)
#   /etc/zabbix-nut-exporter.conf                     settings, created once (root:zabbix 0640), never overwritten
#   <agent include dir>/userparameter_nut_exporter.conf   one UserParameter (nut.exporter.config[*])
#   then enables/starts the service and restarts the agent(s) (a few seconds without agent).
# Every file replaced is first saved in /var/backups/zabbix-nut-exporter/<date>/; nothing is deleted:
# --rollback puts the saved files back and moves the files that did not exist before into the backup.
# SPDX-License-Identifier: MIT
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN=/usr/local/sbin/zabbix-nut-exporter
UNIT=/etc/systemd/system/zabbix-nut-exporter.service
CONF=/etc/zabbix-nut-exporter.conf
OUT=/run/zabbix-nut-exporter/nut.json
BACKUP_ROOT=/var/backups/zabbix-nut-exporter
MODE=install

case "${1:-}" in
    ""|--install) MODE=install ;;
    --check|--verifier) MODE=check ;;
    --rollback|--retour-arriere) MODE=rollback ;;
    -h|--help) sed -n '2,26p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
esac

log()  { printf '[%s] %s\n' "$(date +%T)" "$*"; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "run as root"

# --- agent detection --------------------------------------------------------
agent_confs() {
    if [ -n "${AGENT_CONF:-}" ]; then echo "$AGENT_CONF"; return; fi
    local f
    for f in /etc/zabbix/zabbix_agent2.conf /etc/zabbix/zabbix_agentd.conf /usr/local/etc/zabbix_agentd.conf \
             /usr/local/etc/zabbix_agent2.conf; do
        [ -f "$f" ] && echo "$f"
    done
}
# Directory of the first "Include=<dir>/*.conf" line of an agent configuration.
include_dir() {
    local inc
    inc=$(sed -n 's/^[[:space:]]*Include[[:space:]]*=[[:space:]]*//p' "$1" | grep -E '\*\.conf$' | head -n1 || true)
    [ -n "$inc" ] || return 1
    dirname "$inc"
}
agent_service() {
    case "$1" in
        *agent2*) echo zabbix-agent2 ;;
        *) echo zabbix-agent ;;
    esac
}

UP_TARGETS=()
AGENT_SERVICES=()
while IFS= read -r c; do
    [ -n "$c" ] || continue
    d=$(include_dir "$c") || { log "WARNING: no 'Include=<dir>/*.conf' in $c: skipped"; continue; }
    UP_TARGETS+=("$d/userparameter_nut_exporter.conf")
    AGENT_SERVICES+=("$(agent_service "$c")")
done < <(agent_confs)

# --- verification -----------------------------------------------------------
check() {
    local rc=0 age f s
    log "verification"
    if [ -x "$BIN" ]; then log "  exporter: $BIN ($("$BIN" version))"; else log "  exporter: MISSING"; rc=1; fi
    if systemctl is-active --quiet zabbix-nut-exporter; then log "  service: active"
    else log "  service: NOT active"; rc=1; journalctl -u zabbix-nut-exporter -n 10 --no-pager || true; fi
    if [ -f "$OUT" ]; then
        age=$(( $(date +%s) - $(stat -c %Y "$OUT") ))
        log "  $OUT: updated ${age}s ago, owner $(stat -c '%U:%G %a' "$OUT")"
        [ "$age" -le 10 ] || { log "  -> STALE"; rc=1; }
        python3 -I - "$OUT" <<'PY' || rc=1
import json, sys
d = json.load(open(sys.argv[1]))
for sid, s in d["servers"].items():
    print(f"  server {sid}: {'connected' if s['connected'] else 'DOWN: ' + s['error']}")
for did, v in d["devices"].items():
    print(f"  device {did}: {'available' if v['available'] else 'NOT available: ' + v['error']}, "
          f"status {v['vars'].get('ups.status', '?')}, {len(v['vars'])} variables")
sys.exit(0 if d["servers"] and all(s["connected"] for s in d["servers"].values()) else 1)
PY
    else log "  $OUT: MISSING"; rc=1; fi
    for f in "${UP_TARGETS[@]}"; do
        if [ -f "$f" ]; then log "  UserParameter: $f"; else log "  UserParameter: MISSING $f"; rc=1; fi
    done
    for s in "${AGENT_SERVICES[@]}"; do
        systemctl is-active --quiet "$s" && log "  agent $s: active" || { log "  agent $s: NOT active"; rc=1; }
    done
    if id zabbix >/dev/null 2>&1 && [ -f "$OUT" ]; then
        if su -s /bin/sh zabbix -c "test -r '$OUT'"; then log "  agent user can read $OUT"
        else log "  agent user CANNOT read $OUT"; rc=1; fi
        if su -s /bin/sh zabbix -c "test -w /var/lib/zabbix-nut-exporter"; then
            log "  agent user can write /var/lib/zabbix-nut-exporter (item nut.exporter.config)"
        else log "  agent user CANNOT write /var/lib/zabbix-nut-exporter"; rc=1; fi
    fi
    [ "$rc" -eq 0 ] && log "RESULT: OK" || log "RESULT: at least one check failed"
    return "$rc"
}

# --- rollback ---------------------------------------------------------------
rollback() {
    local last dir f
    last=$(ls -1d "$BACKUP_ROOT"/2* 2>/dev/null | tail -n1 || true)
    [ -n "$last" ] || fail "no backup in $BACKUP_ROOT"
    log "rollback from $last"
    systemctl disable --now zabbix-nut-exporter 2>/dev/null || true
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        if [ -e "$last/files$f" ]; then
            install -D -m "$(stat -c %a "$last/files$f")" "$last/files$f" "$f"
            log "  restored $f"
        elif [ -e "$f" ]; then
            dir="$last/removed$(dirname "$f")"
            mkdir -p "$dir" && mv "$f" "$dir/"
            log "  moved $f (did not exist before) to $dir/"
        fi
    done < "$last/manifest"
    systemctl daemon-reload
    if [ -f "$UNIT" ] && grep -qx enabled "$last/service-state" 2>/dev/null; then
        systemctl enable --now zabbix-nut-exporter
    fi
    restart_agents
    log "rollback done (backup kept in $last)"
}

restart_agents() {
    local s
    [ "${NO_AGENT_RESTART:-0}" = 1 ] && { log "agent restart skipped (NO_AGENT_RESTART=1)"; return; }
    for s in "${AGENT_SERVICES[@]}"; do
        systemctl restart "$s" && log "  restarted $s"
    done
}

# --- install ----------------------------------------------------------------
install_all() {
    command -v python3 >/dev/null || fail "python3 is required"
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 7))' || fail "Python >= 3.7 is required"
    id zabbix >/dev/null 2>&1 || fail "user 'zabbix' does not exist (install the Zabbix agent first)"
    [ "${#UP_TARGETS[@]}" -gt 0 ] || fail "no Zabbix agent configuration with an Include directory found (set AGENT_CONF)"
    command -v systemctl >/dev/null || fail "systemd is required"

    local stamp dir f
    stamp=$(date +%Y-%m-%d_%H-%M-%S)
    dir="$BACKUP_ROOT/$stamp"
    mkdir -p "$dir/files"
    chmod 0700 "$BACKUP_ROOT"
    : > "$dir/manifest"
    systemctl is-enabled zabbix-nut-exporter 2>/dev/null > "$dir/service-state" || true
    for f in "$BIN" "$UNIT" "$CONF" "${UP_TARGETS[@]}"; do
        echo "$f" >> "$dir/manifest"
        if [ -e "$f" ]; then
            mkdir -p "$dir/files$(dirname "$f")"
            cp -a "$f" "$dir/files$f"
        fi
    done
    log "backup: $dir"

    install -D -m 0755 -o root -g root "$HERE/zabbix-nut-exporter" "$BIN"
    install -D -m 0644 -o root -g root "$HERE/zabbix-nut-exporter.service" "$UNIT"
    if [ ! -e "$CONF" ]; then
        install -m 0640 -o root -g zabbix "$HERE/zabbix-nut-exporter.conf" "$CONF"
        if [ -n "${NUT_SERVERS:-}" ]; then
            sed -i "s|^servers = .*|servers = ${NUT_SERVERS}|" "$CONF"
        fi
        log "created $CONF"
    else
        chown root:zabbix "$CONF" && chmod 0640 "$CONF"
        log "kept $CONF"
    fi
    for f in "${UP_TARGETS[@]}"; do
        install -D -m 0644 -o root -g root "$HERE/userparameter_nut_exporter.conf" "$f"
        log "installed $f"
    done
    "$BIN" version >/dev/null
    systemctl daemon-reload
    systemctl enable zabbix-nut-exporter >/dev/null 2>&1
    systemctl restart zabbix-nut-exporter
    restart_agents
    sleep 3
}

case "$MODE" in
    check) check ;;
    rollback) rollback ;;
    install) install_all; check ;;
esac
