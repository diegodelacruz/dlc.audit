"""Cierre del ciclo local: publish se rechaza, cleanup cierra el ciclo sin borrar ramas, purge --ciclo exige la
frase literal y solo borra ciclos cerrados. Decisiones 20261214-modo-local-d03 y d12."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import dlc_audit.ciclo as ciclo
from dlc_audit.__main__ import main

GIT = ["git", "-c", "user.name=usuario", "-c", "user.email=usuario@example.invalid"]
README = "# Demo\n\nRepositorio de prueba inventado para el cierre del ciclo local.\n\n## Uso\n\nEjecute el script.\n"
FRASE = "confirmo el cierre y la purga de este ciclo"


def git(cwd, *args) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


class CierreLocalTests(unittest.TestCase):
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

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self._tmp.cleanup()

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(list(args))
        return rc, buf.getvalue()

    def ronda_aprobada(self) -> Path:
        """Ronda local sin hallazgos y con el juicio completado (lo que el agente dejaría)."""
        self.cli("fetch", str(self.repo), "--ref", "A")
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main")
        self.assertEqual(rc, 0, out)
        ruta = Path([l for l in out.splitlines() if l.startswith("Archivo: ")][0].removeprefix("Archivo: "))
        run = json.loads(ruta.read_text(encoding="utf-8"))
        run["findings"] = []
        for r in run["rules"]:
            if r["status"] == "pending":
                r["status"], r["note"] = "not_applicable", "Evaluada en la prueba."
        run["executive_summary"] = "Resumen de prueba."
        run["finished_at"] = "2026-12-14T06:00:00Z"
        ruta.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
        return ruta

    def test_publish_rechaza_un_run_local(self):
        ruta = self.ronda_aprobada()
        rc, out = self.cli("publish", str(ruta), "--push")
        self.assertEqual(rc, 2)
        self.assertIn("modo local", out)

    def test_cleanup_cierra_el_ciclo_sin_borrar_ramas(self):
        ruta = self.ronda_aprobada()
        antes = git(self.repo, "for-each-ref", "--format=%(refname) %(objectname)")
        rc, out = self.cli("cleanup", str(ruta), "--repo", str(self.repo))
        self.assertEqual(rc, 0, out)
        self.assertIn("cerrado", out)
        self.assertEqual(git(self.repo, "for-each-ref", "--format=%(refname) %(objectname)"), antes)
        datos = json.loads(next((self.base / "ciclos").glob("*/ciclo.json")).read_text(encoding="utf-8"))
        self.assertEqual(datos["estado"], "cerrado")

    def test_purge_ciclo_exige_frase_y_solo_borra_cerrados(self):
        ruta = self.ronda_aprobada()
        carpeta = next((self.base / "ciclos").glob("*/ciclo.json")).parent
        rc, out = self.cli("purge", "repo", "--ciclo", "--confirmacion", "corta")
        self.assertEqual(rc, 1)
        self.assertTrue(carpeta.exists())  # abierto: no se borra
        self.cli("cleanup", str(ruta), "--repo", str(self.repo))
        rc, out = self.cli("purge", "repo", "--ciclo", "--confirmacion", "corta")
        self.assertEqual(rc, 1)
        self.assertTrue(carpeta.exists())
        rc, out = self.cli("purge", "repo", "--ciclo", "--confirmacion", FRASE)
        self.assertEqual(rc, 0, out)
        self.assertFalse(carpeta.exists())
        self.assertEqual(list((self.base / "ciclos").glob("*/ciclo.json")), [])


if __name__ == "__main__":
    unittest.main()
