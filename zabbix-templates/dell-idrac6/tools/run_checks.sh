#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHONDONTWRITEBYTECODE=1 python3 "$ROOT/tools/generate_template.py" --check
PYTHONDONTWRITEBYTECODE=1 python3 "$ROOT/tools/validate_template.py"
# LAB_STRINGS: other strings to refuse (serial numbers...), given by the environment and never written here.
if grep -rnE --exclude-dir=__pycache__ --exclude-dir=.cache '192\.168\.|z640|ol95|r710|apart-lab'"${LAB_STRINGS:+|$LAB_STRINGS}" \
  "$ROOT/template_dell_idrac6_snmp.yaml" "$ROOT/README.md" "$ROOT/README.fr.md" "$ROOT/CHANGELOG.md"; then
  echo "FAIL: lab-specific strings found" >&2
  exit 1
fi

VERSIONS="7.0 7.4 8.0"
CACHE="$ROOT/.cache"
OFFLINE=0
STATIC_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --versions) VERSIONS="$2"; shift 2 ;;
    --cache) CACHE="$2"; shift 2 ;;
    --offline) OFFLINE=1; shift ;;
    --static-only) STATIC_ONLY=1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

TEMPLATE="$ROOT/template_dell_idrac6_snmp.yaml"
if [ "$STATIC_ONLY" -eq 0 ]; then
  command -v php >/dev/null 2>&1 || { echo "FAIL: php-cli missing (pass --static-only for static checks only)." >&2; exit 1; }
  SYMFONY="$CACHE/symfony-yaml"
  mkdir -p "$CACHE"
  [ -d "$SYMFONY" ] || git clone -q --depth 1 -b 6.4 https://github.com/symfony/yaml.git "$SYMFONY"
  for v in $VERSIONS; do
    d="$CACHE/zabbix-$v"
    if [ ! -d "$d/.git" ]; then
      [ "$OFFLINE" -eq 1 ] && { echo "missing $d (offline)" >&2; exit 1; }
      git clone -q --depth 1 --filter=blob:none --sparse -b "release/$v" https://github.com/zabbix/zabbix.git "$d" >&2
      git -C "$d" sparse-checkout set --no-cone '/ui/include/classes/' '/ui/include/defines.inc.php' '/ui/include/func.inc.php' >&2
    fi
    php "$ROOT/tools/zabbix_import_check.php" "$d/ui" "$SYMFONY" "$TEMPLATE"
  done
fi
echo "ALL CHECKS PASSED"
