"""H-11 (P5): guardia de integridad. El orquestador toma una instantánea de `git status --porcelain` del objetivo y
de dlc.audit antes de la evaluación de juicio y la compara después. Límite: no ve escrituras fuera del clon ni en
archivos ignorados (decisión 20261214-guardia-de-integridad)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from dlc_audit import guardia
from dlc_audit.__main__ import main
from test_audit import build_target


class GuardiaTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.repo = build_target(self.base)
        self.run_dir = self.base / "run"
        self.run_dir.mkdir()
        self.run_path = self.run_dir / "hallazgos.json"
        self.run_path.write_text(json.dumps({"run_id": "x"}), encoding="utf-8")

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(list(args))
        return code, buf.getvalue()

    def test_sin_cambios_la_guardia_pasa(self):
        self.assertEqual(self.cli("guardia", "antes", str(self.run_path), "--repo", str(self.repo))[0], 0)
        self.assertEqual(self.cli("guardia", "despues", str(self.run_path), "--repo", str(self.repo))[0], 0)
        self.assertEqual(guardia.errores(self.run_dir), [])

    def test_un_cambio_en_el_objetivo_falla_la_guardia(self):
        self.cli("guardia", "antes", str(self.run_path), "--repo", str(self.repo))
        (self.repo / "escrito_por_el_subagente.txt").write_text("x\n", encoding="utf-8")
        code, out = self.cli("guardia", "despues", str(self.run_path), "--repo", str(self.repo))
        self.assertEqual(code, 1)
        self.assertIn("escrito_por_el_subagente.txt", out)
        self.assertTrue(guardia.errores(self.run_dir))

    def test_despues_sin_antes_falla(self):
        code, _ = self.cli("guardia", "despues", str(self.run_path), "--repo", str(self.repo))
        self.assertEqual(code, 1)
        self.assertTrue(guardia.errores(self.run_dir))


if __name__ == "__main__":
    unittest.main()
