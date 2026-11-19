#!/usr/bin/env bash
# Install generic Linux PCP derived metrics, metrics lists and pcp-lld-publisher.
# Preserves existing Zabbix server/host settings in /etc/pcp/pcp2zabbix/{fast,slow}.conf.
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root." >&2
  exit 1
fi

install -d -m 0755 /etc/pcp/derived /etc/pcp/pcp2zabbix
install -m 0644 "$SRC_DIR/zbxpcp-linux.conf" /etc/pcp/derived/zbxpcp-linux.conf
install -m 0644 "$SRC_DIR/fast.metrics" /etc/pcp/pcp2zabbix/fast.metrics
install -m 0644 "$SRC_DIR/slow.metrics" /etc/pcp/pcp2zabbix/slow.metrics

for f in /etc/pcp/pcp2zabbix/fast.conf /etc/pcp/pcp2zabbix/slow.conf; do
  if [ -f "$f" ]; then
    sed -i 's|^derived = .*|derived = /etc/pcp/derived/zbxpcp-linux.conf|' "$f"
  fi
done

install -m 0755 "$SRC_DIR/pcp-lld-publisher" /usr/local/sbin/pcp-lld-publisher
install -m 0644 "$SRC_DIR/pcp-lld-publisher.service" /etc/systemd/system/pcp-lld-publisher.service

systemctl daemon-reload
systemctl enable pcp-lld-publisher.service
systemctl restart pcp2zabbix@fast.service pcp2zabbix@slow.service pcp-lld-publisher.service
sleep 2
systemctl is-active --quiet pcp2zabbix@fast.service pcp2zabbix@slow.service pcp-lld-publisher.service
/usr/local/sbin/pcp-lld-publisher --check
