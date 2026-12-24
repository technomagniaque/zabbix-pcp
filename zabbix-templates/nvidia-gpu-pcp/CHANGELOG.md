# Changelog

## 1.1.1 - 2026-12-24

- Corrected in both variants: an unreadable value made the item *not supported* (`nvidiasmi.gpu.memory.used.pct`; for example a PCP answer without the memory of the GPU).
  The template asked Zabbix to discard it with `error_handler` on a JavaScript step, but Zabbix ignores that without a word. The script now
  returns a marker that a second step discards.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version.

## 1.1.0 - 2026-12-14

- Added active-checks variant `template_nvidia_gpu_pcp_agent2_active.yaml` (visible name `NVIDIA GPU by PCP nvidia-smi PMDA and Zabbix agent 2 (active)`, technical `template` `NVIDIA GPU by PCP nvidia-smi PMDA and Zabbix agent 2 active`).
- Updated `tools/generate_template.py` with `--active` and `--all` flags: switches master `pcp.fetch[nvidiasmi-*]` items to `ZABBIX_ACTIVE`, keeps dependent items, dependent GPU LLD rule, and item prototypes unchanged, and generates distinct deterministic UUIDv4s.
- Updated `tools/validate_template.py` and `tools/run_checks.sh` to validate both passive and active variants.

## 1.0.0 - 2026-12-14

- Initial release under `zabbix-templates/nvidia-gpu-pcp/` (`export 7.0`, compatible Zabbix 7.0 / 7.4 / 8.0).
- Monitors any NVIDIA GPU via the `nvidiasmi` Python PCP PMDA (`0` forks/s) and `zabbix-agent2-plugin-pcp`.
- Includes per-GPU LLD (index, UUID, model name), VRAM percentage JS extraction, thermal/power/clock throttling triggers, ECC error triggers, missing GPU trigger, and collector health triggers.
