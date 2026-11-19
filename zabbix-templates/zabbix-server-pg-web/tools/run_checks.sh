#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHONDONTWRITEBYTECODE=1 python3 "$ROOT/tools/generate_template.py" --check
PYTHONDONTWRITEBYTECODE=1 python3 "$ROOT/tools/validate_template.py"
python3 -B -c '
import ast, pathlib, sys
for p in sys.argv[1:]:
    ast.parse(pathlib.Path(p).read_text(encoding="utf-8"), filename=p)
' "$ROOT/files/zabbix-server-extra-exporter" "$ROOT/tools/generate_template.py" "$ROOT/tools/validate_template.py"
bash -n "$ROOT/files/install.sh"
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck -S warning "$ROOT/files/install.sh"
fi
if grep -rnE --exclude-dir=__pycache__ '192\.168\.|ol95|r710|z640|apart-lab|cyberpower|proxmox' \
  "$ROOT/template_zabbix_server_pg_web_zabbix_agent.yaml" "$ROOT/files/" "$ROOT/README.md" "$ROOT/README.fr.md" "$ROOT/CHANGELOG.md"; then
  echo "FAIL: lab-specific strings found" >&2
  exit 1
fi
echo "ALL CHECKS OK"
