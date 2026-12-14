"""C1, C2 y protección general de borrado (decisión 20261214-modo-local-d07-proteccion-borrado).

Las pruebas usan PureWindowsPath y cadenas, así que reproducen el problema en cualquier sistema operativo.
"""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path, PureWindowsPath

import dlc_audit.common as common
from dlc_audit.gitops import GitError, repo_name, simulate_integration

GIT_ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *GIT_ID, *args], cwd=cwd, capture_output=True, text=True, check=True,
                          encoding="utf-8", errors="replace").stdout.strip()


def _repo_con_ramas(path: Path) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q")
    _git(path, "symbolic-ref", "HEAD", "refs/heads/main")
    (path / "a.txt").write_text("uno\n", encoding="utf-8")
    _git(path, "add", "a.txt")
    _git(path, "commit", "-q", "-m", "base")
    _git(path, "checkout", "-q", "-b", "feature")
    (path / "b.txt").write_text("dos\n", encoding="utf-8")
    _git(path, "add", "b.txt")
    _git(path, "commit", "-q", "-m", "rama")
    _git(path, "checkout", "-q", "main")
    return path


class NombreDeRepositorioTests(unittest.TestCase):
    CASOS = {
        r"C:\Users\dlc\mi-repo": "mi-repo",
        "C:/Users/dlc/mi-repo": "mi-repo",
        r"\\servidor\recurso\mi-repo": "mi-repo",
        r"\\servidor\recurso\mi-repo" + "\\": "mi-repo",
        str(PureWindowsPath(r"D:\trabajo\mi-repo.git")): "mi-repo",
        "file:///C:/x/mi-repo": "mi-repo",
        "https://github.com/a/mi-repo.git": "mi-repo",
        "C:": "repo",
    }

    def test_rutas_de_windows_dan_solo_el_nombre_final(self):
        for entrada, esperado in self.CASOS.items():
            with self.subTest(entrada=entrada):
                self.assertEqual(repo_name(entrada), esperado)

    def test_nunca_devuelve_ruta_ni_unidad_ni_separadores(self):
        for entrada in self.CASOS:
            nombre = repo_name(entrada)
            with self.subTest(entrada=entrada):
                self.assertFalse(any(c in nombre for c in "/\\:"), nombre)
                self.assertFalse(PureWindowsPath(nombre).drive or PureWindowsPath(nombre).root, nombre)


class DestinoDeBaselineTests(unittest.TestCase):
    def test_baseline_con_ruta_de_windows_queda_dentro_de_runs(self):
        from dlc_audit.ciclo import destino_baseline
        
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("DLC_AUDIT_WORKDIR")
            os.environ["DLC_AUDIT_WORKDIR"] = str(Path(tmp) / "base")
            try:
                destino = destino_baseline(str(PureWindowsPath(r"C:\Users\dlc\mi-repo")), "20261214T000000Z-mi-repo")
            finally:
                if old is None:
                    os.environ.pop("DLC_AUDIT_WORKDIR", None)
                else:
                    os.environ["DLC_AUDIT_WORKDIR"] = old
            self.assertEqual(destino.parent.name, "mi-repo")
            self.assertEqual(destino.parent.parent.name, "runs")
            self.assertIn(Path(tmp).resolve(), destino.parents)


class BorradoProtegidoTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.raiz = self.tmp / "raiz"
        self.raiz.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_fuera_de_la_raiz_falla_y_no_borra(self):
        victima = self.tmp / "otra" / "x"
        victima.mkdir(parents=True)
        (victima / "a.txt").write_text("no tocar\n", encoding="utf-8")
        with self.assertRaises(common.PolicyError):
            common.borrar_arbol(victima, [self.raiz])
        self.assertTrue((victima / "a.txt").is_file())

    def test_la_propia_raiz_se_niega(self):
        (self.raiz / "a.txt").write_text("x\n", encoding="utf-8")
        with self.assertRaises(common.PolicyError):
            common.borrar_arbol(self.raiz, [self.raiz])
        self.assertTrue((self.raiz / "a.txt").is_file())

    def test_un_enlace_no_se_sigue(self):
        otra = self.tmp / "otra"
        otra.mkdir()
        (otra / "a.txt").write_text("x\n", encoding="utf-8")
        enlace = self.raiz / "enlace"
        try:
            enlace.symlink_to(otra, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("el sistema no permite crear enlaces simbólicos")
        with self.assertRaises(common.PolicyError):
            common.borrar_arbol(enlace, [self.raiz])
        self.assertTrue((otra / "a.txt").is_file())

    def test_dentro_de_la_raiz_borra_aunque_haya_solo_lectura(self):
        carpeta = self.raiz / "x"
        carpeta.mkdir()
        fichero = carpeta / "ro.txt"
        fichero.write_text("x\n", encoding="utf-8")
        fichero.chmod(stat.S_IREAD)
        common.borrar_arbol(carpeta, [self.raiz])
        self.assertFalse(carpeta.exists())


class SimulacionNoBorraLoAjenoTests(unittest.TestCase):
    def test_simulate_no_borra_una_carpeta_preexistente_con_el_mismo_nombre(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            origen = _repo_con_ramas(tmp / "src" / "repo")
            keep = tmp / "integ"
            ajena = keep / "repo"
            ajena.mkdir(parents=True)
            (ajena / "marca.txt").write_text("no tocar\n", encoding="utf-8")
            with self.assertRaises(GitError):
                simulate_integration(str(origen), "main", "feature", keep_dir=keep)
            self.assertTrue((ajena / "marca.txt").is_file())


if __name__ == "__main__":
    unittest.main()
