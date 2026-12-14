"""`baseline` en modo local (reauditoría por la CLI): trae el baseline y las decisiones desde la carpeta del ciclo."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import aislamiento
aislamiento.comprobar()

import dlc_audit.ciclo as ciclo  # noqa: E402
from dlc_audit.__main__ import main  # noqa: E402

GIT = ["git", "-c", "user.name=u", "-c", "user.email=u@example.invalid"]


def git(cwd, *args) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


class BaselineLocalTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.repo = self.tmp / "usuario" / "repo"
        self.repo.mkdir(parents=True)
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "app.py").write_text("def run(x):\n    return eval(x)\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "branch", "A")
        self.patches = [mock.patch.dict("os.environ", {"DLC_AUDIT_WORKDIR": str(self.tmp / "base")}),
                        mock.patch.object(ciclo, "auditor_errors", return_value=[])]
        for p in self.patches:
            p.start()
        self.addCleanup(aislamiento.restaurar_workdir)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self._tmp.cleanup()

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(list(args))
        return rc, buf.getvalue()

    def test_baseline_local_trae_la_ronda_y_sus_decisiones(self):
        self.cli("fetch", str(self.repo), "--ref", "A")
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main")
        self.assertEqual(rc, 0, out)
        ronda = Path([l for l in out.splitlines() if l.startswith("Archivo: ")][0].removeprefix("Archivo: "))
        run_id = json.loads(ronda.read_text(encoding="utf-8"))["run_id"]
        fp = json.loads(ronda.read_text(encoding="utf-8"))["findings"][0]["id"]
        rc, out = self.cli("decide", str(ronda), "--finding", fp, "--tipo", "falso_positivo", "--motivo", "prueba",
                           "--aprobado-por", "Diego", "--confirmacion", "confirmo esta decisión de prueba")
        self.assertEqual(rc, 0, out)
        rc, out = self.cli("baseline", str(self.repo), "--run-id", run_id, "--ref", "A")
        self.assertEqual(rc, 0, out)
        self.assertIn("Decisiones del ciclo: 1", out)
        base = Path([l for l in out.splitlines() if l.startswith("Baseline: ")][0].removeprefix("Baseline: "))
        self.assertEqual(json.loads(base.read_text(encoding="utf-8"))["run_id"], run_id)


if __name__ == "__main__":
    unittest.main()
