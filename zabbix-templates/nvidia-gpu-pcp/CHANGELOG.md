# Changelog

## 1.0.0 - 2026-12-14

- Initial release under `zabbix-templates/nvidia-gpu-pcp/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Monitors any NVIDIA GPU via the `nvidiasmi` Python PCP PMDA (`0` forks/s) and `zabbix-agent2-plugin-pcp`.
- Includes per-GPU LLD (index, UUID, model name), VRAM percentage JS extraction, thermal/power/clock throttling triggers, ECC error triggers, missing GPU trigger, and collector health triggers.
