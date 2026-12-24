#!/usr/bin/env bash
# Install linux-hw-gpu-exporter (0 forks/s persistent collector for Zabbix agent).
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DST="/usr/local/sbin/linux-hw-gpu-exporter"
CONF_DST="/etc/linux-hw-gpu-exporter.conf"
UNIT_DST="/etc/systemd/system/linux-hw-gpu-exporter.service"

if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root." >&2
  exit 1
fi

install -m 0755 "$SRC_DIR/linux-hw-gpu-exporter" "$BIN_DST"
install -m 0644 "$SRC_DIR/linux-hw-gpu-exporter.service" "$UNIT_DST"
if [ ! -f "$CONF_DST" ] || [ "${FORCE_CONF:-0}" = "1" ]; then
  install -m 0644 "$SRC_DIR/linux-hw-gpu-exporter.conf" "$CONF_DST"
fi

systemctl daemon-reload
systemctl enable linux-hw-gpu-exporter.service
systemctl restart linux-hw-gpu-exporter.service
sleep 2
systemctl is-active --quiet linux-hw-gpu-exporter.service
"$BIN_DST" --check
