# Changelog

## 7.0-1 (2026-11-19)

- Initial public release (Zabbix 7.0 / 7.4 / 8.0 compatible).
- Persistent pure-Python exporter (`files/linux-hw-gpu-exporter`, 0 forks/s).
- Six LLD rules: AMD GPUs, CPU cores, NVMe drives (with hwmon `temp1_alarm`), extra thermal sensors, physical NIC error counters and RDMA ports.
- Macro-controlled history (`60d`) and trends (`1095d`) retention.
