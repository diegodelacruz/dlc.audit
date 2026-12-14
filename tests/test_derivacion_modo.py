"""Derivación del modo (D-01 revisada por el responsable, 2026-12-14): scan no declara el modo; lo deriva de la
carpeta. Metadatos de origen en el .git del clon (remoto); repositorio del usuario fuera de workdir (local, con ciclo
abierto). Exportación solo de lo legible, validate sin respaldo en disco para runs nuevos, bloqueo del ciclo."""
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

import dlc_audit.ciclo as ciclo
import dlc_audit.common as common
import dlc_audit.modo_local as modo_local
from dlc_audit.__main__ import main
from dlc_audit.escaneo import run_scan
from dlc_audit.validate import validate_run

GIT = ["git", "-c", "user.name=usuario", "-c", "user.email=usuario@example.invalid"]
README = "# Demo\n\nRepositorio de prueba inventado para la derivación del modo.\n\n## Uso\n\nEjecute el script.\n"


def git(cwd, *args) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


class DerivacionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.base = self.tmp / "base"
        self.env = mock.patch.dict(os.environ, {"DLC_AUDIT_WORKDIR": str(self.base)})
        self.env.start()
        self.aud = mock.patch.object(ciclo, "auditor_errors", return_value=[])
        self.aud.start()
        self.repo = self.tmp / "usuario" / "repo"
        self.repo.mkdir(parents=True)
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "README.md").write_text(README, encoding="utf-8")
        (self.repo / "app.py").write_text("def run(x):\n    return x\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "checkout", "-q", "-b", "A")
        (self.repo / "app.py").write_text("def run(x):\n    return eval(x)\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "rama A")
        git(self.repo, "checkout", "-q", "main")

    def tearDown(self):
        self.aud.stop()
        self.env.stop()
        self._tmp.cleanup()

    def clon_en_trabajo(self, nombre="clon") -> Path:
        clon = common.workdir() / "clones" / nombre
        clon.parent.mkdir(parents=True, exist_ok=True)
        git(self.tmp, "clone", "-q", str(self.repo), str(clon))
        return clon

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(list(args))
        return rc, buf.getvalue()

    # --- derivación -----------------------------------------------------------------------------
    def test_clon_remoto_con_metadatos_es_remoto(self):
        clon = self.clon_en_trabajo()
        common.escribir_origen(clon, "remoto", "https://github.com/a/b.git")
        modo, datos = modo_local.derivar_modo(clon, None)
        self.assertEqual(modo, "remoto")
        self.assertEqual(datos["url"], "https://github.com/a/b.git")

    def test_clon_remoto_fuera_de_trabajo_con_metadatos_no_se_audita_como_local(self):
        clon = self.tmp / "clon-fuera"
        git(self.tmp, "clone", "-q", str(self.repo), str(clon))
        common.escribir_origen(clon, "remoto", "https://github.com/a/b.git")
        self.assertEqual(modo_local.derivar_modo(clon, None)[0], "remoto")

    def test_carpeta_de_trabajo_sin_metadatos_es_error(self):
        clon = self.clon_en_trabajo("sin-meta")
        with self.assertRaises(ValueError) as ctx:
            modo_local.derivar_modo(clon, None)
        self.assertIn("sin metadatos", str(ctx.exception))

    def test_repositorio_del_usuario_sin_ciclo_es_error(self):
        with self.assertRaises(ValueError) as ctx:
            modo_local.derivar_modo(self.repo, "A")
        self.assertIn("fetch", str(ctx.exception))

    def test_repositorio_del_usuario_con_ciclo_es_local(self):
        modo_local.fetch_local(str(self.repo), "A")
        modo, datos = modo_local.derivar_modo(self.repo, "A")
        self.assertEqual(modo, "local")
        self.assertEqual(datos["rama"], "A")

    def test_repositorio_del_usuario_con_metadatos_remotos_es_conflicto(self):
        modo_local.fetch_local(str(self.repo), "A")
        common.escribir_origen(self.repo, "remoto", "https://github.com/a/b.git")
        with self.assertRaises(ValueError) as ctx:
            modo_local.derivar_modo(self.repo, "A")
        self.assertIn("no se puede auditar como remoto", str(ctx.exception))

    def test_fetch_remoto_escribe_metadatos_en_el_clon(self):
        from dlc_audit.gitops import fetch
        with mock.patch("dlc_audit.gitops.clasificar_origen", side_effect=lambda t: ("remoto", t)):
            info = fetch(str(self.repo), self.tmp / "clones", "main")
        meta = json.loads((Path(info["path"]) / ".git" / common.ORIGEN_FILE).read_text(encoding="utf-8"))
        self.assertEqual(meta["modo"], "remoto")

    # --- CLI --------------------------------------------------------------------------------------
    def test_scan_no_acepta_el_flag_modo(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                main(["scan", str(self.repo), "--modo", "local"])

    def test_scan_local_sin_ciclo_no_audita(self):
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main")
        self.assertEqual(rc, 1)
        self.assertIn("fetch", out)

    def test_scan_local_con_ciclo_registra_modo_y_origen(self):
        self.cli("fetch", str(self.repo), "--ref", "A")
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main")
        self.assertEqual(rc, 0, out)
        ruta = [l for l in out.splitlines() if l.startswith("Archivo: ")][0].removeprefix("Archivo: ")
        run = json.loads(Path(ruta).read_text(encoding="utf-8"))
        self.assertEqual(run["modo"], "local")
        self.assertEqual(run["origen"]["tipo"], "local")
        self.assertIn("AVISO: Exportación", out)

    # --- exportación ------------------------------------------------------------------------------
    def test_exportacion_solo_lo_legible_y_suma_bytes(self):
        (self.repo / "imagen.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
        (self.repo / "grande.txt").write_bytes(b"x" * 1_000_005)
        git(self.repo, "checkout", "-q", "A")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "binario y grande")
        run = run_scan(self.repo, "default", ref="A")
        carpeta = Path(run["exportacion"]["carpeta"])
        self.assertEqual(sorted(p.name for p in carpeta.iterdir()), ["README.md", "app.py"])
        self.assertEqual(run["exportacion"]["bytes"], sum(p.stat().st_size for p in carpeta.iterdir()))

    # --- validate ----------------------------------------------------------------------------------
    def test_validate_run_nuevo_sin_exportacion_da_error_claro(self):
        run = run_scan(self.repo, "default", ref="A")
        run["exportacion"] = None
        errores, _ = validate_run(run, final=False)
        self.assertTrue(any("sin exportación" in e for e in errores), errores)

    def test_validate_run_anterior_sin_campo_usa_el_disco(self):
        run = run_scan(self.repo, "default", ref="A")
        del run["exportacion"]
        errores, _ = validate_run(run, self.repo, final=False)
        self.assertFalse(any("exportación" in e for e in errores), errores)

    # --- bloqueo y ciclo liberar ------------------------------------------------------------------
    def test_bloqueo_huerfano_y_ciclo_liberar(self):
        self.cli("fetch", str(self.repo), "--ref", "A")
        carpeta = next((self.base / "ciclos").glob("*/ciclo.json")).parent
        (carpeta / "ciclo.lock").write_text(json.dumps({"pid": 999999, "host": "otro", "fecha": "2026-12-14T05:00:00Z"}),
                                            encoding="utf-8")
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main")
        self.assertEqual(rc, 1)
        self.assertIn("ciclo liberar", out)
        rc, out = self.cli("ciclo", "liberar", carpeta.name, "--confirmacion", "x")
        self.assertEqual(rc, 1, "frase corta: no se libera")
        rc, out = self.cli("ciclo", "liberar", carpeta.name, "--confirmacion", "confirmo que el proceso ya no existe")
        self.assertEqual(rc, 0, out)
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main")
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
