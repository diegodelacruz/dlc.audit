"""H-09 (decisión Q4): en un hallazgo `fixed`, commits, files y verification son obligatorios (error). El cierre
reporta todos los campos que faltan en una sola pasada."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import tempfile
import unittest
from pathlib import Path

from dlc_audit.closure import check_closure
from dlc_audit.escaneo import run_scan
from test_audit import build_target
from test_protocol import git


class FixedCamposTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.repo = build_target(self.base)
        self.run_doc = run_scan(self.repo)
        (self.repo / "NOTAS.md").write_text("extra\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "extra")
        self.head = git(self.repo, "rev-parse", "HEAD")
        self.fid = self.run_doc["findings"][0]["id"]

    def check(self, item: dict):
        findings = [{"id": f["id"], "status": "not_fixed", "note": "pendiente"} for f in self.run_doc["findings"]]
        findings[0] = {"id": self.fid, **item}
        cierre = {"run_id": self.run_doc["run_id"], "base_revision": self.run_doc["target"]["revision"],
                  "head_revision": self.head, "branch": "main", "findings": findings, "out_of_scope_changes": []}
        return check_closure(self.run_doc, cierre, self.repo)

    def test_fixed_sin_files_ni_verification_da_los_dos_errores_a_la_vez(self):
        check = self.check({"status": "fixed", "commits": [self.head]})
        joined = " ".join(check["errors"])
        self.assertIn("files", joined)
        self.assertIn("verification", joined)

    def test_fixed_completo_no_da_error(self):
        check = self.check({"status": "fixed", "commits": [self.head], "files": ["app.py"],
                            "verification": "pytest y revisión manual"})
        self.assertFalse([e for e in check["errors"] if self.fid in e])


if __name__ == "__main__":
    unittest.main()
