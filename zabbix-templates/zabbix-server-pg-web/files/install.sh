#!/usr/bin/env bash
# Install zabbix-server-extra-exporter on a Zabbix Server host (Debian/Ubuntu/RHEL/Oracle Linux).
# Idempotent; does not overwrite an existing /etc/zabbix-server-extra-exporter.conf unless FORCE_CONF=1.
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DST="/usr/local/sbin/zabbix-server-extra-exporter"
CONF_DST="/etc/zabbix-server-extra-exporter.conf"
UNIT_DST="/etc/systemd/system/zabbix-server-extra-exporter.service"

if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root." >&2
  exit 1
fi

install -m 0755 "$SRC_DIR/zabbix-server-extra-exporter" "$BIN_DST"
install -m 0644 "$SRC_DIR/zabbix-server-extra-exporter.service" "$UNIT_DST"

if [ ! -f "$CONF_DST" ] || [ "${FORCE_CONF:-0}" = "1" ]; then
  install -m 0640 -o root -g zabbix "$SRC_DIR/zabbix-server-extra-exporter.conf" "$CONF_DST"
  for var in DB_HOST DB_PORT DB_NAME DB_USER DB_PASSWORD OUTPUT INTERVAL_FAST INTERVAL_SLOW SERVICES TCP_PORTS; do
    if [ -n "${!var+x}" ]; then
      val="${!var}"
      if grep -q "^${var}=" "$CONF_DST"; then
        sed -i "s|^${var}=.*|${var}=${val}|" "$CONF_DST"
      else
        printf '%s=%s\n' "$var" "$val" >> "$CONF_DST"
      fi
    fi
  done
fi

if command -v restorecon >/dev/null 2>&1; then
  restorecon -v "$BIN_DST" "$CONF_DST" "$UNIT_DST" 2>/dev/null || true
fi

mkdir -p /run/zabbix
chown zabbix:zabbix /run/zabbix
if command -v restorecon >/dev/null 2>&1; then
  restorecon -v /run/zabbix 2>/dev/null || true
fi

systemctl daemon-reload
systemctl enable zabbix-server-extra-exporter.service
systemctl restart zabbix-server-extra-exporter.service
sleep 2
systemctl is-active --quiet zabbix-server-extra-exporter.service
sudo -u zabbix "$BIN_DST" --check
