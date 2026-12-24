#!/usr/bin/env python3
"""Contrôle de conformité transversal des templates Zabbix de ce dépôt.

Vérifie, pour chaque dossier de ``zabbix-templates/`` (hors ``legacy``,
``bin-php``, ``upstream-patches``, ``tools``), les exigences de publication
dans ``zabbix/community-templates`` (modèle : ``rmon/``) :

* fichiers : README.md, README.fr.md, LICENSE, au moins un ``template_*.yaml`` ;
* YAML valide, ``zabbix_export.version`` 7.0 ou plus récent ;
* UUID : 32 hex minuscules, version 4 (RFC 4122), uniques dans tout le dépôt ;
* ``vendor``, ``description`` et ``groups`` présents sur chaque template ;
* chaque macro ``{$NOM}`` utilisée est déclarée dans ``macros`` avec une description ;
* chaque déclencheur a une ``priority`` et une ``description`` ;
* aucun déclencheur ne lit un élément à ``history: 0`` : Zabbix 8.0 ne l'évalue jamais ;
* aucun ``error_handler`` sur un type d'étape où Zabbix l'ignore sans rien dire (JavaScript, remplacement…) ;
* aucune donnée propre au homelab ni secret apparent (adresses privées,
  courriels, jetons).

* pour les templates qui ont un ``tools/generate_template.py`` : le YAML est
  identique à la sortie du générateur (``generate_template.py --check``) ;
  un correctif fait seulement dans le YAML serait écrasé à la régénération.

Usage : ``python3 check_conformity.py [RACINE]`` ; code de sortie 1 si une
erreur est trouvée, 2 si RACINE n'est pas un dossier. Dépendance : PyYAML (paquet ``python3-yaml``).
SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import yaml

IGNORED_DIRS = {"legacy", "bin-php", "upstream-patches", "tools", ".cache"}
UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
MACRO_NAME_RE = re.compile(r"^\{\$([A-Z0-9_.]+)")
MACRO_USE_RE = re.compile(r"\{\$([A-Z0-9_.]+)(?::[^}]*)?\}")
# Le préfixe/suffixe négatif évite de prendre un fragment d'OID (1.3.6.1.4.1.x.10.1.1.1) pour une IP.
PRIVATE_IP_RE = re.compile(
    r"(?<![\d.])(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(?![\d]|\.\d)")
# Types d'objets dont l'UUID peut légitimement être partagé entre templates.
SHARED_UUID_PATHS = ("/template_groups", "/value_maps", "/groups")
# Exclut seulement les noms d'unités systemd (pcp2zabbix@fast.service, .socket, .timer, .target) ;
# un nom de fichier comme x@y.yaml serait signalé.
EMAIL_RE = re.compile(
    r"\b[\w.+-]+@[\w-]+\.(?!service\b|socket\b|timer\b|target\b)[\w.-]+\b")
SECRET_RE = re.compile(
    r"(?i)(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9+/=_-]{12,}")
MIN_VERSION = (7, 0)
PRIORITIES = ["NOT_CLASSIFIED", "INFO", "WARNING", "AVERAGE", "HIGH", "DISASTER"]
# Dépendances inter-sources admises (dossier -> raison). Règle : un déclencheur de gravité
# AVERAGE ou plus ne dépend d'un autre déclencheur que si les deux lisent la même source
# (même item racine en remontant les master_item). Sinon une panne de l'autre collecteur
# réduirait au silence une alerte dont les données arrivent encore.
DEPENDENCY_SOURCE_EXCEPTIONS = {
    "ubiquiti-airmax-ac": "toute la collecte passe par SNMP : « No SNMP data collection » couvre tout",
    "linux-hw-gpu": "un seul fichier lu par vfs.file.contents et daté par vfs.file.time",
    "zabbix-server-pg-web": "un seul fichier lu par vfs.file.contents et daté par vfs.file.time",
    "nut": "un seul fichier d'exporteur ; nut.exporter.config signale son état",
}


def _walk(node, path=""):
    """Génère (chemin, valeur) pour chaque nœud du document YAML."""
    yield path, node
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, f"{path}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]")


def _parse_version(text) -> tuple:
    try:
        return tuple(int(p) for p in str(text).split(".")[:2])
    except ValueError:
        return (0, 0)


def check_files(folder: Path) -> list[str]:
    errors = []
    for name in ("README.md", "README.fr.md", "LICENSE"):
        if not (folder / name).is_file():
            errors.append(f"{folder.name}: fichier manquant {name}")
    if not list(folder.glob("template_*.yaml")):
        errors.append(f"{folder.name}: aucun template_*.yaml")
    return errors


# Dépendances inter-sources admises déclencheur par déclencheur : (dossier, nom du déclencheur) -> raison.
DEPENDENCY_SOURCE_TRIGGER_EXCEPTIONS = {
    ("linux-pcp", "PCP pcp2zabbix@fast service is down"):
        "état d'un service : inutile d'alerter deux fois quand pmcd est arrêté",
    ("linux-pcp", "PCP fast telemetry (1s) stopped arriving"):
        "état de la télémétrie rapide : dépend de l'arrêt de pmcd, sa cause",
}


def check_dependency_sources(label: str, folder: str, export: dict) -> list[str]:
    """Signale les dépendances (gravité AVERAGE+) entre déclencheurs de sources différentes."""
    if folder in DEPENDENCY_SOURCE_EXCEPTIONS:
        return []
    errors: list[str] = []
    for tpl in export.get("templates") or []:
        nodes = list(tpl.get("items") or [])
        for rule in tpl.get("discovery_rules") or []:
            nodes += rule.get("item_prototypes") or []
        master = {i["key"]: (i.get("master_item") or {}).get("key") for i in nodes if "key" in i}

        def root(key):
            seen = set()
            while master.get(key) and key not in seen:
                seen.add(key)
                key = master[key]
            return key

        def sources(expr):
            return {root(k) for k in master if re.search(r"/" + re.escape(k) + r"[,)]", expr)}

        trigs = []
        for i in nodes:
            trigs += (i.get("triggers") or []) + (i.get("trigger_prototypes") or [])
        for rule in tpl.get("discovery_rules") or []:
            trigs += rule.get("trigger_prototypes") or []
        for t in trigs:
            if PRIORITIES.index(t.get("priority", "NOT_CLASSIFIED")) < 3:
                continue
            if (folder, t["name"]) in DEPENDENCY_SOURCE_TRIGGER_EXCEPTIONS:
                continue
            mine = sources(t["expression"])
            for dep in t.get("dependencies") or []:
                if mine and not (mine & sources(dep["expression"])):
                    errors.append(f"{label}: «{t['name']}» ({t.get('priority')}) dépend de «{dep['name']}» "
                                  "qui lit une autre source de données")
    return errors


def check_history(label: str, export: dict) -> list[str]:
    """Un déclencheur (nodata() compris) ne peut pas lire un élément qui ne garde pas d'historique."""
    without = set()
    for tpl in export.get("templates") or []:
        nodes = list(tpl.get("items") or [])
        for rule in tpl.get("discovery_rules") or []:
            nodes += rule.get("item_prototypes") or []
        without |= {f"/{tpl.get('template')}/{i['key']}" for i in nodes if str(i.get("history")) == "0" and "key" in i}
    errors = []
    for p, node in _walk(export):
        if isinstance(node, dict) and "expression" in node and "name" in node and "/dependencies" not in p:
            text = f"{node['expression']} {node.get('recovery_expression', '')}"
            errors += [f"{label}: «{node['name']}» lit {ref}, sans historique (history: 0)"
                       for ref in sorted(without) if re.search(re.escape(ref) + r"[,)]", text)]
    return errors


# Types d'étape où Zabbix garde « personnalisé en cas d'échec » ; ailleurs, l'import l'efface sans message.
WITH_ERROR_HANDLER = set("""MULTIPLIER REGEX BOOL_TO_DECIMAL OCTAL_TO_DECIMAL HEX_TO_DECIMAL SIMPLE_CHANGE CHANGE_PER_SECOND XMLPATH
    JSONPATH IN_RANGE MATCHES_REGEX NOT_MATCHES_REGEX CHECK_JSON_ERROR CHECK_XML_ERROR CHECK_REGEX_ERROR PROMETHEUS_PATTERN
    PROMETHEUS_TO_JSON CSV_TO_JSON CHECK_NOT_SUPPORTED XML_TO_JSON SNMP_WALK_VALUE SNMP_WALK_TO_JSON SNMP_GET_VALUE""".split())


def check_error_handlers(label: str, export: dict) -> list[str]:
    errors = []
    for _, node in _walk(export):
        if isinstance(node, dict):
            for n, step in enumerate(node.get("preprocessing") or [], 1):
                if "error_handler" in step and step.get("type") not in WITH_ERROR_HANDLER:
                    errors.append(f"{label}: {node.get('key')}: étape {n}: Zabbix ignore error_handler sur {step.get('type')}")
    return errors


def check_template_file(path: Path, seen_uuids: dict) -> list[str]:
    errors: list[str] = []
    label = f"{path.parent.name}/{path.name}"
    text = path.read_text(encoding="utf-8")
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return [f"{label}: YAML invalide ({exc})"]
    export = doc.get("zabbix_export") if isinstance(doc, dict) else None
    if not isinstance(export, dict):
        return [f"{label}: clé racine zabbix_export absente"]
    if _parse_version(export.get("version")) < MIN_VERSION:
        errors.append(f"{label}: version d'export {export.get('version')!r} < 7.0")

    for p, node in _walk(export):
        if isinstance(node, dict) and "uuid" in node:
            u = str(node["uuid"])
            if not UUID_RE.match(u):
                errors.append(f"{label}: UUID invalide {u} ({p})")
            elif any(s in p for s in SHARED_UUID_PATHS):
                continue
            elif u in seen_uuids and seen_uuids[u] != (label, p):
                errors.append(f"{label}: UUID {u} déjà utilisé par {seen_uuids[u][0]}")
            else:
                seen_uuids[u] = (label, p)

    errors += check_dependency_sources(label, path.parent.name, export)
    errors += check_history(label, export)
    errors += check_error_handlers(label, export)

    for tpl in export.get("templates") or []:
        name = tpl.get("template", "?")
        for field in ("vendor", "description", "groups"):
            if not tpl.get(field):
                errors.append(f"{label}: template «{name}» sans {field}")
        declared = {m.get("macro"): m for m in tpl.get("macros") or []}
        # Une macro déclarée avec contexte ({$X:"a"}) déclare aussi le nom de base X.
        declared_names = {m.group(1) for k in declared
                          if (m := MACRO_NAME_RE.match(str(k)))}
        for macro, m in declared.items():
            if not m.get("description"):
                errors.append(f"{label}: macro {macro} sans description")
        body = yaml.safe_dump({k: v for k, v in tpl.items() if k != "macros"})
        for used in sorted(set(MACRO_USE_RE.findall(body))):
            if used.startswith("#"):
                continue
            if used not in declared_names and not _is_builtin(used):
                errors.append(f"{label}: macro {{${used}}} utilisée mais non déclarée")
        for p, node in _walk(tpl):
            # Les entrées de « dependencies » ont aussi name+expression : on les exclut.
            if (isinstance(node, dict) and "expression" in node and "name" in node
                    and "/dependencies" not in p and not node.get("description")):
                errors.append(f"{label}: déclencheur sans description ({p})")

    for lineno, line in enumerate(text.splitlines(), 1):
        if PRIVATE_IP_RE.search(line):
            errors.append(f"{label}:{lineno}: adresse privée (donnée du homelab)")
        if EMAIL_RE.search(line):
            errors.append(f"{label}:{lineno}: adresse courriel")
        if SECRET_RE.search(line):
            errors.append(f"{label}:{lineno}: secret apparent")
    return errors


def _is_builtin(name: str) -> bool:
    """Macros fournies par Zabbix (non déclarées dans le template)."""
    return name.startswith(("HOST.", "ITEM.", "TRIGGER.", "EVENT."))


def check_generator(folder: Path) -> list[str]:
    """Le YAML versionné doit être celui que produit generate_template.py."""
    gen = folder / "tools" / "generate_template.py"
    if not gen.is_file():
        return []
    try:
        res = subprocess.run([sys.executable, "-B", str(gen), "--check"],
                             capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        return [f"{folder.name}: generate_template.py --check inexécutable ({exc})"]
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip().splitlines()
        return [f"{folder.name}: generate_template.py --check échoue"
                + (f" ({detail[-1]})" if detail else "")]
    return []


def run(root: Path, generators: bool = True) -> list[str]:
    errors: list[str] = []
    seen: dict = {}
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        if folder.name in IGNORED_DIRS or folder.name.startswith("."):
            continue
        errors += check_files(folder)
        if generators:
            errors += check_generator(folder)
        for tpl in sorted(folder.glob("template_*.yaml")):
            errors += check_template_file(tpl, seen)
    return errors


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent
    if not root.is_dir():
        print(f"ERREUR dossier introuvable : {root}", file=sys.stderr)
        return 2
    errors = run(root)
    for e in errors:
        print("ERREUR", e)
    print(f"{len(errors)} erreur(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
