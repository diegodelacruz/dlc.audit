"""P13: dlc.audit comprueba su propio estado antes de auditar (decisión 20261210-estado-del-auditor)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dlc_audit import ciclo as cli_mod
from dlc_audit.__main__ import main as cli_main
from apoyo_ciclo import commit, git


class EstadoAuditorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)
        origen = self.base / "origen-auditor"
        origen.mkdir()
        git(origen, "init", "-q", "-b", "main")
        commit(origen, {"rules/x.json": "{}\n"}, "inicial")
        self.root = self.base / "auditor"
        subprocess.run(["git", "clone", "-q", str(origen), str(self.root)], check=True, capture_output=True)

    def test_p13_clean_and_pushed_auditor_has_no_errors(self):
        self.assertEqual(cli_mod.auditor_errors(self.root), [])

    def test_p13_uncommitted_rule_change_is_an_error(self):
        (self.root / "rules" / "x.json").write_text('{"cambio": 1}\n', encoding="utf-8")
        errs = cli_mod.auditor_errors(self.root)
        self.assertTrue(errs and all(e.startswith("dlc.audit") for e in errs), errs)

    def test_p13_unpushed_commit_is_an_error(self):
        commit(self.root, {"profiles/p.json": "{}\n"}, "sin push")
        self.assertTrue(cli_mod.auditor_errors(self.root))

    def test_p13_scan_stops_when_the_auditor_is_not_reproducible(self):
        target = self.base / "objetivo"
        target.mkdir()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), \
                mock.patch("dlc_audit.ciclo.auditor_errors", return_value=["dlc.audit: cambios sin commit"]):
            code = cli_main(["scan", str(target)])
        self.assertEqual(code, 1)
        self.assertIn("ERROR: dlc.audit: cambios sin commit", buf.getvalue())
        self.assertIn("No se generaron hallazgos.", buf.getvalue())
        self.assertFalse((self.base / "wd" / "runs").exists())


if __name__ == "__main__":
    unittest.main()
