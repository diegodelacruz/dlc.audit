"""Modo local: `ciclo abandonar` (decisión 20261214-modo-local-abandono-de-ciclos.md). Un ciclo abandonado no bloquea
otras ramas, no se reanuda en silencio y `purge` lo elimina con la frase literal del usuario. El repositorio del
usuario no cambia en ningún paso."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import glob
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
FRASE = "confirmo el abandono de este ciclo de prueba"
README = "# Demo\n\nRepositorio de prueba inventado.\n\n## Uso\n\nEjecute el script para ver el resultado.\n"


def git(cwd, *args) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


def estado_de_la_carpeta(repo: Path) -> dict:
    return {"head": git(repo, "rev-parse", "HEAD"),
            "ramas": git(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads/"),
            "estado": git(repo, "status", "--porcelain", "--untracked-files=all"),
            "archivos": sorted(str(p.relative_to(repo)) for p in repo.rglob("*") if ".git" not in p.parts)}


class AbandonoLocalTests(unittest.TestCase):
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
        for rama, linea in (("A", "    return eval(x)\n"), ("B", "    return exec(x)\n")):
            git(self.repo, "checkout", "-q", "-b", rama, "main")
            (self.repo / "app.py").write_text("def run(x):\n" + linea, encoding="utf-8")
            git(self.repo, "commit", "-qam", f"rama {rama}")
        git(self.repo, "checkout", "-q", "main")
        self.env = mock.patch.dict(os.environ, {"DLC_AUDIT_WORKDIR": str(self.base)})
        self.env.start()
        self.aud = mock.patch.object(ciclo, "auditor_errors", return_value=[])
        self.aud.start()

    def tearDown(self):
        self.aud.stop()
        self.env.stop()
        self._tmp.cleanup()

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(list(args))
        return rc, buf.getvalue()

    def clave_de(self, rama: str) -> str:
        for archivo in glob.glob(str(self.base / "ciclos" / "*" / "ciclo.json")):
            datos = json.loads(Path(archivo).read_text(encoding="utf-8"))
            if datos.get("rama") == rama:
                return Path(archivo).parent.name
        raise AssertionError(f"no hay ciclo para la rama {rama}")

    def estado_del_ciclo(self, rama: str) -> str:
        return json.loads((self.base / "ciclos" / self.clave_de(rama) / "ciclo.json").read_text(encoding="utf-8"))["estado"]

    def test_abandonar_sin_frase_literal_falla(self):
        self.assertEqual(self.cli("fetch", str(self.repo), "--ref", "A")[0], 0)
        rc, out = self.cli("ciclo", "abandonar", self.clave_de("A"), "--motivo", "prueba")
        self.assertEqual(rc, 1)
        self.assertIn("frase literal", out)
        self.assertEqual(self.estado_del_ciclo("A"), "abierto")

    def test_abandonar_sin_motivo_falla(self):
        rc, out = self.cli("fetch", str(self.repo), "--ref", "A")
        self.assertEqual(rc, 0)
        self.assertIn(f"Clave del ciclo: {self.clave_de('A')}", out)
        rc, out = self.cli("ciclo", "abandonar", self.clave_de("A"), "--motivo", "  ", "--confirmacion", FRASE)
        self.assertEqual(rc, 1)
        self.assertIn("motivo", out)
        self.assertEqual(self.estado_del_ciclo("A"), "abierto")

    def test_abandonar_no_toca_el_repositorio_del_usuario(self):
        self.assertEqual(self.cli("fetch", str(self.repo), "--ref", "A")[0], 0)
        antes = estado_de_la_carpeta(self.repo)
        rc, out = self.cli("ciclo", "abandonar", self.clave_de("A"), "--motivo", "prueba de abandono",
                           "--confirmacion", FRASE)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.estado_del_ciclo("A"), "abandonado")
        datos = json.loads((self.base / "ciclos" / self.clave_de("A") / "ciclo.json").read_text(encoding="utf-8"))
        self.assertEqual(datos["motivo_abandono"], "prueba de abandono")
        self.assertEqual(datos["frase_abandono"], FRASE)
        self.assertIn("abandonado_utc", datos)
        self.assertEqual(estado_de_la_carpeta(self.repo), antes)

    def test_ciclo_abandonado_no_bloquea_otra_rama(self):
        self.assertEqual(self.cli("fetch", str(self.repo), "--ref", "A")[0], 0)
        self.assertEqual(self.cli("ciclo", "abandonar", self.clave_de("A"), "--motivo", "prueba",
                                  "--confirmacion", FRASE)[0], 0)
        rc, out = self.cli("fetch", str(self.repo), "--ref", "B")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ciclo abierto", out)

    def test_fetch_no_reabre_un_ciclo_abandonado(self):
        self.assertEqual(self.cli("fetch", str(self.repo), "--ref", "A")[0], 0)
        self.assertEqual(self.cli("ciclo", "abandonar", self.clave_de("A"), "--motivo", "prueba",
                                  "--confirmacion", FRASE)[0], 0)
        rc, out = self.cli("fetch", str(self.repo), "--ref", "A")
        self.assertEqual(rc, 1)
        self.assertIn("abandonado", out)
        self.assertEqual(self.estado_del_ciclo("A"), "abandonado")

    def test_no_se_abandona_un_ciclo_que_no_esta_abierto(self):
        self.assertEqual(self.cli("fetch", str(self.repo), "--ref", "A")[0], 0)
        self.assertEqual(self.cli("ciclo", "abandonar", self.clave_de("A"), "--motivo", "prueba",
                                  "--confirmacion", FRASE)[0], 0)
        rc, out = self.cli("ciclo", "abandonar", self.clave_de("A"), "--motivo", "otra vez",
                           "--confirmacion", FRASE)
        self.assertEqual(rc, 1)
        self.assertIn("abandonado", out)

    def test_purge_ciclo_borra_abandonado_y_no_el_abierto(self):
        self.assertEqual(self.cli("fetch", str(self.repo), "--ref", "A")[0], 0)
        self.assertEqual(self.cli("ciclo", "abandonar", self.clave_de("A"), "--motivo", "prueba",
                                  "--confirmacion", FRASE)[0], 0)
        self.assertEqual(self.cli("fetch", str(self.repo), "--ref", "B")[0], 0)
        clave_b = self.clave_de("B")
        rc, out = self.cli("purge", "repo", "--ciclo", "--confirmacion", FRASE)
        self.assertEqual(rc, 0, out)
        self.assertIn("NO ELIMINADO (ciclo abierto)", out)
        self.assertEqual(glob.glob(str(self.base / "ciclos" / "*")), [str(self.base / "ciclos" / clave_b)])

    def test_purge_de_trabajo_elimina_la_exportacion_tras_abandonar(self):
        self.assertEqual(self.cli("fetch", str(self.repo), "--ref", "A")[0], 0)
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main")
        self.assertEqual(rc, 0, out)
        self.assertTrue(glob.glob(str(self.base / "trabajo" / "exportaciones" / "repo" / "*")))
        self.assertEqual(self.cli("ciclo", "abandonar", self.clave_de("A"), "--motivo", "prueba",
                                  "--confirmacion", FRASE)[0], 0)
        self.assertEqual(self.cli("purge", "repo", "--ciclo", "--confirmacion", FRASE)[0], 0)
        self.assertEqual(self.cli("purge", "repo")[0], 0)
        self.assertEqual(glob.glob(str(self.base / "trabajo" / "exportaciones" / "repo" / "*")), [])
        self.assertEqual(glob.glob(str(self.base / "ciclos" / "*")), [])


if __name__ == "__main__":
    unittest.main()
