#!/usr/bin/env bash
# Copy the template into a clone of github.com/zabbix/community-templates, following the repository
# guidelines (one folder per template, "template_" prefix, one folder per Zabbix major version, one
# template file + README.md per version folder, helper files in files/, MIT license).
#
#   tools/build_community_layout.sh <path/to/community-templates clone>
#
# Result: Power_(UPS)/template_nut_ups_zabbix_agent/7.0/{template_nut_ups_zabbix_agent.yaml,README.md,files/}
# The 7.0 export imports unchanged in 7.2, 7.4 and 8.0 (checked by run_checks.sh), so no other version
# folder is created ("skipping versions is allowed when the template is identical"). The existing
# community folder template_nut (another author) is not touched. Nothing is committed or pushed.
# SPDX-License-Identifier: MIT
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
DEST_REPO="${1:?usage: $0 <community-templates clone>}"
VERSION="7.0"
CAT='Power_(UPS)'
DEST="$DEST_REPO/$CAT/template_nut_ups_zabbix_agent/$VERSION"

[ -d "$DEST_REPO/.git" ] || { echo "$DEST_REPO is not a git clone" >&2; exit 1; }
[ -d "$DEST_REPO/$CAT" ] || { echo "no $CAT/ in $DEST_REPO" >&2; exit 1; }

python3 "$HERE/generate_template.py" --check
mkdir -p "$DEST/files"
install -m 0644 "$ROOT/template_nut_ups_zabbix_agent.yaml" "$DEST/template_nut_ups_zabbix_agent.yaml"
install -m 0644 "$ROOT/README.md" "$DEST/README.md"
for f in zabbix-nut-exporter install.sh; do install -m 0755 "$ROOT/files/$f" "$DEST/files/$f"; done
for f in zabbix-nut-exporter.service zabbix-nut-exporter.conf userparameter_nut_exporter.conf; do
    install -m 0644 "$ROOT/files/$f" "$DEST/files/$f"
done
echo "copied to $DEST:"
ls -lR "$DEST"
git -C "$DEST_REPO" status --short
