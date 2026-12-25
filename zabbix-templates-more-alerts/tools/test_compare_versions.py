#!/usr/bin/env python3
"""Tests of compare_versions.py: every planted defect must be reported.

    python3 -B zabbix-templates-more-alerts/tools/test_compare_versions.py

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_versions as cv  # noqa: E402
import extend  # noqa: E402

U = "860e9764224a4784959beb4381d62e{:02x}"


def trigger(host: str, name: str, uuid: str, limit: str = "5") -> dict:
    return {"uuid": uuid, "name": name, "expression": f"last(/{host}/k.load)>{limit}", "priority": "WARNING",
            "opdata": "Now: {ITEM.LASTVALUE1}", "description": "Too high. Do this.",
            "tags": [{"tag": "scope", "value": "performance"}]}


def doc(host: str, first_uuid: int) -> dict:
    return {"zabbix_export": {"version": "7.0", "templates": [{
        "uuid": U.format(first_uuid), "template": host, "name": host,
        "macros": [{"macro": "{$X.INTERVAL}", "value": "1s", "description": "d"}],
        "items": [
            {"uuid": U.format(first_uuid + 1), "name": "Load", "key": "k.load", "delay": "{$X.INTERVAL}",
             "triggers": [trigger(host, "Load is high", U.format(first_uuid + 2))]},
            {"uuid": U.format(first_uuid + 3), "name": "Mem", "key": "k.mem", "delay": "30s"}],
        "discovery_rules": [{"uuid": U.format(first_uuid + 4), "name": "Disks", "key": "k.disks", "delay": "1h",
                             "item_prototypes": [{"uuid": U.format(first_uuid + 5), "name": "D",
                                                  "key": "k.disk[{#D}]", "delay": "1m"}]}],
    }], "graphs": [{"uuid": U.format(first_uuid + 6), "name": "G",
                    "graph_items": [{"color": "1A7C11", "item": {"host": host, "key": "k.load"}}]}]}}


NEW_ROW = ("| Load is very high | HIGH | 9 | why | which outage |\n")


class CompareTest(unittest.TestCase):
    def setUp(self) -> None:
        self.base = doc("Demo", 0x10)
        self.ext = doc("Demo extended alerts", 0x40)
        self.tpl = self.ext["zabbix_export"]["templates"][0]
        self.items = self.tpl["items"]

    def compare(self, declared: dict | None = None) -> list[str]:
        return cv.compare(self.base, self.ext, declared or {})

    def one(self, needle: str, declared: dict | None = None) -> None:
        errors = self.compare(declared)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn(needle, errors[0])

    # --- identical versions
    def test_same_content_under_another_name_and_uuid_passes(self) -> None:
        self.assertEqual(self.compare(), [])

    # --- error handling that Zabbix ignores
    def test_error_handler_on_javascript_is_refused(self) -> None:
        for kind in ("JAVASCRIPT", "TRIM", "STR_REPLACE", "DISCARD_UNCHANGED_HEARTBEAT"):
            self.items[1]["preprocessing"] = [{"type": "JSONPATH", "parameters": ["$.a"], "error_handler": "DISCARD_VALUE"},
                                              {"type": kind, "parameters": ["x"], "error_handler": "DISCARD_VALUE"}]
            errors = cv.check_error_handlers(self.ext)
            self.assertEqual(len(errors), 1, errors)
            self.assertIn(f"k.mem: step 2: Zabbix ignores error_handler on {kind}", errors[0])

    def test_error_handler_is_checked_in_prototypes(self) -> None:
        self.tpl["discovery_rules"][0]["item_prototypes"][0]["preprocessing"] = [
            {"type": "JAVASCRIPT", "parameters": ["return 1;"], "error_handler": "CUSTOM_VALUE", "error_handler_params": "0"}]
        self.assertEqual(len(cv.check_error_handlers(self.ext)), 1)

    def test_script_of_the_generators_passes(self) -> None:
        self.items[1]["preprocessing"] = extend.script("return 1;")
        self.assertEqual(cv.check_error_handlers(self.ext), [])

    # --- items and keys
    def test_changed_key_is_reported(self) -> None:
        self.items[1]["key"] = "k.memory"
        errors = self.compare()
        self.assertTrue(any("k.mem" in e and "missing" in e for e in errors), errors)
        self.assertTrue(any("k.memory" in e and "added" in e for e in errors), errors)

    def test_changed_item_field_is_reported(self) -> None:
        self.items[1]["delay"] = "10s"
        self.one("item:k.mem")

    def test_changed_preprocessing_is_reported(self) -> None:
        self.items[1]["preprocessing"] = [{"type": "CHANGE_PER_SECOND"}]
        self.one("preprocessing")

    def test_missing_item_is_reported(self) -> None:
        del self.items[1]
        self.one("missing")

    def test_added_item_needs_a_reason(self) -> None:
        self.items.append({"uuid": U.format(0x60), "name": "Oom", "key": "k.oom", "delay": "30s"})
        self.one("item:k.oom")
        self.assertEqual(self.compare({"added": {"item:k.oom": "needed by the OOM alert"}}), [])

    def test_empty_reason_is_not_a_reason(self) -> None:
        self.items.append({"uuid": U.format(0x60), "name": "Oom", "key": "k.oom", "delay": "30s"})
        self.one("item:k.oom", {"added": {"item:k.oom": " "}})

    def test_changed_prototype_is_reported(self) -> None:
        self.tpl["discovery_rules"][0]["item_prototypes"][0]["delay"] = "5m"
        self.one("k.disk[{#D}]")

    def test_changed_discovery_rule_is_reported(self) -> None:
        self.tpl["discovery_rules"][0]["delay"] = "5m"
        self.one("discovery:k.disks")

    # --- the rest of the original version
    def test_changed_trigger_is_reported_and_can_be_declared(self) -> None:
        self.items[0]["triggers"][0]["priority"] = "HIGH"
        self.one("trigger:Load is high")
        self.assertEqual(self.compare({"changed": {"trigger:Load is high": "reason"}}), [])

    def test_changed_macro_and_graph_are_reported(self) -> None:
        self.tpl["macros"][0]["value"] = "5s"
        self.ext["zabbix_export"]["graphs"][0]["graph_items"][0]["item"]["key"] = "k.mem"
        errors = self.compare()
        self.assertEqual(len(errors), 2, errors)

    def test_dependency_is_compared_by_name(self) -> None:
        dep = {"name": "No data", "expression": "nodata(/Demo/k.load,1m)=1"}
        self.base["zabbix_export"]["templates"][0]["items"][0]["triggers"][0]["dependencies"] = [dep]
        self.items[0]["triggers"][0]["dependencies"] = [dict(dep, expression="nodata(/Demo extended alerts/k.mem,1m)=1")]
        self.assertEqual(self.compare(), [])  # the trigger it points to is compared on its own
        self.items[0]["triggers"][0]["dependencies"][0]["name"] = "Other"
        self.one("dependencies")

    def test_stale_declaration_is_reported(self) -> None:
        self.one("item:k.gone", {"added": {"item:k.gone": "no longer there"}})

    # --- added triggers
    def add_trigger(self, **change) -> list[str]:
        t = trigger("Demo extended alerts", "Load is very high", U.format(0x61), "9")
        t["priority"] = "HIGH"  # as in NEW_ROW
        t.update(change)
        self.items[0]["triggers"].append({k: v for k, v in t.items() if v is not None})
        return cv.check_triggers(self.base, self.ext, NEW_ROW)

    def test_documented_trigger_passes(self) -> None:
        self.assertEqual(self.add_trigger(), [])
        self.assertEqual(self.compare(), [])

    def test_undocumented_trigger_is_reported(self) -> None:
        self.add_trigger()
        self.assertEqual(len(cv.check_triggers(self.base, self.ext, "nothing")), 1)

    def test_wrong_severity_in_comparison_is_reported(self) -> None:
        self.assertEqual(len(self.add_trigger(priority="AVERAGE")), 1)

    def test_row_of_a_removed_trigger_is_reported(self) -> None:
        self.assertEqual(len(cv.check_triggers(self.base, self.ext, NEW_ROW)), 1)

    def test_trigger_without_opdata_or_scope_is_reported(self) -> None:
        self.assertEqual(len(self.add_trigger(opdata=None, tags=[])), 2)

    # --- windows of the trend functions
    def windows(self, window: str, macro: str = "168h", field: str = "expression", key: str = "k.load") -> list[str]:
        self.tpl["macros"].append({"macro": "{$X.WINDOW}", "value": macro, "description": "d"})
        self.add_trigger(**{field: f"last(/H/{key})-trendmin(/H/{key},{window})>1"})
        return cv.check_trend_windows(self.ext)

    def test_trend_window_with_a_valid_unit_passes(self) -> None:
        for window in ("168h:now/h", "7d:now/d", "1h:now/h-1h", "24h:now/d", "1M:now/M-1y", "{$X.WINDOW}:now/h", '{$X.WINDOW:"{#D}"}:now/h'):
            self.setUp()
            self.assertEqual(self.windows(window), [], window)

    def test_trend_window_larger_than_its_shift_is_reported(self) -> None:
        for window in ("7d:now/h", "1w:now/d", "1M:now/w", "1y:now/M", "{$X.WINDOW}:now/h", '{$X.WINDOW:"{#D}"}:now/h'):
            self.setUp()
            errors = self.windows(window, macro="7d")
            self.assertEqual(len(errors), 1, window)
            self.assertIn("Load is very high", errors[0])

    def test_trend_window_in_a_recovery_expression_or_after_a_quoted_key_is_reported(self) -> None:
        self.assertEqual(len(self.windows("7d:now/h", field="recovery_expression")), 1)
        self.setUp()
        self.assertEqual(len(self.windows("7d:now/h", key='k["a,b)",{#D}]')), 1)

    def test_trend_window_that_cannot_be_read_is_reported(self) -> None:
        for window in ("{$X.UNKNOWN}:now/h", "168h", "3600:now/h", "7d:now"):
            self.setUp()
            self.assertEqual(len(self.windows(window)), 1, window)

    # --- quiet period of the alerts that count events
    def quiet(self, expression: str, recovery: str) -> list[str]:
        self.add_trigger(expression=expression, recovery_expression=recovery)
        return cv.check_quiet_periods(self.ext)

    def test_quiet_period_missing_from_the_problem_expression_is_reported(self) -> None:
        for key in ("k.load", 'k["a,b)",{#D}]'):
            for expression, recovery in ((f'changecount(/H/{key},24h,"dec")>=3', f'changecount(/H/{key},6h,"dec")=0'), (f"sum(/H/{key},1h)>=100", f"sum(/H/{key},15m)<5"),
                                         (f'count(/H/{key},1h,"gt","0")>=3', f'count(/H/{key},30m,"gt","0")=0'), (f"last(/H/{key})-min(/H/{key},1h)>=5", f"last(/H/{key})-min(/H/{key},30m)=0")):
                self.setUp()
                self.assertEqual(len(self.quiet(expression, recovery)), 1, expression)
                self.setUp()
                self.assertEqual(self.quiet(f"{expression} and {recovery.replace('=0', '>0').replace('<5', '>=5')}", recovery), [], expression)

    def test_other_shorter_recovery_windows_pass(self) -> None:
        for expression, recovery in (("min(/H/k.load,15m)>90", "max(/H/k.load,5m)<80"), ("count(/H/k.load,30m)>=20 and min(/H/k.load,30m)>90", "count(/H/k.load,15m)=0"),
                                     ('changecount(/H/k.load,24h,"dec")>=3', 'changecount(/H/k.other,6h,"dec")=0')):
            self.setUp()
            self.assertEqual(self.quiet(expression, recovery), [], expression)

    # --- end of a dependent alert, lost until the next stored value
    def late(self, steps: list[dict] | None, expression: str = "last(/H/k.load)>3", other: str = "last(/H/k.load)>5", recovery: str | None = None) -> list[str]:
        self.items[0]["preprocessing"] = steps or []
        self.add_trigger(name="Load is critical", expression=other)
        self.add_trigger(name="Load is raised", expression=expression, recovery_expression=recovery, dependencies=[{"name": "Load is critical", "expression": other}])
        return cv.check_late_closing(self.ext)

    @staticmethod
    def heartbeat(value: str) -> list[dict]:
        return [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [value]}]

    def test_dependent_alert_that_waits_for_a_rare_value_is_reported(self) -> None:
        self.tpl["macros"].append({"macro": "{$X.HEARTBEAT}", "value": "1h", "description": "d"})
        for steps in (self.heartbeat("6h"), self.heartbeat("301"), self.heartbeat("{$X.HEARTBEAT}"), self.heartbeat("{$X.UNKNOWN}"), [{"type": "DISCARD_UNCHANGED", "parameters": [""]}]):
            self.items[0]["triggers"] = []
            errors = self.late(steps)
            self.assertEqual(len(errors), 1, steps)
            self.assertIn("Load is raised", errors[0])

    def test_dependent_alert_evaluated_often_passes(self) -> None:
        rare = self.heartbeat("6h")
        for steps, extra in ((None, {}), (self.heartbeat("1m"), {}), (self.heartbeat("5m"), {}), (rare, {"other": "last(/H/k.mem)>5"}),
                             (rare, {"expression": "last(/H/k.load)>3 and last(/H/k.mem)>0"}), (rare, {"recovery": "last(/H/k.load)<3 or last(/H/k.mem)=0"}),
                             (rare, {"expression": "last(/H/k.load)>3 and nodata(/H/k.load,1h)=0"})):
            self.setUp()
            self.assertEqual(self.late(steps, **extra), [], (steps, extra))

    # --- UUID
    def test_shared_uuid_is_reported(self) -> None:
        self.assertEqual(cv.check_uuids(self.base, self.ext), [])
        self.items[0]["uuid"] = self.base["zabbix_export"]["templates"][0]["items"][0]["uuid"]
        self.assertEqual(len(cv.check_uuids(self.base, self.ext)), 1)

    def test_inputs_are_not_modified(self) -> None:
        before = copy.deepcopy((self.base, self.ext))
        self.compare()
        self.assertEqual(before, (self.base, self.ext))


if __name__ == "__main__":
    unittest.main()
