"""Análisis del árbol combinado (main + rama): lo que la rama sola no muestra y la publicación bloqueada si está atrasada."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import subprocess
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from dlc_audit.common import save_json
from dlc_audit.gitops import GitError, publish, simulate_integration
from dlc_audit.escaneo import run_scan


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()

ID = ["-c", "user.name=t", "-c", "user.email=t@t"]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *ID, *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, rel: str, text: str, msg: str) -> str:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


class MergedTreeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.repo = self.base / "demo-repo"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        commit(self.repo, "src/app.py", "def f():\n    return 1\n", "inicial")
        git(self.repo, "checkout", "-q", "-b", "B")
        commit(self.repo, "src/b.py", "def g():\n    return 2\n", "B agrega b.py")
        git(self.repo, "checkout", "-q", "main")
        # main avanza después de ramificar B: su README tiene un enlace roto.
        commit(self.repo, "README.md", "# Demo\n\nVer [guia](docs/guia.md).\n", "main agrega README")

    def tearDown(self):
        self._tmp.cleanup()

    def branch_only_rules(self) -> set[str]:
        git(self.repo, "checkout", "-q", "B")
        try:
            return {f["rule_id"] for f in run_scan(self.repo, ref="B")["findings"]}
        finally:
            git(self.repo, "checkout", "-q", "main")

    def test_behind_branch_analysis_sees_the_base_changes(self):
        # Sin el árbol combinado, B no tiene README y no hay hallazgo; combinada con main sí aparece.
        self.assertNotIn("TRN-010", self.branch_only_rules())
        res = simulate_integration(str(self.repo), "main", "B", allow_behind=True,
                                   on_merged=lambda p: run_scan(p, ref="main+B"))
        self.assertTrue(res["ok"])
        self.assertGreater(res["behind"], 0)
        run = res["run"]
        self.assertIn("TRN-010", {f["rule_id"] for f in run["findings"]})
        self.assertEqual(run["target"]["name"], "demo-repo")

    def test_up_to_date_branch_gives_the_same_findings_as_the_branch(self):
        git(self.repo, "checkout", "-q", "B")
        git(self.repo, "merge", "-q", "--no-edit", "main")
        git(self.repo, "checkout", "-q", "main")
        res = simulate_integration(str(self.repo), "main", "B", on_merged=lambda p: run_scan(p, ref="main+B"))
        self.assertTrue(res["ok"])
        self.assertEqual(res["behind"], 0)
        self.assertEqual(res["merged"], res["branch_revision"])
        self.assertEqual({f["rule_id"] for f in res["run"]["findings"]}, self.branch_only_rules())

    def test_publish_refuses_a_behind_integration(self):
        res = simulate_integration(str(self.repo), "main", "B", allow_behind=True,
                                   on_merged=lambda p: run_scan(p, ref="main+B"))
        run = res["run"]
        run["target"].update(path=str(self.repo), revision=res["branch_revision"])
        run["integration"] = {"base": "main", "branch": "B", "behind": res["behind"], "simulated": True,
                              "base_revision": res["base_revision"], "branch_revision": res["branch_revision"],
                              "merged": res["merged"]}
        run_path = self.base / "run" / "hallazgos.json"
        save_json(run_path, run)
        with self.assertRaises(GitError) as ctx:
            publish(run_path, push=False)
        self.assertIn("atrasada", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()


class BehindConfirmationTests(unittest.TestCase):
    """La CLI no audita una rama atrasada sin confirmación del usuario."""

    def setUp(self):
        # P13: el estado de dlc.audit (limpio y subido) se prueba en test_estado_auditor; aquí no depende
        # del checkout de quien ejecuta las pruebas.
        guard = mock.patch("dlc_audit.ciclo.auditor_errors", return_value=[])
        guard.start()
        self.addCleanup(guard.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.repo = self.base / "demo-repo"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        commit(self.repo, "src/app.py", "def f():\n    return 1\n", "inicial")
        git(self.repo, "checkout", "-q", "-b", "B")
        commit(self.repo, "src/b.py", "def g():\n    return 2\n", "B agrega b.py")
        git(self.repo, "checkout", "-q", "main")
        commit(self.repo, "README.md", "# Demo\n", "main avanza")

    def tearDown(self):
        self._tmp.cleanup()

    def cli(self, *extra: str) -> subprocess.CompletedProcess:
        """Ejecuta la CLI en el mismo proceso (el control P13 se sustituye en setUp)."""
        import contextlib
        import io
        import os
        from dlc_audit.__main__ import main
        out = io.StringIO()
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        try:
            with contextlib.redirect_stdout(out):
                code = main(["simulate", str(self.repo), "--base", "main", "--branch", "B",
                             "--scan", "--out", str(self.base / "sim.json"), *extra])
        finally:
            os.environ.pop("DLC_AUDIT_WORKDIR", None)
        return subprocess.CompletedProcess([], code, out.getvalue(), "")

    def test_behind_branch_stops_and_asks_for_confirmation(self):
        proc = self.cli()
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("ATENCIÓN", proc.stdout)
        self.assertIn("confirmación", proc.stdout)
        self.assertNotIn("Run de integración", proc.stdout)

    def test_confirmed_behind_branch_produces_an_informative_run(self):
        proc = self.cli("--allow-behind", "--confirmacion", "Lo apruebo en esta conversación")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)  # atrasada: no es apta, pero se audita
        self.assertIn("Run de integración", proc.stdout)
        self.assertIn("informativo", proc.stdout)
