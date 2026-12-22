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

    def test_real_repo_has_no_gap(self):
        errs = cc.run(ROOT / "zabbix-templates")
        self.assertEqual(errs, [], "\n".join(errs))


if __name__ == "__main__":
    unittest.main()
