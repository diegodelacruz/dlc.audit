"""D-01 (20261214-modo-local-d01-modo-por-entrada.md): la clasificación real trata toda ruta como modo local y el
modo remoto la rechaza. Estas pruebas NO usan parches: prueban el código de producción tal cual."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import io
import contextlib
import tempfile
import unittest
from pathlib import Path

from dlc_audit import gitops
from dlc_audit.__main__ import main

RUTAS_LOCALES = [r"C:\Users\dlc\mi-repo", "C:/Users/dlc/mi-repo", r"\\servidor\recurso\mi-repo", "./x",
                 "x/y", "/home/u/repo", "repo", "file:///C:/x/mi-repo", "file:///home/u/repo",
                 "FILE:///home/u/repo", "file://localhost/home/u/repo"]
URLS_REMOTAS = ["https://github.com/a/b.git", "http://servidor/a/b.git", "ssh://git@servidor/a/b.git",
                "git@github.com:a/b.git"]


class ClasificacionRealTests(unittest.TestCase):
    def test_toda_ruta_es_local(self):
        for ruta in RUTAS_LOCALES:
            with self.subTest(ruta=ruta):
                modo, valor = gitops.clasificar_origen(ruta)
                self.assertEqual(modo, "local")
                self.assertTrue(valor)

    def test_las_urls_son_remotas(self):
        for url in URLS_REMOTAS:
            with self.subTest(url=url):
                self.assertEqual(gitops.clasificar_origen(url)[0], "remoto")

    def test_file_con_host_remoto_se_rechaza(self):
        with self.assertRaises(gitops.GitError):
            gitops.clasificar_origen("file://servidor/recurso/repo")

    def test_opciones_disfrazadas_se_rechazan(self):
        for texto in ["--upload-pack=touch /tmp/x", "a\nb", ""]:
            with self.subTest(texto=texto):
                with self.assertRaises(gitops.GitError):
                    gitops.clasificar_origen(texto)
        self.assertFalse(gitops.safe_source("--upload-pack=x"))


class ModoRemotoRechazaRutasTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_fetch_no_acepta_rutas(self):
        for ruta in [r"C:\Users\dlc\mi-repo", "./x", "file:///home/u/repo"]:
            with self.subTest(ruta=ruta):
                with self.assertRaises(gitops.GitError) as ctx:
                    gitops.fetch(ruta, self.tmp / "clones")
                self.assertIn("modo local", str(ctx.exception))
                self.assertFalse((self.tmp / "clones").exists() and any((self.tmp / "clones").iterdir()))

    def test_simulate_no_acepta_rutas(self):
        with self.assertRaises(gitops.GitError) as ctx:
            gitops.simulate_integration(r"C:\Users\dlc\mi-repo", "main", "rama")
        self.assertIn("modo local", str(ctx.exception))

    def test_cli_fetch_con_ruta_no_repositorio_sale_con_error_de_local(self):
        # Con una ruta, fetch usa el modo local (decisión d01): una carpeta que no es repositorio da error de local.
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["fetch", str(self.tmp), "--ref", "main"])
        self.assertEqual(rc, 1)
        self.assertIn("no es la raíz de un repositorio git", buf.getvalue())


class FileUrlTests(unittest.TestCase):
    def test_file_url_decodifica_la_ruta(self):
        modo, valor = gitops.clasificar_origen("file:///home/u/mi%20repo")
        self.assertEqual(modo, "local")
        self.assertTrue(valor.endswith("mi repo"), valor)


if __name__ == "__main__":
    unittest.main()
