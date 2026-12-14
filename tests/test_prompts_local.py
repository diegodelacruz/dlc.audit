"""Prompts del modo local: sin push, sin remoto, sin escribir en audit/; el integrador hace commit en su rama local y
comunica el SHA completo; el merge local usa git merge --no-ff en el repositorio del usuario."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import aislamiento
aislamiento.comprobar()

from dlc_audit.escaneo import run_scan  # noqa: E402
from dlc_audit.render import render_integrator_prompt, render_merge_prompt  # noqa: E402

GIT = ["git", "-c", "user.name=u", "-c", "user.email=u@example.invalid"]


def git(cwd, *args) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


class PromptsLocalTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "app.py").write_text("def run(x):\n    return x\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "checkout", "-q", "-b", "A")
        (self.repo / "app.py").write_text("def run(x):\n    return eval(x)\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "A")
        self.run = run_scan(self.repo, "default", ref="A")
        self.run["modo"] = "local"
        self.run["origen"] = {"tipo": "local", "nombre": "repo", "identidad": "x"}

    def tearDown(self):
        self._tmp.cleanup()

    def test_prompt_del_integrador_local_no_hace_push_y_pide_el_sha_completo(self):
        ruta = render_integrator_prompt(self.run, self.tmp / "out")
        self.assertIsNotNone(ruta)
        texto = ruta.read_text(encoding="utf-8")
        self.assertNotIn("Haz push", texto)
        self.assertNotIn("git push", texto)
        self.assertIn("git rev-parse HEAD", texto)
        self.assertIn(str(self.repo), texto)
        self.assertIn("audit/", texto)  # solo para prohibir escribir en audit/*

    def test_prompt_de_merge_local_usa_merge_local_sin_origin_ni_push(self):
        texto = render_merge_prompt(dict(self.run, target=dict(self.run["target"], revision=self.run["target"]["revision"])),
                                    "A", "main")
        self.assertIn("git merge --no-ff A", texto)
        self.assertNotIn("origin", texto)
        self.assertNotIn("git push", texto)
        self.assertNotIn("Empuja", texto)


if __name__ == "__main__":
    unittest.main()
