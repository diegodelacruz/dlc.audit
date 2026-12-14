"""Riesgo 4 para publish: si la limpieza de la carpeta de trabajo falla tras un error de git, el error original
llega al usuario y el fallo de limpieza queda como nota (decisión 20261214-limpieza-sin-ocultar-error-principal)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import dlc_audit.common as common
import dlc_audit.gitops as gitops

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]


class PublishLimpiezaTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.workdir = self.tmp / "workdir"
        self.patches = [mock.patch.dict("os.environ", {"DLC_AUDIT_WORKDIR": str(self.workdir)}),
                        # Origen de prueba: el push a esta ruta inexistente falla (error principal de git).
                        mock.patch("dlc_audit.gitops.safe_source", return_value=True),
                        mock.patch("dlc_audit.validate.validate_run", return_value=([], []))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self._tmp.cleanup()

    def _run_y_repo(self):
        repo = self.tmp / "auditado"
        repo.mkdir()
        subprocess.run([*GIT, "init", "-q", str(repo)], check=True)
        (repo / "a.txt").write_text("x\n", encoding="utf-8")
        subprocess.run([*GIT, "-C", str(repo), "add", "a.txt"], check=True)
        subprocess.run([*GIT, "-C", str(repo), "commit", "-q", "-m", "base"], check=True)
        rev = subprocess.run([*GIT, "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                             check=True).stdout.strip()
        carpeta = self.tmp / "runs" / "20261214T060000Z-auditado"
        carpeta.mkdir(parents=True)
        (carpeta / "informe.md").write_text("# Informe\n", encoding="utf-8")
        (carpeta / "hallazgos.json").write_text(json.dumps({
            "run_id": "20261214T060000Z-auditado", "round": 1, "findings": [],
            "target": {"path": str(repo), "revision": rev, "name": "auditado"}}), encoding="utf-8")
        return carpeta / "hallazgos.json"

    def test_error_de_push_no_se_oculta_por_fallo_de_limpieza(self):
        run = self._run_y_repo()
        bloqueo = common.PolicyError("limpieza bloqueada por el sistema")
        with mock.patch("dlc_audit.common.borrar_arbol", side_effect=bloqueo), \
                mock.patch("dlc_audit.gitops.borrar_arbol", side_effect=bloqueo, create=True):
            with self.assertRaises(gitops.GitError) as ctx:
                gitops.publish(run, push=True, remote_url=str(self.tmp / "no-existe.git"))
        self.assertIn("No se pudo publicar", str(ctx.exception))
        self.assertTrue(any("limpieza bloqueada" in n for n in ctx.exception.__notes__), ctx.exception.__notes__)

    def test_sin_error_principal_el_fallo_de_limpieza_se_propaga(self):
        run = self._run_y_repo()
        bloqueo = common.PolicyError("limpieza bloqueada por el sistema")
        with mock.patch("dlc_audit.common.borrar_arbol", side_effect=bloqueo), \
                mock.patch("dlc_audit.gitops.borrar_arbol", side_effect=bloqueo, create=True):
            with self.assertRaises(common.PolicyError):
                gitops.publish(run, push=False, remote_url=str(self.tmp / "no-existe.git"))


if __name__ == "__main__":
    unittest.main()
