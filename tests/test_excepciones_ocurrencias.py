"""P6 y P7: excepciones del perfil también en el juicio y todas las ocurrencias por hallazgo
(decisión 20261210-excepciones-en-juicio-y-ocurrencias)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from dlc_audit.closure import cross_check
from dlc_audit.common import ROOT, line_key
from dlc_audit.escaneo import run_scan
from dlc_audit.validate import validate_run
from apoyo_ciclo import hallazgo, run_sintetico

SQL = "select a\n  , b\n  , c\n  , d\n  , e\nfrom t;\n"


class ExcepcionesJuicioTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def test_p6_scan_stores_every_active_exception_for_the_evaluator(self):
        root = self.base / "root"
        shutil.copytree(ROOT / "rules", root / "rules")
        shutil.copytree(ROOT / "profiles", root / "profiles")
        profile = json.loads((root / "profiles" / "default.json").read_text(encoding="utf-8"))
        profile["accepted_exceptions"] = [{"id": "EXC-T1", "repo": "objetivo", "rule_id": "TRN-005",
                                           "paths": ["config/*.py"], "reason": "valores de ejemplo",
                                           "approved_by": "usuario", "valid_from": "2026-01-01"}]
        (root / "profiles" / "default.json").write_text(json.dumps(profile), encoding="utf-8")
        target = self.base / "objetivo"
        target.mkdir()
        (target / "README.md").write_text("# x\n", encoding="utf-8")
        run = run_scan(target, root=root)
        self.assertEqual([e["id"] for e in run["coverage"]["exceptions_vigentes"]], ["EXC-T1"])

    def test_p6_validate_filters_judgment_findings_covered_by_an_exception(self):
        target = self.base / "t"
        (target / "config").mkdir(parents=True)
        (target / "config" / "valores.py").write_text("URL = 'http://ejemplo'\n", encoding="utf-8")
        f = hallazgo("", "config/valores.py", rule_id="TRN-005", detected_by="agent",
                     excerpt="URL = 'http://ejemplo'")
        del f["id"]
        run = run_sintetico([f], rule_versions={"TRN-005": "1.0.0"})
        run["schema_version"] = "1.0"
        run["target"]["path"] = str(target)
        run["coverage"]["exceptions_vigentes"] = [{"id": "EXC-T1", "repo": "t", "rule_id": "TRN-005",
                                                   "paths": ["config/*.py"], "reason": "valores de ejemplo",
                                                   "approved_by": "usuario"}]
        validate_run(run, assign_ids=True)
        self.assertEqual(run["findings"], [])
        self.assertEqual([e["id"] for e in run["coverage"]["accepted_exceptions"]], ["EXC-T1"])
        self.assertTrue(any("EXC-T1" in l for l in run["limitations"]))


class OcurrenciasTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.target = Path(self._tmp.name) / "objetivo"
        (self.target / "db").mkdir(parents=True)
        (self.target / "db" / "q.sql").write_text(SQL, encoding="utf-8")

    def test_p7_deterministic_finding_lists_every_occurrence(self):
        run = run_scan(self.target)
        f = next(x for x in run["findings"] if x["rule_id"] == "SQL-001")
        self.assertEqual(len(f["evidence"]), 3)
        self.assertEqual([o["line"] for o in f["occurrences"]], [2, 3, 4, 5])
        lines = SQL.splitlines()
        self.assertEqual([o["key"] for o in f["occurrences"]], [line_key(lines[i - 1]) for i in (2, 3, 4, 5)])

    def test_p7_validate_checks_occurrences_and_fills_keys(self):
        run = run_scan(self.target)
        f = next(x for x in run["findings"] if x["rule_id"] == "SQL-001")
        f["occurrences"] = [{"line": 2}, {"line": 99}]
        errors, _ = validate_run(run, self.target, assign_ids=True)
        self.assertTrue(any("ocurrencia" in e and "99" in e for e in errors), errors)
        f["occurrences"] = [{"line": 2}]
        errors, _ = validate_run(run, self.target, assign_ids=True)
        self.assertFalse([e for e in errors if "ocurrencia" in e], errors)
        self.assertEqual(f["occurrences"][0]["key"], line_key(SQL.splitlines()[1]))
        f["occurrences"][0]["key"] = "0000000000"
        errors, _ = validate_run(run, self.target)
        self.assertTrue(any("ocurrencia" in e for e in errors), errors)

    def test_p7_fixed_is_contradicted_only_if_a_listed_occurrence_persists(self):
        old = hallazgo("SQL-001-a", "db/q.sql", rule_id="SQL-001", severity="low")
        old["occurrences"] = [{"line": i, "key": k} for i, k in ((2, "k2"), (3, "k3"), (4, "k4"), (5, "k5"))]
        baseline = run_sintetico([old])
        cierre = {"findings": [{"id": "SQL-001-a", "status": "fixed"}]}
        quedan = hallazgo("SQL-001-b", "db/q.sql", rule_id="SQL-001", severity="low", excerpt="otra")
        quedan["occurrences"] = [{"line": 7, "key": "k5"}]
        check = cross_check({}, cierre, run_sintetico([quedan]), baseline)
        self.assertEqual(check["contradicted"], ["SQL-001-a"])
        nuevas = hallazgo("SQL-001-c", "db/q.sql", rule_id="SQL-001", severity="low", excerpt="otra")
        nuevas["occurrences"] = [{"line": 7, "key": "k9"}]
        check = cross_check({}, cierre, run_sintetico([nuevas]), baseline)
        self.assertEqual(check["contradicted"], [])


if __name__ == "__main__":
    unittest.main()
