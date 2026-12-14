"""H-08 (P1): una rama audit/* cuyo hallazgos.json no es legible no bloquea el fetch de otra rama. Cuenta como
abandonada con aviso y solo se borra con cleanup --abandoned, por nombre exacto confirmado por el usuario."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import os
import tempfile
import unittest
from pathlib import Path

from apoyo_ciclo import commit, git, remoto_con_rama
from dlc_audit.gitops import GitError, classify_cycles, cleanup_abandoned, fetch, open_cycles


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()

RID = "20261210T100000Z-origin"
RAMA = f"audit/{RID}"


class RamaIlegibleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)
        self.work, self.bare = remoto_con_rama(self.base)
        git(self.work, "checkout", "-q", "A")
        git(self.work, "checkout", "-q", "-b", RAMA)
        commit(self.work, {f".audit/{RID}/notas.txt": "archivo sin hallazgos.json\n"}, "auditoría ilegible")
        git(self.work, "push", "-q", "origin", RAMA)
        git(self.work, "checkout", "-q", "main")
        self.clone = Path(fetch(str(self.bare), self.base / "wd" / "clones", "main")["path"])

    def test_no_bloquea_el_fetch_de_otra_rama(self):
        grupos = classify_cycles(open_cycles(self.clone), "A", None)
        self.assertEqual(grupos["otras"], [])
        self.assertEqual([c["branch"] for c in grupos["abandonadas"]], [RAMA])
        self.assertTrue(grupos["abandonadas"][0]["ilegible"])

    def test_se_simula_y_no_se_borra_sin_nombre_confirmado(self):
        sim = cleanup_abandoned(self.clone, "A", None, delete=False)
        self.assertEqual(sim["kept"], [RAMA])
        with self.assertRaises(GitError):
            cleanup_abandoned(self.clone, "A", None, delete=True, confirmed=[RAMA], confirmacion=None)

    def test_se_borra_con_nombre_exacto_y_frase(self):
        sim = cleanup_abandoned(self.clone, "A", None, delete=False)
        rep = cleanup_abandoned(self.clone, "A", None, delete=True, confirmed=sim["kept"],
                                confirmacion="Borra la rama ilegible confirmada")
        self.assertEqual(rep["deleted"], [RAMA])
        self.assertEqual(rep["refused"], [])


if __name__ == "__main__":
    unittest.main()
