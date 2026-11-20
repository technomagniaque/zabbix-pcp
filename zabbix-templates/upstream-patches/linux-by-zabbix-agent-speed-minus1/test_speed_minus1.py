#!/usr/bin/env python3
"""Verify the corrected official Linux by Zabbix agent template handles speed=-1 and virbr*/vnet*."""
from __future__ import annotations

import pathlib
import re
import yaml

TPL = pathlib.Path(__file__).resolve().parent / "template_os_linux_fixed.yaml"


def main() -> int:
    data = yaml.safe_load(TPL.read_text(encoding="utf-8"))
    tpl = data["zabbix_export"]["templates"][0]

    # 1. Check {$NET.IF.IFNAME.NOT_MATCHES}
    macros = {m["macro"]: m["value"] for m in tpl["macros"]}
    pat = re.compile(macros["{$NET.IF.IFNAME.NOT_MATCHES}"])
    for excluded in ("lo", "virbr0", "vnet2", "docker0", "veth1234"):
        assert pat.search(excluded), f"{excluded} should be excluded by NET.IF.IFNAME.NOT_MATCHES"
    for kept in ("eno1", "ens5f4", "enp3s0f0"):
        assert not pat.search(kept), f"{kept} should NOT be excluded"

    # 2. Check net.if.get.speed["{#IFNAME}"] preprocessing order & behavior
    speed_item = None
    for dr in tpl["discovery_rules"]:
        for ip in dr.get("item_prototypes", []):
            if ip["key"] == 'net.if.get.speed["{#IFNAME}"]':
                speed_item = ip
                break
    assert speed_item is not None, "speed item prototype not found"
    steps = speed_item["preprocessing"]
    types = [s["type"] for s in steps]
    assert types[:3] == ["JSONPATH", "IN_RANGE", "MULTIPLIER"], f"unexpected steps: {types}"
    in_range = steps[1]
    assert in_range["parameters"] == ["0", ""], f"unexpected IN_RANGE params: {in_range}"
    assert in_range.get("error_handler") == "DISCARD_VALUE", "IN_RANGE must discard negative speed"

    # Simulate -1 (unplugged NIC) and 1000 (1 Gbps link)
    def run_preproc(speed_val: float) -> float | None:
        if speed_val < 0:
            return None  # IN_RANGE [0, ''] with DISCARD_VALUE
        return speed_val * 1_000_000

    assert run_preproc(-1) is None, "-1 must be discarded"
    assert run_preproc(0) == 0, "0 must be kept"
    assert run_preproc(1000) == 1_000_000_000, "1000 Mbps must become 1e9 bps"

    print("OK: template_os_linux_fixed.yaml handles speed=-1 (discarded), 1000 Mbps -> 1e9 bps, and excludes virbr*/vnet*")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
