"""H-16: sin remoto, el cierre avisa de que no se ha comprobado la punta de la rama. Un fallo al consultar el
remoto (red, acceso) se distingue de una rama inexistente."""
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


class RemotoTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.repo = build_target(self.base)
        self.run_doc = run_scan(self.repo)
        self.head = git(self.repo, "rev-parse", "HEAD")

    def cierre(self):
        return {"run_id": self.run_doc["run_id"], "base_revision": self.run_doc["target"]["revision"],
                "head_revision": self.head, "branch": "main", "out_of_scope_changes": [],
                "findings": [{"id": f["id"], "status": "not_fixed", "note": "pendiente"}
                             for f in self.run_doc["findings"]]}

    def test_sin_remoto_avisa(self):
        check = check_closure(self.run_doc, self.cierre(), self.repo, remote=None)
        self.assertTrue(any("sin remoto" in w for w in check["warnings"]), check["warnings"])

    def test_fallo_de_red_no_se_diagnostica_como_rama_inexistente(self):
        check = check_closure(self.run_doc, self.cierre(), self.repo, remote=str(self.base / "no-existe.git"))
        joined = " ".join(check["errors"])
        self.assertIn("no se pudo consultar el remoto", joined)
        self.assertNotIn("no existe en el remoto", joined)


if __name__ == "__main__":
    unittest.main()
