#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHONDONTWRITEBYTECODE=1 python3 -B "$ROOT/tools/generate_template.py" --check
PYTHONDONTWRITEBYTECODE=1 python3 -B "$ROOT/tools/validate_template.py"
python3 -B -c '
import ast, pathlib, sys
for p in sys.argv[1:]:
    ast.parse(pathlib.Path(p).read_text(encoding="utf-8"), filename=p)
' "$ROOT/tools/generate_template.py" "$ROOT/tools/validate_template.py"
sh -n "$ROOT/files/nas-telemetry.sh"
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck -S warning "$ROOT/files/nas-telemetry.sh"
fi
if grep -rnE --exclude-dir=__pycache__ '192\.168\.|H1|iwp1s0|debian13zfs1|z640|ol95|r710|apart-lab|pve1|qbittorrent|ksmbd|eti' \
  "$ROOT/template_linux_zfs_nas_zabbix_agent.yaml" "$ROOT/files/" "$ROOT/README.md" "$ROOT/README.fr.md" "$ROOT/CHANGELOG.md"; then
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

TEMPLATE="$ROOT/template_linux_zfs_nas_zabbix_agent.yaml"

if [ "$STATIC_ONLY" -eq 0 ]; then
  if ! command -v php >/dev/null 2>&1; then
    echo "FAIL: php-cli is required to run real Zabbix import checks (7.0, 7.4, 8.0). Pass --static-only for static checks only." >&2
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
      git clone -q --depth 1 --filter=blob:none --sparse -b "release/$v"         https://github.com/zabbix/zabbix.git "$d" >&2
      git -C "$d" sparse-checkout set --no-cone '/ui/include/classes/'         '/ui/include/defines.inc.php' '/ui/include/func.inc.php' >&2
    fi
    php "$ROOT/tools/zabbix_import_check.php" "$d/ui" "$SYMFONY" "$TEMPLATE"
  done
fi
echo "ALL CHECKS PASSED"
