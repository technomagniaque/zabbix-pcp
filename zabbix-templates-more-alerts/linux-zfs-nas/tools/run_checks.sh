#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1
MORE="$(dirname "$ROOT")"
python3 -B "$ROOT/tools/generate_template.py" --check
python3 -B "$MORE/tools/test_compare_versions.py"
python3 -B "$MORE/tools/compare_versions.py" "$(basename "$ROOT")"
python3 -B "$MORE/../zabbix-templates/tools/check_conformity.py" "$MORE"
python3 -B "$ROOT/tools/test_status.py"
for f in nas-telemetry.sh 20-nas-telemetry.conf zabbix-telemetry.default.example; do
  cmp "$MORE/../zabbix-templates/$(basename "$ROOT")/files/$f" "$ROOT/files/$f"  # same collector as the standard version
done
sh -n "$ROOT/files/nas-zpool-status.sh"
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck -S warning "$ROOT/files/nas-zpool-status.sh"
fi
if grep -rniE --exclude-dir=__pycache__ '192\.168\.|pve1|ol95|z640|r710|apart-lab|debian13zfs1|agy-cli|iwp1s0|TOSHIBA|\bH1\b' \
  "$ROOT/template_linux_zfs_nas_zabbix_agent.yaml" "$ROOT/tools/samples/" "$ROOT/tools/zpool_samples.py" \
  "$ROOT/files/" "$ROOT/README.md" "$ROOT/README.fr.md" "$ROOT/CHANGELOG.md" "$ROOT/COMPARISON.md" "$ROOT/differences.yaml" "$ROOT/tools/live_scenarios.py"; then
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

TEMPLATES=(
  "$ROOT/template_linux_zfs_nas_zabbix_agent.yaml"
)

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
      git clone -q --depth 1 --filter=blob:none --sparse -b "release/$v" \
        https://github.com/zabbix/zabbix.git "$d" >&2
      git -C "$d" sparse-checkout set --no-cone '/ui/include/classes/' \
        '/ui/include/defines.inc.php' '/ui/include/func.inc.php' >&2
    fi
    for tpl in "${TEMPLATES[@]}"; do
      php "$ROOT/tools/zabbix_import_check.php" "$d/ui" "$SYMFONY" "$tpl"
    done
  done
fi
echo "ALL CHECKS PASSED"
