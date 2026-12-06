#!/usr/bin/env bash
# Full validation of template_xikestor_sks8300_snmp.yaml (used by CI and by hand).
#
#   tools/run_checks.sh [--versions "7.0 7.4 8.0"] [--cache DIR] [--offline] [--static-only]
#
# 1. tools/generate_template.py --check: the YAML is up to date with the generator.
# 2. tools/validate_template.py: structure, UUIDs, references, macros, declared OIDs, and the
#    "complement of RMON" rule (no traffic/packet/error counter is polled).
# 3. tests/: preprocessing replayed on real device data (CPU, memory, flash).
# 4. No lab-specific string in the published files.
# 5. tools/zabbix_import_check.php (skipped with --static-only): the template goes through the
#    real import pipeline of each Zabbix release and every expression, key and interval through
#    the API parsers. Downloads (cached in --cache, default .cache/): sparse checkouts of
#    github.com/zabbix/zabbix (release/<version>, ui/include only) and symfony/yaml 6.4.
# Requirements: bash, git, python3 + PyYAML ; php-cli (>= 8.0) unless --static-only.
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
        -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done

TEMPLATE="$ROOT/template_xikestor_sks8300_snmp.yaml"
export PYTHONDONTWRITEBYTECODE=1

echo "== generator"
python3 -B "$HERE/generate_template.py" --check

echo "== static checks"
python3 -B "$HERE/validate_template.py"

echo "== unit tests"
(cd "$ROOT" && python3 -B -m unittest discover -s tests)

echo "== lab-specific strings"
if grep -niE '192\.168\.|ffjd|apart-lab|4362503250208|d0-aa-5f|d0:aa:5f|d0aa5f' \
    "$TEMPLATE" "$ROOT/README.md" "$ROOT/README.fr.md" "$ROOT/CHANGELOG.md"; then
    echo "FAIL: lab-specific strings found" >&2
    exit 1
fi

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
