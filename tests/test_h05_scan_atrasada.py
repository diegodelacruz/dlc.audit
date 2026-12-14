"""H-05 (Q7 y P3): scan de una rama distinta de la base comprueba si está atrasada. Con behind > 0 termina con
error, salvo --allow-behind con --confirmacion. La base por defecto es HEAD de origin; sin ella, error claro."""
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

from apoyo_ciclo import commit, git, remoto_con_rama
from dlc_audit.__main__ import main
from dlc_audit.gitops import fetch, rama_base_por_defecto


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()


def cli(*args: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), mock.patch("dlc_audit.ciclo.auditor_errors", return_value=[], create=True):
        code = main(list(args))
    return code, buf.getvalue()


class ScanAtrasadaTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)
        self.work, self.bare = remoto_con_rama(self.base)
        # main avanza después de crear A: A queda atrasada 1 commit.
        commit(self.work, {"nuevo_en_main.md": "cambio en main\n"}, "main avanza")
        git(self.work, "push", "-q", "origin", "main")
        info = fetch(str(self.bare), self.base / "wd" / "clones", "A")
        self.clone = info["path"]

    def test_base_por_defecto_es_el_head_del_remoto(self):
        self.assertEqual(rama_base_por_defecto(Path(self.clone)), "main")

    def test_scan_de_rama_atrasada_falla_sin_permiso(self):
        code, out = cli("scan", self.clone, "--ref", "A")
        self.assertEqual(code, 1)
        self.assertIn("atrasada", out)
        self.assertIn("--allow-behind", out)

    def test_scan_atrasada_con_permiso_y_frase_registra_behind(self):
        code, out = cli("scan", self.clone, "--ref", "A", "--allow-behind", "--confirmacion",
                        "Audítala aunque esté atrasada")
        self.assertEqual(code, 0, out)
        archivo = Path([l.split(": ", 1)[1] for l in out.splitlines() if l.startswith("Archivo:")][0])
        run = json.loads(archivo.read_text(encoding="utf-8"))
        self.assertEqual(run["scan_base"], {"base": "main", "behind": 1, "branch": "A"})
        self.assertEqual(run["confirmaciones"][0]["frase"], "Audítala aunque esté atrasada")

    def test_auditar_la_propia_base_no_exige_base_ni_comprueba_atraso(self):
        # Q7/P3 (ajuste 2026-12-14): si la rama auditada es la base, no se compara ni se exige --base.
        info = fetch(str(self.bare), self.base / "wd" / "clones", "main")
        code, out = cli("scan", info["path"], "--ref", "main")
        self.assertEqual(code, 0, out)
        archivo = Path([l.split(": ", 1)[1] for l in out.splitlines() if l.startswith("Archivo:")][0])
        run = json.loads(archivo.read_text(encoding="utf-8"))
        self.assertEqual(run["scan_base"]["behind"], 0)
        self.assertEqual(run["scan_base"]["branch"], run["scan_base"]["base"])

    def test_sin_head_de_origin_pide_el_comando_exacto_con_base(self):
        # Sin HEAD de origin no se sabe cuál es la base: no se asume main ni master.
        sin_head = self.base / "sin-head"
        subprocess.run(["git", "clone", "-q", str(self.bare), str(sin_head)], check=True)
        from dlc_audit.common import escribir_origen
        escribir_origen(sin_head, "remoto", str(self.bare))
        subprocess.run(["git", "-C", str(sin_head), "remote", "set-head", "origin", "-d"], check=True, capture_output=True)
        code, out = cli("scan", str(sin_head), "--ref", "A")
        self.assertEqual(code, 1)
        self.assertIn(f"Ejecute: python -m dlc_audit scan {sin_head} --ref A --base <rama-base>", out)
        self.assertNotIn("--base main", out)
        # Con la base indicada, la comparación funciona y detecta el atraso.
        code, out = cli("scan", str(sin_head), "--ref", "A", "--base", "main")
        self.assertEqual(code, 1)
        self.assertIn("atrasada", out)

    def test_allow_behind_sin_frase_no_audita(self):
        code, out = cli("scan", self.clone, "--ref", "A", "--allow-behind")
        self.assertEqual(code, 1)
        self.assertIn("confirmacion", out)


if __name__ == "__main__":
    unittest.main()
