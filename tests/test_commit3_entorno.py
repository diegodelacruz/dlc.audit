"""Commit 3: versiones mínimas (C5), UTF-8 en git (H-13), hooks portables (D-09) y limpieza sin ocultar
el error principal (riesgo 4). Decisiones 20261214-modo-local-d08 y d09 y punto 4 del responsable."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import ast
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import dlc_audit.common as common
import dlc_audit.gitops as gitops
from dlc_audit.__main__ import main

PKG = Path(__file__).resolve().parent.parent / "dlc_audit"


class VersionesMinimasTests(unittest.TestCase):
    def test_python_antiguo_da_error(self):
        errs = common.comprobar_entorno(py=(3, 10, 9), git=(2, 40, 0))
        self.assertTrue(any("Python" in e and "3.11" in e for e in errs), errs)

    def test_git_antiguo_da_error(self):
        errs = common.comprobar_entorno(py=(3, 13, 0), git=(2, 10, 0))
        self.assertTrue(any("git >= 2.25.0" in e for e in errs), errs)

    def test_git_ausente_da_error(self):
        errs = common.comprobar_entorno(py=(3, 13, 0), git=None)
        self.assertTrue(any("no está instalado" in e for e in errs), errs)

    def test_entorno_correcto_no_da_errores(self):
        self.assertEqual(common.comprobar_entorno(py=(3, 11, 0), git=(2, 25, 0)), [])

    def test_main_sin_git_sale_con_codigo_2_y_mensaje(self):
        with tempfile.TemporaryDirectory() as vacio:
            antes = os.environ.get("PATH")
            os.environ["PATH"] = vacio
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    rc = main(["workdir"])
            finally:
                os.environ["PATH"] = antes
        self.assertEqual(rc, 2)
        self.assertIn("git", buf.getvalue())


class CodificacionGitTests(unittest.TestCase):
    def test_toda_llamada_a_subprocess_declara_utf8_y_errors(self):
        malas = []
        for path in sorted(PKG.glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not isinstance(node, ast.Call):
                    continue
                f = node.func
                if isinstance(f, ast.Attribute) and f.attr in ("run", "Popen") and \
                        isinstance(f.value, ast.Name) and f.value.id == "subprocess":
                    claves = {k.arg for k in node.keywords}
                    if path.name == "objetos.py" and not claves & {"text", "encoding", "universal_newlines"}:
                        continue  # salida binaria a propósito (cat-file): se decodifica con utf-8 en el propio módulo
                    if "text" in claves or not {"encoding", "errors"} <= claves:
                        malas.append(f"{path.name}:{node.lineno}")
        self.assertEqual(malas, [], "llamadas a subprocess sin encoding='utf-8' y errors='replace'")


class HooksPortablesTests(unittest.TestCase):
    def test_no_hay_dev_null_en_el_codigo(self):
        for path in PKG.glob("*.py"):
            self.assertNotIn("/dev/null", path.read_text(encoding="utf-8"), path.name)

    def test_hooks_apuntan_a_una_carpeta_vacia_dentro_del_workdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            antes = os.environ.get("DLC_AUDIT_WORKDIR")
            os.environ["DLC_AUDIT_WORKDIR"] = str(Path(tmp) / "base")
            try:
                opcion = gitops.no_hooks()
            finally:
                if antes is None:
                    os.environ.pop("DLC_AUDIT_WORKDIR", None)
                else:
                    os.environ["DLC_AUDIT_WORKDIR"] = antes
            self.assertEqual(opcion[0], "-c")
            ruta = Path(opcion[1].removeprefix("core.hooksPath="))
            self.assertTrue(ruta.is_dir())
            self.assertEqual(list(ruta.iterdir()), [])
            self.assertIn(Path(tmp).resolve(), ruta.parents)


class LimpiezaSinOcultarTests(unittest.TestCase):
    def test_limpieza_fallida_con_error_principal_conserva_el_principal(self):
        principal = gitops.GitError("error original")
        with mock.patch("dlc_audit.common.borrar_arbol", side_effect=common.PolicyError("no se pudo borrar")):
            common.limpiar_carpeta(Path("/no/importa"), [Path("/no")], principal)  # no lanza
        self.assertIsInstance(principal, gitops.GitError)
        self.assertTrue(any("no se pudo borrar" in n for n in principal.__notes__))

    def test_limpieza_fallida_sin_error_principal_si_falla(self):
        with mock.patch("dlc_audit.common.borrar_arbol", side_effect=common.PolicyError("no se pudo borrar")):
            with self.assertRaises(common.PolicyError):
                common.limpiar_carpeta(Path("/no/importa"), [Path("/no")], None)

    def test_simulate_conserva_el_error_de_git_si_la_limpieza_falla(self):
        # Rama inexistente -> GitError dentro del try; la limpieza del clon falla. Debe llegar el GitError.
        from test_c1_borrado import _repo_con_ramas
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            origen = _repo_con_ramas(tmp / "src" / "repo")
            keep = tmp / "integ"
            keep.mkdir()
            with mock.patch("dlc_audit.common.borrar_arbol", side_effect=common.PolicyError("bloqueado")):
                with self.assertRaises(gitops.GitError):
                    gitops.simulate_integration(str(origen), "main", "rama-que-no-existe", keep_dir=keep)


if __name__ == "__main__":
    unittest.main()
