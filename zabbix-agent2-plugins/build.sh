#!/usr/bin/env bash
# Build script for Zabbix Agent 2 external plugins.
# MUST be executed ONLY on the build workstation (debian13z640eti),
# NEVER on critical machines (Proxmox pve1, NAS debian13zfs1).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="$ROOT/bin"
mkdir -p "$BIN_DIR"

echo "[1/2] Building zabbix-agent2-plugin-linux-telemetry (pure Go, CGO_ENABLED=0)..."
(
  cd "$ROOT/linux-telemetry"
  CGO_ENABLED=0 GOOS=linux GOARCH=amd64 \
    go build -trimpath -ldflags="-s -w" -o "$BIN_DIR/zabbix-agent2-plugin-linux-telemetry" .
)

echo "[2/2] Building zabbix-agent2-plugin-pcp (Go + CGo linked against libpcp.so.3)..."
(
  cd "$ROOT/pcp"
  CGO_ENABLED=1 GOOS=linux GOARCH=amd64 \
    go build -trimpath -ldflags="-s -w" -o "$BIN_DIR/zabbix-agent2-plugin-pcp" .
)

echo "=== Binaries & dynamic dependencies ==="
ls -lh "$BIN_DIR"
sha256sum "$BIN_DIR"/zabbix-agent2-plugin-*
echo "--- ldd zabbix-agent2-plugin-linux-telemetry ---"
ldd "$BIN_DIR/zabbix-agent2-plugin-linux-telemetry" 2>&1 || true
echo "--- ldd zabbix-agent2-plugin-pcp ---"
ldd "$BIN_DIR/zabbix-agent2-plugin-pcp"
