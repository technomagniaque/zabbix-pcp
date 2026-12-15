# Changelog

## 1.1.0 - 2026-12-14

- Added active-checks variant `template_nvidia_gpu_pcp_agent2_active.yaml` (visible name `NVIDIA GPU by PCP nvidia-smi PMDA and Zabbix agent 2 (active)`, technical `template` `NVIDIA GPU by PCP nvidia-smi PMDA and Zabbix agent 2 active`).
- Updated `tools/generate_template.py` with `--active` and `--all` flags: switches master `pcp.fetch[nvidiasmi-*]` items to `ZABBIX_ACTIVE`, keeps dependent items, dependent GPU LLD rule, and item prototypes unchanged, and generates distinct deterministic UUIDv4s.
- Updated `tools/validate_template.py` and `tools/run_checks.sh` to validate both passive and active variants.

## 1.0.0 - 2026-12-14

- Initial release under `zabbix-templates/nvidia-gpu-pcp/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Monitors any NVIDIA GPU via the `nvidiasmi` Python PCP PMDA (`0` forks/s) and `zabbix-agent2-plugin-pcp`.
- Includes per-GPU LLD (index, UUID, model name), VRAM percentage JS extraction, thermal/power/clock throttling triggers, ECC error triggers, missing GPU trigger, and collector health triggers.
