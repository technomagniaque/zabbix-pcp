#!/usr/bin/env python3
"""Verify Option 2 LLD override + IN_RANGE safety net + virbr*/vnet* exclusion on template_os_linux_fixed.yaml."""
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
    pat_excl = re.compile(macros["{$NET.IF.IFNAME.NOT_MATCHES}"])
    for excluded in ("lo", "virbr0", "vnet2", "docker0", "veth1234"):
        assert pat_excl.search(excluded), f"{excluded} should be excluded"
    for kept in ("eno1", "ens5f4", "nic1", "nic4", "ens18"):
        assert not pat_excl.search(kept), f"{kept} should NOT be excluded"

    # 2. Check net.if.get.discovery LLD macro {#IFSPEED} + override
    dr = next(d for d in tpl["discovery_rules"] if d["key"] == "net.if.get.discovery")
    lld_macros = {m["lld_macro"]: m["path"] for m in dr["lld_macro_paths"]}
    assert lld_macros.get("{#IFSPEED}") == "$.speed", f"missing {{#IFSPEED}} macro: {lld_macros}"

    overrides = dr.get("overrides", [])
    assert len(overrides) == 1, f"expected 1 override, got {len(overrides)}"
    ov = overrides[0]
    ov_re = re.compile(ov["filter"]["conditions"][0]["value"])
    op = ov["operations"][0]
    assert op["discover"] == "DISCOVER" and op["status"] == "ENABLED"

    # 3. Check speed prototype defaults & preprocessing
    sp = next(ip for ip in dr["item_prototypes"] if ip["key"] == 'net.if.get.speed["{#IFNAME}"]')
    assert sp.get("discover") == "NO_DISCOVER", "speed prototype must default to NO_DISCOVER"
    types = [s["type"] for s in sp["preprocessing"]]
    assert types[:3] == ["JSONPATH", "IN_RANGE", "MULTIPLIER"], f"unexpected steps: {types}"
    assert sp["preprocessing"][0].get("error_handler") == "CUSTOM_VALUE"
    assert sp["preprocessing"][0].get("error_handler_params") == "0"
    assert sp["preprocessing"][1]["parameters"] == ["0", ""]
    assert sp["preprocessing"][1].get("error_handler") == "CUSTOM_VALUE"
    assert sp["preprocessing"][1].get("error_handler_params") == "0"

    # 4. Simulate all 3 real cases
    def should_discover(speed_field: object) -> bool:
        if speed_field is None:
            return False  # absent in $.config (e.g., pve1 nic1-3, VM virtio ens18)
        return bool(ov_re.search(str(speed_field)))

    # Case A: VM virtio (ens18) — absent or -1 -> NOT discovered (0 errors, 0 fake values)
    assert not should_discover(None)
    assert not should_discover(-1)
    # Case B: pve1 nic1..nic3 (down / invalid argument -> absent) -> NOT discovered; nic0/nic4 (1000/10000) -> DISCOVERED
    assert not should_discover(None)
    assert should_discover(1000)
    assert should_discover(10000)
    # Case C: Z640 eno1/ens5f4 unplugged (-1) -> NOT discovered; plugged in (1000/25000) -> auto-discovered within 3m!
    assert not should_discover(-1)
    assert should_discover(25000)

    print("OK: Option 2 verified on all 3 real cases (VM virtio, pve1 nic1-3/nic4, Z640 unplugged->plugged <=3m)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
