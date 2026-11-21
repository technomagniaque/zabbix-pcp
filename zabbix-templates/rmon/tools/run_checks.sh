#!/usr/bin/env bash
# Full validation of template_rmon_snmp.yaml (used by CI and by hand).
#
#   tools/run_checks.sh [--versions "7.0 7.4 8.0"] [--cache DIR] [--offline] [--static-only]
#
# 1. tools/validate_template.py: YAML, UUIDs, references, macros, OIDs checked against
#    RMON-MIB / HC-RMON-MIB / IF-MIB, JavaScript preprocessing run in Duktape (dukpy).
# 2. tools/zabbix_import_check.php: the template goes through the real import pipeline
#    of each Zabbix release (reader, strict schema validator, version converters,
#    normalizer) and every trigger expression, key and interval through the API parsers.
#
# Downloads (cached in --cache, default .cache/): sparse checkouts of
# github.com/zabbix/zabbix (release/<version>, ui/include only), symfony/yaml 6.4,
# and the three MIB files. Nothing is installed system-wide.
# Requirements: bash, git, curl, python3 + PyYAML, php-cli (>= 8.0) ; optional: dukpy.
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
        -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done

TEMPLATE="$ROOT/template_rmon_snmp.yaml"
MIBS="$CACHE/mibs"
SYMFONY="$CACHE/symfony-yaml"
mkdir -p "$CACHE" "$MIBS"

fetch() { # url dest
    [ -s "$2" ] && return 0
    [ "$OFFLINE" -eq 1 ] && { echo "missing $2 (offline)" >&2; return 1; }
    curl -fsSL --retry 3 -o "$2.tmp" "$1" && mv "$2.tmp" "$2"
}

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

echo "== MIB files"
fetch https://raw.githubusercontent.com/net-snmp/net-snmp/master/mibs/RMON-MIB.txt "$MIBS/RMON-MIB.txt"
fetch https://raw.githubusercontent.com/net-snmp/net-snmp/master/mibs/IF-MIB.txt "$MIBS/IF-MIB.txt"
fetch https://raw.githubusercontent.com/cisco/cisco-mibs/main/v2/HC-RMON-MIB.my "$MIBS/HC-RMON-MIB.my"

echo "== static checks"
PYTHONDONTWRITEBYTECODE=1 python3 -B "$HERE/validate_template.py" --mib-dir "$MIBS" "$TEMPLATE"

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
