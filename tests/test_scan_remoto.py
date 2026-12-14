"""Regla 12: `scan` solo audita lo commiteado y presente en el remoto; si no, se detiene sin hallazgos."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from dlc_audit.__main__ import main
from dlc_audit.common import remote_errors

ID = ["-c", "user.name=t", "-c", "user.email=t@t"]


def git(path: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(path), *ID, *args], check=True, capture_output=True)


def make_origin(base: Path) -> Path:
    """Repositorio ficticio que hace de remoto."""
    origin = base / "origen"
    origin.mkdir()
    (origin / "README.md").write_text("# Ficticio\n", encoding="utf-8")
    git(origin, "init", "-q")
    git(origin, "checkout", "-q", "-b", "main")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "x")
    return origin


def clone(origin: Path, base: Path) -> Path:
    """Clon remoto: lleva los metadatos de origen que escribe fetch (D-01 revisada)."""
    from dlc_audit.common import escribir_origen
    dest = base / "clon"
    subprocess.run(["git", "clone", "-q", str(origin), str(dest)], check=True, capture_output=True)
    escribir_origen(dest, "remoto", str(origin))
    return dest


class RemoteGuardTests(unittest.TestCase):
    def setUp(self):
        # P13: el estado de dlc.audit (limpio y subido) se prueba en test_estado_auditor; aquí no depende
        # del checkout de quien ejecuta las pruebas.
        guard = mock.patch("dlc_audit.ciclo.auditor_errors", return_value=[])
        guard.start()
        self.addCleanup(guard.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)

    def run_scan_cli(self, target: Path) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["scan", str(target)])
        return code, buf.getvalue()

    def test_clean_clone_in_the_remote_is_audited(self):
        target = clone(make_origin(self.base), self.base)
        self.assertEqual(remote_errors(target), [])
        code, out = self.run_scan_cli(target)
        self.assertEqual(code, 0)
        self.assertIn("Run:", out)

    def test_folder_without_git_is_refused(self):
        target = self.base / "carpeta"
        target.mkdir()
        (target / "a.py").write_text("x = 1\n", encoding="utf-8")
        code, out = self.run_scan_cli(target)
        self.assertEqual(code, 1)
        self.assertIn("No se generaron hallazgos.", out)
        self.assertNotIn("Run:", out)

    def test_repository_without_remote_is_refused(self):
        # Un clon remoto al que se le quita el remoto: la guardia de remoto lo rechaza.
        target = clone(make_origin(self.base), self.base)
        git(target, "remote", "remove", "origin")
        code, out = self.run_scan_cli(target)
        self.assertEqual(code, 1)
        self.assertIn("no tiene remoto", out)

    def test_uncommitted_changes_are_refused(self):
        target = clone(make_origin(self.base), self.base)
        (target / "nuevo.py").write_text("x = 1\n", encoding="utf-8")
        code, out = self.run_scan_cli(target)
        self.assertEqual(code, 1)
        self.assertIn("cambios sin commit", out)
        self.assertFalse((self.base / "wd" / "runs").exists())

    def test_commit_not_pushed_is_refused(self):
        target = clone(make_origin(self.base), self.base)
        (target / "nuevo.py").write_text("x = 1\n", encoding="utf-8")
        git(target, "add", "-A")
        git(target, "commit", "-q", "-m", "local")
        code, out = self.run_scan_cli(target)
        self.assertEqual(code, 1)
        self.assertIn("no está en ninguna rama remota", out)


if __name__ == "__main__":
    unittest.main()
