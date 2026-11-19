#!/usr/bin/env bash
# Copy the template into a clone of github.com/zabbix/community-templates, following
# the repository guidelines (one folder per template, "template_" prefix, one folder per
# Zabbix major version, one template file + README.md per version folder, MIT license).
#
#   tools/build_community_layout.sh <path/to/community-templates clone>
#
# Result: Network_Devices/template_rmon_snmp/7.0/{template_rmon_snmp.yaml,README.md}
# The 7.0 export imports unchanged in 7.2, 7.4 and 8.0 (checked by run_checks.sh), so
# no other version folder is created ("skipping versions is allowed when the template
# is identical"). Nothing is committed or pushed.
# SPDX-License-Identifier: MIT
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
DEST_REPO="${1:?usage: $0 <community-templates clone>}"
VERSION="7.0"
DEST="$DEST_REPO/Network_Devices/template_rmon_snmp/$VERSION"

[ -d "$DEST_REPO/.git" ] || { echo "$DEST_REPO is not a git clone" >&2; exit 1; }
[ -d "$DEST_REPO/Network_Devices" ] || { echo "no Network_Devices/ in $DEST_REPO" >&2; exit 1; }

python3 "$HERE/generate_template.py" --check
mkdir -p "$DEST"
install -m 0644 "$ROOT/template_rmon_snmp.yaml" "$DEST/template_rmon_snmp.yaml"
install -m 0644 "$ROOT/README.md" "$DEST/README.md"
echo "copied to $DEST:"
ls -l "$DEST"
git -C "$DEST_REPO" status --short
