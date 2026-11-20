#!/usr/bin/env python3
"""Exporte une sauvegarde de 10001, importe template_os_linux_fixed.yaml (T1) et vérifie 0 erreur speed."""
from __future__ import annotations

import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "zabbix-setup/common"))
import zbx_api  # noqa: E402


def main() -> int:
    tok = zbx_api.get_token()

    # 1. Export de sauvegarde de 10001 avant toute modification
    backup_path = REPO / "zabbix-templates/legacy/exports-serveur/10001-linux-by-zabbix-agent-pre-t1-2026-11-20.yaml"
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    backup_yaml = zbx_api.zbx(tok, "configuration.export", {"options": {"templates": ["10001"]}, "format": "yaml"})
    backup_path.write_text(str(backup_yaml), encoding="utf-8")
    print(f"[1/4] Sauvegarde exportée : {backup_path} ({backup_path.stat().st_size} octets)")

    # 2. Import non destructif du template officiel 8.0 corrigé (T1)
    tpl_path = HERE / "template_os_linux_fixed.yaml"
    rules = {
        "template_groups": {"createMissing": True, "updateExisting": True},
        "templates": {"createMissing": True, "updateExisting": True},
        "items": {"createMissing": True, "updateExisting": True},
        "triggers": {"createMissing": True, "updateExisting": True},
        "discoveryRules": {"createMissing": True, "updateExisting": True},
        "valueMaps": {"createMissing": True, "updateExisting": True},
        "graphs": {"createMissing": True, "updateExisting": True},
        "templateDashboards": {"createMissing": True, "updateExisting": True},
        "httptests": {"createMissing": True, "updateExisting": True},
    }
    res = zbx_api.zbx(tok, "configuration.import", {
        "format": "yaml",
        "rules": rules,
        "source": tpl_path.read_text(encoding="utf-8"),
    })
    print(f"[2/4] Import template_os_linux_fixed.yaml : {res}")

    # 3. Rechargement du cache serveur + sondage immédiat de net.if.get
    subprocess.run(["ssh", "-n", "root@192.168.0.16", "zabbix_server -R config_cache_reload"], check=True)
    time.sleep(3)
    items = zbx_api.zbx(tok, "item.get", {
        "hostids": ["10084", "10690", "10696", "10699"],
        "filter": {"key_": "net.if.get"},
        "output": ["itemid", "hostid"],
    })
    for it in items:
        zbx_api.zbx(tok, "task.create", {"type": 6, "request": {"itemid": it["itemid"]}})
    print(f"[3/4] Sondage net.if.get lancé sur {len(items)} hôtes, attente 6s...")
    time.sleep(6)

    # 4. Vérification des items speed en base Zabbix
    print("[4/4] État des items net.if.get.speed actifs en base Zabbix :")
    subprocess.run([
        "ssh", "-n", "root@192.168.0.16",
        'sudo -u postgres psql -d zabbix -c "SELECT h.host, i.key_, r.state, left(r.error, 90) '
        'FROM items i JOIN hosts h ON h.hostid=i.hostid LEFT JOIN item_rtdata r ON r.itemid=i.itemid '
        'WHERE i.key_ LIKE \'net.if.get.speed%\' AND i.status=0 AND i.flags=4 ORDER BY 1,2;"',
    ], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
