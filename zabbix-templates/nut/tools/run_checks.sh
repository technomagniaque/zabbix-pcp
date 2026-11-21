#!/usr/bin/env bash
# Full validation of template_nut_ups_zabbix_agent.yaml (used by CI and by hand).
#
#   tools/run_checks.sh [--versions "7.0 7.4 8.0"] [--cache DIR] [--offline] [--static-only]
#
# 1. Python/shell syntax of the exporter, the installer and the tools (py_compile, bash -n,
#    and the ShellCheck linter when it is installed).
# 2. tools/validate_template.py: YAML, UUIDs, references, overrides, macros, guideline tags and
#    descriptions, and an end-to-end test (fake upsd -> exporter -> every JSONPath/JavaScript step,
#    JavaScript in Duktape through dukpy).
# 3. tools/zabbix_import_check.php: the template goes through the real import pipeline of each
#    Zabbix release (reader, strict schema validator, version converters, normalizer) and every
#    trigger expression, key and interval through the frontend parsers.
#
# Downloads (cached in --cache, default .cache/): sparse checkouts of github.com/zabbix/zabbix
# (release/<version>, ui/include only) and symfony/yaml 6.4. Nothing is installed system-wide.
# Requirements: bash, git, python3 + PyYAML + dukpy, php-cli (>= 8.0); optional: shellcheck.
# SPDX-License-Identifier: MIT
set -euo pipefail

VERSIONS="7.0 7.4 8.0"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
CACHE="$ROOT/.cache"
OFFLINE=0
STATIC_ONLY=0

while [ $# -gt 0 ]; do
    case "$1" in
        --versions) VERSIONS="$2"; shift 2 ;;
        --cache) CACHE="$2"; shift 2 ;;
        --offline) OFFLINE=1; shift ;;
        --static-only) STATIC_ONLY=1; shift ;;
        -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done

TEMPLATE="$ROOT/template_nut_ups_zabbix_agent.yaml"
SYMFONY="$CACHE/symfony-yaml"
mkdir -p "$CACHE"

zabbix_src() { # version -> prints ui dir
    local v="$1" d="$CACHE/zabbix-$1"
    if [ ! -d "$d/.git" ]; then
        [ "$OFFLINE" -eq 1 ] && { echo "missing $d (offline)" >&2; return 1; }
        git clone -q --depth 1 --filter=blob:none --sparse -b "release/$v" \
            https://github.com/zabbix/zabbix.git "$d" >&2
        git -C "$d" sparse-checkout set --no-cone '/ui/include/classes/' \
            '/ui/include/defines.inc.php' '/ui/include/func.inc.php' >&2
    fi
    echo "$d/ui"
}

echo "== syntax"
PYTHONDONTWRITEBYTECODE=1 python3 - "$ROOT/files/zabbix-nut-exporter" "$HERE"/*.py <<'PY'
import sys
for f in sys.argv[1:]:
    compile(open(f, encoding="utf-8").read(), f, "exec")
    print("  python ok:", f.rsplit("/", 2)[-2] + "/" + f.rsplit("/", 1)[-1])
PY
for s in "$ROOT/files/install.sh" "$HERE"/*.sh; do
    bash -n "$s"
    if command -v shellcheck >/dev/null; then shellcheck -S warning "$s"; fi
    echo "  shell ok: $(basename "$s")"
done

echo "== static and end-to-end checks"
PYTHONDONTWRITEBYTECODE=1 python3 "$HERE/validate_template.py" "$TEMPLATE"

if [ "$STATIC_ONLY" -eq 0 ]; then
    if ! command -v php >/dev/null 2>&1; then
        echo "FAIL: php-cli is required for Zabbix import checks (7.0, 7.4, 8.0). Pass --static-only to skip." >&2
        exit 1
    fi
    if [ ! -d "$SYMFONY" ]; then
        [ "$OFFLINE" -eq 1 ] && { echo "missing $SYMFONY (offline)" >&2; exit 1; }
        git clone -q --depth 1 -b 6.4 https://github.com/symfony/yaml.git "$SYMFONY"
    fi

    for v in $VERSIONS; do
        echo "== Zabbix $v import pipeline"
        ui="$(zabbix_src "$v")"
        php "$HERE/zabbix_import_check.php" "$ui" "$SYMFONY" "$TEMPLATE"
    done
fi
echo "ALL CHECKS PASSED"
