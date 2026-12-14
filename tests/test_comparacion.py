"""Vínculo de hallazgos entre rondas por regla y ubicación lógica (no por texto citado)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import unittest

from dlc_audit.closure import cross_check
from dlc_audit.common import match_findings
from dlc_audit.render import _delta


def finding(fid, rule="SQL-007", path="sql/a.sql", line=3, excerpt="when others then null;"):
    return {"id": fid, "rule_id": rule, "severity": "high", "title": "t",
            "evidence": [{"type": "file", "path": path, "line_start": line, "line_end": line, "excerpt": excerpt}]}


def run_of(findings, rev="aaa", run_id="r1"):
    return {"run_id": run_id, "target": {"revision": rev}, "findings": findings}


class ComparacionTests(unittest.TestCase):
    def test_same_finding_with_other_evidence_is_persistent(self):
        old = run_of([finding("SQL-007-aaaa", excerpt="when others then null;")])
        new = run_of([finding("SQL-007-bbbb", line=9, excerpt="when others then null; -- ok")], rev="bbb", run_id="r2")
        m = match_findings(old["findings"], new["findings"])
        self.assertEqual(len(m["pairs"]), 1)
        self.assertEqual(m["new"], [])
        self.assertEqual(m["resolved"], [])
        text = _delta(new, old)
        self.assertIn("| Persistentes | 1 |", text)
        self.assertIn("| Nuevos | 0 |", text)
        self.assertIn("| Resueltos | 0 |", text)

    def test_other_path_or_rule_is_not_linked(self):
        old = run_of([finding("A-1")])
        new = run_of([finding("A-2", path="sql/b.sql"), finding("B-1", rule="SQL-001")])
        m = match_findings(old["findings"], new["findings"])
        self.assertEqual(m["pairs"], [])
        self.assertEqual(len(m["new"]), 2)
        self.assertEqual(len(m["resolved"]), 1)

    def test_extra_findings_same_key_are_new_or_resolved(self):
        old = run_of([finding("A-1", line=1), finding("A-2", line=5)])
        new = run_of([finding("B-1", line=2)])
        m = match_findings(old["findings"], new["findings"])
        self.assertEqual(len(m["pairs"]), 1)
        self.assertEqual(len(m["resolved"]), 1)

    def test_partial_is_not_resolved(self):
        old = run_of([finding("SQL-007-aaaa")])
        new = run_of([], rev="bbb", run_id="r2")
        resuelto = _delta(new, old, {"statuses": {"SQL-007-aaaa": "fixed"}})
        self.assertIn("| Resueltos | 1 |", resuelto)
        parcial = _delta(new, old, {"statuses": {"SQL-007-aaaa": "partial"}})
        self.assertIn("| Resueltos | 0 |", parcial)
        self.assertIn("| Persistentes | 1 |", parcial)
        self.assertIn("cierre parcial", parcial)

    def test_cross_check_contradicts_fixed_with_other_evidence(self):
        old = run_of([finding("SQL-007-aaaa")])
        new = run_of([finding("SQL-007-bbbb", excerpt="when others then null; -- x")])
        cierre = {"findings": [{"id": "SQL-007-aaaa", "status": "fixed"}]}
        check = cross_check({"contradicted": []}, cierre, new, old)
        self.assertEqual(check["contradicted"], ["SQL-007-aaaa"])
        sin_baseline = cross_check({"contradicted": []}, cierre, new)
        self.assertEqual(sin_baseline["contradicted"], [])


if __name__ == "__main__":
    unittest.main()
