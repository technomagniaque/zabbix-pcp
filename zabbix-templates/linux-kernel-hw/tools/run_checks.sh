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
sh -n "$ROOT/files/linux-telemetry.sh"
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck -S warning "$ROOT/files/linux-telemetry.sh"
fi
if grep -rniE --exclude-dir=__pycache__ '192\.168\.|pve1|ol95|z640|r710|apart-lab|debian13zfs1|agy-cli' \
  "$ROOT/template_linux_kernel_hw_zabbix_agent.yaml" "$ROOT/files/" "$ROOT/README.md" "$ROOT/README.fr.md" "$ROOT/CHANGELOG.md"; then
  echo "FAIL: lab-specific strings found" >&2
  exit 1
fi
echo "ALL CHECKS OK"
