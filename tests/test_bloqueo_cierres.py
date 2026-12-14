"""Bloqueo del ciclo en closure, decide y purge --ciclo (decisión A). Dos cierres de la misma ronda no pasan a la vez:
la prueba usa un proceso hijo real que mantiene el bloqueo mientras el proceso principal intenta cerrar."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import aislamiento
aislamiento.comprobar()
import dlc_audit.ciclo as ciclo
from dlc_audit.__main__ import main
from dlc_audit.memoria import Bloqueo

ROOT = Path(__file__).resolve().parent.parent
GIT = ["git", "-c", "user.name=usuario", "-c", "user.email=usuario@example.invalid"]
README = "# Demo\n\nRepositorio de prueba inventado para el bloqueo del ciclo.\n\n## Uso\n\nEjecute el script.\n"
FRASE = "confirmo el cierre de este ciclo local"


def git(cwd, *args) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


class BloqueoCierresTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.base = self.tmp / "base"
        self.repo = self.tmp / "usuario" / "repo"
        self.repo.mkdir(parents=True)
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "README.md").write_text(README, encoding="utf-8")
        (self.repo / "app.py").write_text("def run(x):\n    return x\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "checkout", "-q", "-b", "A")
        (self.repo / "app.py").write_text("def run(x):\n    return x + 1\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "rama A")
        git(self.repo, "checkout", "-q", "main")
        self.patches = [mock.patch.dict(os.environ, {"DLC_AUDIT_WORKDIR": str(self.base)}),
                        mock.patch.object(ciclo, "auditor_errors", return_value=[])]
        for p in self.patches:
            p.start()
        self.addCleanup(aislamiento.restaurar_workdir)
        self.cli("fetch", str(self.repo), "--ref", "A")
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main")
        self.assertEqual(rc, 0, out)
        self.ruta = Path([l for l in out.splitlines() if l.startswith("Archivo: ")][0].removeprefix("Archivo: "))
        run = json.loads(self.ruta.read_text(encoding="utf-8"))
        run["executive_summary"], run["finished_at"] = "Resumen de prueba.", "2026-12-14T06:00:00Z"
        for r in run["rules"]:
            if r["status"] == "pending":
                r["status"], r["note"] = "not_applicable", "Evaluada en la prueba."
        self.ruta.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
        self.carpeta = self.ruta.parent.parent.parent
        self.cierre = self.tmp / "cierre.json"
        self.cierre.write_text(json.dumps({
            "run_id": run["run_id"], "base_revision": run["target"]["revision"],
            "head_revision": git(self.repo, "rev-parse", "refs/heads/A"), "branch": "A",
            "findings": [{"id": f["id"], "status": "not_applicable", "note": "Prueba de bloqueo."} for f in run["findings"]],
            "claims": []}),
            encoding="utf-8")

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self._tmp.cleanup()

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(list(args))
        return rc, buf.getvalue()

    def cerrar(self):
        return self.cli("closure", "--baseline", str(self.ruta), "--cierre", str(self.cierre), "--repo", str(self.repo))

    def test_con_el_ciclo_bloqueado_closure_y_decide_se_rechazan(self):
        bloqueo = Bloqueo(self.carpeta)
        bloqueo.tomar()
        try:
            rc, out = self.cerrar()
            self.assertEqual(rc, 1)
            self.assertIn("bloqueado", out)
            rc, out = self.cli("decide", str(self.ruta), "--finding", "X-0000000000", "--tipo", "falso_positivo",
                               "--motivo", "prueba", "--aprobado-por", "Diego", "--confirmacion", FRASE)
            self.assertEqual(rc, 1)
            self.assertIn("bloqueado", out)
        finally:
            bloqueo.liberar(FRASE)
        rc, out = self.cerrar()
        self.assertEqual(rc, 0, out)

    def test_dos_procesos_cierran_la_misma_ronda_solo_uno_pasa(self):
        # Proceso hijo real: toma el bloqueo, avisa y lo mantiene un momento (sale con `with`, lo libera).
        codigo = ("import sys, time; from pathlib import Path; from dlc_audit.memoria import Bloqueo;\n"
                  f"with Bloqueo(Path({str(self.carpeta)!r})):\n"
                  "    print('listo', flush=True); time.sleep(3)\n")
        entorno = {**os.environ, "PYTHONPATH": str(ROOT), "DLC_AUDIT_WORKDIR": str(self.base)}
        hijo = subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True, env=entorno)
        try:
            self.assertEqual(hijo.stdout.readline().strip(), "listo")
            rc, out = self.cerrar()
            self.assertEqual(rc, 1, out)
            self.assertIn("bloqueado", out)
        finally:
            hijo.wait(timeout=30)
        rc, out = self.cerrar()
        self.assertEqual(rc, 0, out)
        self.assertFalse((self.carpeta / "ciclo.lock").exists())


if __name__ == "__main__":
    unittest.main()
