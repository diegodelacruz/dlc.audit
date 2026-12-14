"""D-03 (carpeta persistente), A (bloqueo del ciclo con recuperación), C (identidad del repositorio) y D (aviso
de ruta larga). Decisiones 20261214-modo-local-d03, -a, -c y -d."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path, PureWindowsPath
from unittest import mock

import dlc_audit.common as common
import dlc_audit.memoria as memoria
import dlc_audit.objetos as objetos

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]


def git(cwd, *args):
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


class CarpetaPersistenteTests(unittest.TestCase):
    def test_windows_usa_localappdata(self):
        ruta = common.base_dlc_audit(env={"LOCALAPPDATA": r"C:\Users\u\AppData\Local"}, plataforma="win32",
                                     home=Path(r"C:\Users\u"))
        self.assertEqual(PureWindowsPath(str(ruta)), PureWindowsPath(r"C:\Users\u\AppData\Local\dlc-audit"))

    def test_windows_sin_localappdata_usa_appdata_local_del_usuario(self):
        ruta = common.base_dlc_audit(env={}, plataforma="win32", home=Path(r"C:\Users\u"))
        self.assertEqual(PureWindowsPath(str(ruta)), PureWindowsPath(r"C:\Users\u\AppData\Local\dlc-audit"))

    def test_macos_usa_application_support(self):
        ruta = common.base_dlc_audit(env={}, plataforma="darwin", home=Path("/Users/u"))
        self.assertEqual(ruta, Path("/Users/u/Library/Application Support/dlc-audit"))

    def test_linux_respeta_xdg_state_home(self):
        self.assertEqual(common.base_dlc_audit(env={"XDG_STATE_HOME": "/x/state"}, plataforma="linux",
                                               home=Path("/home/u")), Path("/x/state/dlc-audit"))

    def test_linux_sin_xdg_usa_local_state(self):
        self.assertEqual(common.base_dlc_audit(env={}, plataforma="linux", home=Path("/home/u")),
                         Path("/home/u/.local/state/dlc-audit"))

    def test_dlc_audit_workdir_fija_la_base_y_trabajo_va_dentro(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"DLC_AUDIT_WORKDIR": str(Path(tmp) / "base")}):
                self.assertEqual(common.workdir(), (Path(tmp) / "base" / "trabajo").resolve())
                self.assertEqual(common.ciclos_dir(), (Path(tmp) / "base" / "ciclos").resolve())


class BloqueoTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.carpeta = Path(self._tmp.name) / "ciclo"
        self.carpeta.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_bloqueo_huerfano_se_informa_y_solo_se_libera_con_frase(self):
        (self.carpeta / "ciclo.lock").write_text(json.dumps(
            {"pid": 999999, "host": "equipo-antiguo", "fecha": "2026-12-14T05:00:00Z"}), encoding="utf-8")
        with self.assertRaises(memoria.BloqueoError) as ctx:
            memoria.Bloqueo(self.carpeta).tomar()
        texto = str(ctx.exception)
        self.assertIn("999999", texto)
        self.assertIn("equipo-antiguo", texto)
        self.assertIn("2026-12-14T05:00:00Z", texto)
        self.assertIn("ciclo liberar", texto)
        with self.assertRaises(ValueError):
            memoria.Bloqueo(self.carpeta).liberar("corta")
        self.assertTrue((self.carpeta / "ciclo.lock").exists())
        memoria.Bloqueo(self.carpeta).liberar("confirmo que el proceso ya no existe")
        self.assertFalse((self.carpeta / "ciclo.lock").exists())
        memoria.Bloqueo(self.carpeta).tomar()  # ya se puede tomar

    def test_dos_tomas_simultaneas_no_pasan(self):
        memoria.Bloqueo(self.carpeta).tomar()
        with self.assertRaises(memoria.BloqueoError):
            memoria.Bloqueo(self.carpeta).tomar()


class IdentidadYClaveTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_dos_clones_del_mismo_repositorio_comparten_identidad(self):
        origen = self.tmp / "origen"
        origen.mkdir()
        git(origen, "init", "-q")
        git(origen, "symbolic-ref", "HEAD", "refs/heads/main")
        (origen / "a.txt").write_text("x\n", encoding="utf-8")
        git(origen, "add", "a.txt")
        git(origen, "commit", "-q", "-m", "base")
        clon = self.tmp / "clon"
        git(self.tmp, "clone", "-q", str(origen), str(clon))
        self.assertEqual(objetos.identidad_repo(origen), objetos.identidad_repo(clon))

    def test_con_varias_raices_gana_la_menor_en_orden_lexicografico(self):
        r = self.tmp / "r"
        r.mkdir()
        git(r, "init", "-q")
        git(r, "symbolic-ref", "HEAD", "refs/heads/main")
        (r / "a.txt").write_text("x\n", encoding="utf-8")
        git(r, "add", "a.txt")
        git(r, "commit", "-q", "-m", "raiz1")
        git(r, "checkout", "-q", "--orphan", "otra")
        (r / "b.txt").write_text("y\n", encoding="utf-8")
        git(r, "add", "b.txt")
        git(r, "commit", "-q", "-m", "raiz2")
        git(r, "checkout", "-q", "main")
        raices = sorted(git(r, "rev-list", "--max-parents=0", "--all").split())
        self.assertEqual(len(raices), 2)
        self.assertEqual(objetos.identidad_repo(r), raices[0])

    def test_clave_de_ciclo_depende_de_identidad_y_rama(self):
        a = memoria.clave_ciclo("abc", "main")
        self.assertEqual(a, memoria.clave_ciclo("abc", "main"))
        self.assertNotEqual(a, memoria.clave_ciclo("abc", "otra"))
        self.assertNotEqual(a, memoria.clave_ciclo("xyz", "main"))
        self.assertRegex(a, r"^[0-9a-f]{16}$")


class AvisoRutaLargaTests(unittest.TestCase):
    def test_ruta_mayor_de_240_avisa(self):
        self.assertIsNotNone(common.aviso_ruta_larga("C:\\" + "a" * 250))
        self.assertIsNone(common.aviso_ruta_larga("C:\\corta"))


class MemoriaCarpetaTests(unittest.TestCase):
    def test_ronda_se_guarda_y_se_descarga(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            mem = memoria.MemoriaCarpetaCiclo(tmp / "ciclo")
            mem.guardar_ronda("20261214T060000Z-x", {"run_id": "20261214T060000Z-x", "findings": []},
                              [{"id": "TRN-001-aaaaaaaaaa", "tipo": "falso_positivo"}])
            self.assertEqual(mem.leer("20261214T060000Z-x")[0]["tipo"], "falso_positivo")
            dest = tmp / "baseline"
            mem.descargar("20261214T060000Z-x", dest)
            self.assertTrue((dest / "hallazgos.json").is_file())
            self.assertTrue((dest / "decisiones.json").is_file())


if __name__ == "__main__":
    unittest.main()
