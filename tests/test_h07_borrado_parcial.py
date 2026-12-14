"""H-07: un borrado de ramas que falla a mitad no pierde el informe de lo ya borrado. El fallo se acumula en
`refused` por rama; no se lanza excepción que oculte las ramas ya eliminadas."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import copy
import unittest
from unittest import mock

from dlc_audit import gitops
from dlc_audit.gitops import GitError, cleanup, cleanup_abandoned
from test_closing import ClosingTests


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()


class BorradoParcialTests(unittest.TestCase):
    # Se reutiliza el escenario de ClosingTests sin heredar sus pruebas.
    setUp = ClosingTests.setUp
    publish_run = ClosingTests.publish_run

    def rechazo_de(self, run_id: str):
        real = gitops._run

        def fake(args, cwd=None, check=True):
            if "--delete" in args and f"audit/{run_id}" in args:
                raise GitError("git push falló: remote rejected (simulado, H-07)")
            return real(args, cwd=cwd, check=check)
        return mock.patch("dlc_audit.gitops._run", side_effect=fake)

    def test_cleanup_conserva_lo_borrado_y_acumula_el_fallo(self):
        with self.rechazo_de(self.run2["run_id"]):
            rep = cleanup(self.repo, self.run3, delete=True, confirmacion="Borra las ramas del ciclo aprobado")
        self.assertIn(f"audit/{self.run1['run_id']}", rep["deleted"])
        self.assertTrue(any(f"audit/{self.run2['run_id']}" == r["branch"] for r in rep["refused"]))

    def test_cleanup_abandoned_conserva_lo_borrado_y_acumula_el_fallo(self):
        # Dos ciclos abandonados de la misma rama: la copia de la ronda 2 se publica con otro run_id.
        extra = copy.deepcopy(self.run2)
        extra.update(run_id="20261214T090000Z-r2-origin")
        self.publish_run(extra, self.base / "extra")
        # Sin run_id, todas las ramas audit/* de la misma rama son abandonadas: se simula y se confirma la lista exacta.
        simulacion = cleanup_abandoned(self.repo, "fix/auditoria", None, delete=False)
        candidatas = simulacion["kept"]
        self.assertEqual(len(candidatas), 2, simulacion)
        bloqueada = f"audit/{self.run2['run_id']}"
        with self.rechazo_de(self.run2["run_id"]):
            rep = cleanup_abandoned(self.repo, "fix/auditoria", None, delete=True, confirmed=candidatas,
                                    confirmacion="Borra los ciclos abandonados confirmados")
        self.assertTrue(rep["deleted"])
        self.assertTrue(any(r["branch"] == bloqueada for r in rep["refused"]))
