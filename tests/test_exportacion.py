"""Exportación por blobs del commit para el juicio y validate desde el commit (decisión d02, commit 7)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import dlc_audit.gitops as gitops
from dlc_audit.escaneo import run_scan
from dlc_audit.objetos import ObjetosError
from dlc_audit.validate import validate_run

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
EVAL = b"def run(x):\n    return eval(x)\n"


def git(cwd, *args):
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


def repo(path: Path, archivos: dict[str, bytes]) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q")
    git(path, "symbolic-ref", "HEAD", "refs/heads/main")
    for rel, data in archivos.items():
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_bytes(data)
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "base")
    return path


class ExportacionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.patch = mock.patch.dict("os.environ", {"DLC_AUDIT_WORKDIR": str(self.tmp / "workdir")})
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self._tmp.cleanup()

    def test_la_exportacion_guarda_los_bytes_exactos_del_commit(self):
        crlf = b"linea uno\r\nlinea dos\r\n"
        r = repo(self.tmp / "r", {"app.py": EVAL, "notas.txt": crlf})
        run = run_scan(r, "default", ref="main")
        carpeta = Path(run["exportacion"]["carpeta"])
        self.assertTrue(carpeta.is_dir())
        self.assertEqual((carpeta / "notas.txt").read_bytes(), crlf)
        self.assertEqual((carpeta / "app.py").read_bytes(), EVAL)

    def test_validate_lee_la_exportacion_aunque_el_disco_cambie(self):
        r = repo(self.tmp / "r", {"app.py": EVAL})
        run = run_scan(r, "default", ref="main")
        self.assertTrue(run["findings"], "el commit debe producir hallazgos")
        (r / "app.py").write_bytes(b"def run(x):\n    return x\n")  # disco distinto, sin commit
        errores, _ = validate_run(run, final=False)
        self.assertEqual([e for e in errores if "extracto" in e or "no coincide" in e], [], errores)

    def test_rutas_que_solo_difieren_en_mayusculas_se_rechazan(self):
        # Los dos blobs se registran en el índice sin escribir archivos: en Windows, a.txt y A.txt son el mismo archivo.
        r = self.tmp / "r"
        r.mkdir()
        git(r, "init", "-q")
        git(r, "symbolic-ref", "HEAD", "refs/heads/main")
        for nombre, data in (("a.txt", b"uno\n"), ("A.txt", b"dos\n")):
            sha = subprocess.run(["git", "-C", str(r), "hash-object", "-w", "--stdin"], input=data, capture_output=True,
                                 check=True).stdout.decode().strip()
            git(r, "update-index", "--add", "--cacheinfo", f"100644,{sha},{nombre}")
        git(r, "commit", "-q", "-m", "mayusculas")
        with self.assertRaises(ObjetosError) as ctx:
            run_scan(r, "default", ref="main")
        self.assertIn("mayúsculas", str(ctx.exception))

    def test_publish_no_publica_rutas_locales_de_la_exportacion(self):
        r = repo(self.tmp / "r", {"app.py": EVAL})
        run = run_scan(r, "default", ref="main")
        run_path = self.tmp / "runs" / "x" / "hallazgos.json"
        run_path.parent.mkdir(parents=True)
        (run_path.parent / "informe.md").write_text("# Informe\n", encoding="utf-8")
        run_path.write_text(json.dumps(run), encoding="utf-8")
        capturado = {}

        def conservar(ruta, raices, principal):  # no borrar: se inspecciona el archivo publicado
            capturado["clon"] = ruta

        with mock.patch("dlc_audit.gitops.safe_source", return_value=True), \
                mock.patch("dlc_audit.validate.validate_run", return_value=([], [])), \
                mock.patch("dlc_audit.gitops.limpiar_carpeta", side_effect=conservar):
            gitops.publish(run_path, push=False, remote_url=str(self.tmp / "no-existe.git"))
        publicado = json.loads((capturado["clon"] / "clone" / ".audit" / run["run_id"] / "hallazgos.json")
                               .read_text(encoding="utf-8"))
        texto = json.dumps(publicado)
        self.assertNotIn(run["exportacion"]["carpeta"], texto)
        self.assertNotIn(str(r), texto)
        self.assertEqual(publicado["exportacion"]["carpeta"], "(local)")


if __name__ == "__main__":
    unittest.main()
