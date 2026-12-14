"""Guardia del juicio sobre el repositorio del usuario (decisión B): el estado de git y las puntas de todas las ramas
locales se comparan antes y después del juicio."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import aislamiento
aislamiento.comprobar()

import dlc_audit.guardia as guardia  # noqa: E402

GIT = ["git", "-c", "user.name=u", "-c", "user.email=u@example.invalid"]


def git(cwd, *args) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


class GuardiaLocalTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "a.txt").write_text("uno\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "branch", "A")
        self.run_dir = self.tmp / "ronda"
        self.run_dir.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_sin_cambios_no_hay_avisos(self):
        guardia.antes(self.run_dir, self.repo)
        self.assertEqual(guardia.despues(self.run_dir, self.repo), [])

    def test_mover_una_rama_del_usuario_se_detecta(self):
        guardia.antes(self.run_dir, self.repo)
        git(self.repo, "checkout", "-q", "A")
        (self.repo / "a.txt").write_text("dos\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "cambio durante el juicio")
        git(self.repo, "checkout", "-q", "main")
        cambios = guardia.despues(self.run_dir, self.repo)
        self.assertTrue(any("ramas" in c and "A" in c for c in cambios), cambios)

    def test_crear_un_archivo_en_el_repositorio_se_detecta(self):
        guardia.antes(self.run_dir, self.repo)
        (self.repo / "nuevo.txt").write_text("x\n", encoding="utf-8")
        cambios = guardia.despues(self.run_dir, self.repo)
        self.assertTrue(any("nuevo.txt" in c for c in cambios), cambios)


if __name__ == "__main__":
    unittest.main()
