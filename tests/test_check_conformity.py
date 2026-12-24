"""Tests de zabbix-templates/tools/check_conformity.py (unittest, sans réseau)."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "check_conformity", ROOT / "zabbix-templates" / "tools" / "check_conformity.py")
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)

GOOD_UUID = "860e9764224a4784959beb4381d62e2a"
GOOD = """
zabbix_export:
  version: '7.0'
  templates:
  - uuid: 860e9764224a4784959beb4381d62e2a
    template: T
    description: d
    vendor: {name: v, version: '1'}
    groups: [{name: Templates}]
    macros:
    - macro: '{$X.INTERVAL}'
      value: 1s
      description: intervalle
    items:
    - uuid: b2d1e8fbd86c476d87fb4d0cb0c38061
      name: i
      key: k
      delay: '{$X.INTERVAL}'
"""


class Conformity(unittest.TestCase):
    def check(self, text, seen=None):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "template_t.yaml"
            p.write_text(text, encoding="utf-8")
            return cc.check_template_file(p, {} if seen is None else seen)

    def test_good(self):
        self.assertEqual(self.check(GOOD), [])

    def test_bad_uuid(self):
        errs = self.check(GOOD.replace(GOOD_UUID, "00000000000000000000000000000000"))
        self.assertTrue(any("UUID invalide" in e for e in errs))

    def test_undeclared_macro(self):
        errs = self.check(GOOD.replace("delay: '{$X.INTERVAL}'", "delay: '{$Y.INTERVAL}'"))
        self.assertTrue(any("non déclarée" in e for e in errs))

    def test_private_ip_and_old_version(self):
        errs = self.check(GOOD.replace("description: d", "description: host 192.168.0.9")
                          .replace("'7.0'", "'6.0'"))
        self.assertTrue(any("adresse privée" in e for e in errs))
        self.assertTrue(any("< 7.0" in e for e in errs))

    def test_duplicate_uuid_across_files(self):
        seen = {}
        self.check(GOOD, seen)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "template_t.yaml"
            p.write_text(GOOD, encoding="utf-8")
            errs = cc.check_template_file(p, seen)
        self.assertTrue(any("déjà utilisé" in e for e in errs))

    def test_missing_files(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(len(cc.check_files(Path(d))), 4)

    def test_context_macro_declared(self):
        text = GOOD.replace("- macro: '{$X.INTERVAL}'", "- macro: '{$X.INTERVAL:\"a\"}'")
        self.assertEqual(self.check(text), [])

    def test_missing_root_gives_exit_code_2(self):
        self.assertEqual(cc.main(["check_conformity.py", "/nonexistent-dir-xyz"]), 2)

    def test_generator_out_of_date_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "t"
            (folder / "tools").mkdir(parents=True)
            (folder / "tools" / "generate_template.py").write_text(
                "import sys\nsys.exit(1)\n", encoding="utf-8")
            errs = cc.check_generator(folder)
        self.assertEqual(len(errs), 1)
        self.assertIn("--check échoue", errs[0])

    # --- dépendances entre déclencheurs : même source de données exigée ---
    @staticmethod
    def _export(dep_expr):
        def item(key, master=None, **kw):
            d = {"key": key, **kw}
            if master:
                d["master_item"] = {"key": master}
            return d
        data = {"name": "donnée", "priority": "HIGH", "expression": "last(/T/ecc)>0",
                "dependencies": [{"name": "dep", "expression": dep_expr}]}
        return {"templates": [{"items": [
            item("fast", triggers=[{"name": "dep", "priority": "HIGH", "expression": "nodata(/T/fast,60s)=1"}]),
            item("slow"),
            item("ecc", master="slow", triggers=[data]),
            item("cpu", master="fast"),
        ]}]}

    def test_dependency_on_other_source_is_reported(self):
        errs = cc.check_dependency_sources("t/x.yaml", "t", self._export("nodata(/T/fast,60s)=1"))
        self.assertEqual(len(errs), 1)
        self.assertIn("autre source", errs[0])

    def test_dependency_on_same_source_is_accepted(self):
        self.assertEqual(
            cc.check_dependency_sources("t/x.yaml", "t", self._export("nodata(/T/slow,60s)=1")), [])

    def test_dependency_exception_folder_is_honored(self):
        folder = next(iter(cc.DEPENDENCY_SOURCE_EXCEPTIONS))
        self.assertEqual(
            cc.check_dependency_sources("t/x.yaml", folder, self._export("nodata(/T/fast,60s)=1")), [])

    def test_low_severity_is_not_checked(self):
        ex = self._export("nodata(/T/fast,60s)=1")
        ex["templates"][0]["items"][2]["triggers"][0]["priority"] = "WARNING"
        self.assertEqual(cc.check_dependency_sources("t/x.yaml", "t", ex), [])

    def test_trigger_on_item_without_history_is_reported(self):
        trigger = """
      history: '%s'
      triggers:
      - uuid: 7f9d17c07abb4fabbf6fdca5f6d4dcf1
        name: muet
        expression: nodata(/T/k,30s)=1
        priority: HIGH
        description: d
"""
        self.assertTrue(any("sans historique" in e for e in self.check(GOOD.rstrip() + trigger % "0")))
        self.assertEqual(self.check(GOOD.rstrip() + trigger % "60d"), [])

    def test_error_handler_ignored_by_zabbix_is_reported(self):
        step = """
      preprocessing:
      - type: %s
        parameters: ['x']
        error_handler: DISCARD_VALUE
"""
        self.assertTrue(any("ignore error_handler" in e for e in self.check(GOOD.rstrip() + step % "JAVASCRIPT")))
        self.assertEqual(self.check(GOOD.rstrip() + step % "NOT_MATCHES_REGEX"), [])

    def test_real_repo_has_no_gap(self):
        errs = cc.run(ROOT / "zabbix-templates")
        self.assertEqual(errs, [], "\n".join(errs))


if __name__ == "__main__":
    unittest.main()
