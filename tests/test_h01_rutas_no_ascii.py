"""H-01: rutas con caracteres no ASCII. Sin `-z`, git entrecomilla la ruta en octal y la lista de archivos
de la rama no coincide con el archivo real: el hallazgo sale como `base` y no bloquea."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import os
import tempfile
import unittest
from pathlib import Path

from dlc_audit.gitops import fetch, simulate_integration
from dlc_audit.validate import _assign_origin
from apoyo_ciclo import commit, git, remoto_con_rama


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()

RUTA = "configuración-ñandú.py"


class RutasNoAsciiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)
        self.work, self.bare = remoto_con_rama(self.base)
        git(self.work, "checkout", "-q", "-b", "B")
        commit(self.work, {RUTA: 'clave = "x"\n'}, "B agrega archivo no ASCII")
        git(self.work, "push", "-q", "origin", "B")
        git(self.work, "checkout", "-q", "main")
        info = fetch(str(self.bare), self.base / "wd" / "clones", "B")
        self.clone = Path(info["path"])

    def test_branch_files_trae_la_ruta_real_sin_comillas(self):
        res = simulate_integration(str(self.clone), "main", "B")
        self.assertIn(RUTA, res["branch_files"])
        self.assertFalse([f for f in res["branch_files"] if f.startswith('"')])

    def test_hallazgo_en_archivo_no_ascii_es_de_la_rama(self):
        res = simulate_integration(str(self.clone), "main", "B")
        run = {"integration": {"branch_files": res["branch_files"]},
               "findings": [{"id": "X-1", "rule_id": "X", "severity": "critical", "confidence": "verified",
                             "evidence": [{"type": "file", "path": RUTA, "line_start": 1, "line_end": 1,
                                           "excerpt": 'clave = "x"'}]}]}
        _assign_origin(run)
        self.assertEqual(run["findings"][0]["origen"], "rama")


if __name__ == "__main__":
    unittest.main()
