#!/usr/bin/env bash
# Full validation of template_cisco_sg300_snmp.yaml (used by CI and by hand).
#
#   tools/run_checks.sh [--versions "7.0 7.4 8.0"] [--cache DIR] [--offline] [--static-only]
#                       [--deny-file FILE]
#
# 1. tools/generate_template.py --check: the YAML is exactly what the generator produces.
# 2. tools/validate_template.py: structure, UUIDs, references, macros, OIDs (CISCOSB OIDs
#    resolved against mibs-sources/), no traffic or error counter (RMON by SNMP has them).
# 3. tools/test_preprocessing.py: JavaScript steps run in Node.js (or dukpy), discovery rules
#    and "SNMP walk value" steps simulated on sample walks.
# 4. No site-specific data in the published files: private IPv4 addresses, MAC addresses, and
#    the strings listed in --deny-file (one extended regular expression per line; keep that file
#    outside the repository, it is where your own host names and serial numbers go).
# 5. Unless --static-only: tools/zabbix_import_check.php sends the template through the real
#    import code of each Zabbix release (reader, strict schema validator, version converters,
#    normalizer) and every trigger expression, key and interval through the API parsers.
#    Downloads (cached in --cache, default .cache/): sparse checkouts of github.com/zabbix/zabbix
#    (release/<version>, ui/include only) and symfony/yaml 6.4. Nothing is installed system-wide.
#
# Requirements: bash, python3 + PyYAML; node or dukpy (optional); git + php-cli >= 8.0 for step 5.
# SPDX-License-Identifier: MIT
set -euo pipefail

VERSIONS="7.0 7.4 8.0"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
CACHE="$ROOT/.cache"
OFFLINE=0
STATIC_ONLY=0
DENY_FILE="${SG300_DENY_FILE:-}"

while [ $# -gt 0 ]; do
    case "$1" in
        --versions) VERSIONS="$2"; shift 2 ;;
        --cache) CACHE="$2"; shift 2 ;;
        --offline) OFFLINE=1; shift ;;
        --static-only) STATIC_ONLY=1; shift ;;
        --deny-file) DENY_FILE="$2"; shift 2 ;;
        -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done

TEMPLATE="$ROOT/template_cisco_sg300_snmp.yaml"
export PYTHONDONTWRITEBYTECODE=1

echo "== generator"
python3 -B "$HERE/generate_template.py" --check
echo "== static checks"
python3 -B "$HERE/validate_template.py" "$TEMPLATE"
echo "== preprocessing"
python3 -B "$HERE/test_preprocessing.py"

echo "== site-specific data"
PUBLISHED=("$TEMPLATE" "$ROOT/README.md" "$ROOT/README.fr.md" "$ROOT/CHANGELOG.md")
for f in "${PUBLISHED[@]}"; do
    [ -s "$f" ] || { echo "FAIL: missing $f" >&2; exit 1; }
done
PATTERNS='192\.168\.[0-9]|172\.(1[6-9]|2[0-9]|3[01])\.[0-9]+\.[0-9]|([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}'
if grep -nE "$PATTERNS" "${PUBLISHED[@]}" "$HERE"/*.py; then
    echo "FAIL: private address or MAC address found" >&2
    exit 1
fi
if [ -n "$DENY_FILE" ]; then
    if grep -nE -f <(grep -vE '^\s*(#|$)' "$DENY_FILE") "${PUBLISHED[@]}" "$HERE"/*.py "$ROOT"/mibs-sources/README.md; then
        echo "FAIL: string from $DENY_FILE found" >&2
        exit 1
    fi
    echo "  deny list $DENY_FILE: clean"
fi
echo "  clean"

if [ "$STATIC_ONLY" -eq 0 ]; then
    if ! command -v php >/dev/null 2>&1; then
        echo "FAIL: php-cli is required for Zabbix import checks (7.0, 7.4, 8.0). Pass --static-only to skip." >&2
        exit 1
    fi
    SYMFONY="$CACHE/symfony-yaml"
    mkdir -p "$CACHE"
    if [ ! -d "$SYMFONY" ]; then
        [ "$OFFLINE" -eq 1 ] && { echo "missing $SYMFONY (offline)" >&2; exit 1; }
        git clone -q --depth 1 -b 6.4 https://github.com/symfony/yaml.git "$SYMFONY"
    fi
    for v in $VERSIONS; do
        echo "== Zabbix $v import pipeline"
        d="$CACHE/zabbix-$v"
        if [ ! -d "$d/.git" ]; then
            [ "$OFFLINE" -eq 1 ] && { echo "missing $d (offline)" >&2; exit 1; }
            git clone -q --depth 1 --filter=blob:none --sparse -b "release/$v" \
                https://github.com/zabbix/zabbix.git "$d" >&2
            git -C "$d" sparse-checkout set --no-cone '/ui/include/classes/' \
                '/ui/include/defines.inc.php' '/ui/include/func.inc.php' >&2
        fi
        php "$HERE/zabbix_import_check.php" "$d/ui" "$SYMFONY" "$TEMPLATE"
    done
fi
echo "ALL CHECKS PASSED"
