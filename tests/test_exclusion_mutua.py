"""Exclusión mutua y simulación de integración: rama atrasada, conflictos, punta de la rama en el cierre."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import subprocess
import tempfile
import unittest
from pathlib import Path

from dlc_audit.closure import check_closure
from dlc_audit.gitops import simulate_integration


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


class IntegrationSimulationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.repo = self.base / "repo"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        commit(self.repo, "app.py", "x = 1\n", "inicial")

    def tearDown(self):
        self._tmp.cleanup()

    def branch_from_main(self, name: str):
        git(self.repo, "checkout", "-q", "-b", name, "main")

    def test_clean_integration_gives_a_merged_commit(self):
        # main avanza antes de ramificar B: B está al día y los cambios se pueden combinar.
        commit(self.repo, "main_extra.py", "z = 3\n", "cambio en main")
        self.branch_from_main("B")
        commit(self.repo, "otro.py", "y = 2\n", "cambio en B")
        res = simulate_integration(str(self.repo), "main", "B")
        self.assertFalse(res["ok"] and res["behind"])
        self.assertTrue(res["ok"], res["reason"])
        self.assertRegex(res["merged"], r"^[0-9a-f]{40}$")
        self.assertIn("otro.py", res["files"])

    def test_behind_branch_is_blocked_immediately(self):
        self.branch_from_main("B")
        commit(self.repo, "otro.py", "y = 2\n", "cambio en B")
        git(self.repo, "checkout", "-q", "main")
        commit(self.repo, "main_extra.py", "z = 3\n", "avance de main")
        res = simulate_integration(str(self.repo), "main", "B")
        self.assertFalse(res["ok"])
        self.assertEqual(res["behind"], 1)
        self.assertIn("atrasada", res["reason"])

    def test_behind_branch_runs_only_when_explicitly_allowed(self):
        self.branch_from_main("B")
        commit(self.repo, "otro.py", "y = 2\n", "cambio en B")
        git(self.repo, "checkout", "-q", "main")
        commit(self.repo, "main_extra.py", "z = 3\n", "avance de main")
        res = simulate_integration(str(self.repo), "main", "B", allow_behind=True)
        self.assertTrue(res["ok"], res["reason"])

    def test_without_allow_behind_a_conflict_is_never_reached(self):
        commit(self.repo, "app.py", "x = 3\n", "main cambia app.py")
        self.branch_from_main("B")
        commit(self.repo, "app.py", "x = 2\n", "B cambia app.py")
        git(self.repo, "checkout", "-q", "main")
        commit(self.repo, "app.py", "x = 4\n", "main sigue cambiando app.py")
        res = simulate_integration(str(self.repo), "main", "B")
        self.assertFalse(res["ok"])
        self.assertEqual(res["conflicts"], [])
        self.assertIn("atrasada", res["reason"])

    def test_conflicting_change_is_reported_with_the_file(self):
        self.branch_from_main("B")
        commit(self.repo, "app.py", "x = 2\n", "B cambia app.py")
        git(self.repo, "checkout", "-q", "main")
        commit(self.repo, "app.py", "x = 3\n", "main cambia app.py")
        git(self.repo, "checkout", "-q", "B")
        # Un conflicto exige ramas divergentes, es decir, B atrasada: solo se simula si se permite.
        res = simulate_integration(str(self.repo), "main", "B", allow_behind=True)
        self.assertFalse(res["ok"])
        self.assertEqual(res["conflicts"], ["app.py"])
        self.assertIsNone(res["merged"])

    def test_simulation_never_writes_to_the_source(self):
        self.branch_from_main("B")
        commit(self.repo, "otro.py", "y = 2\n", "cambio en B")
        before = git(self.repo, "rev-parse", "main")
        simulate_integration(str(self.repo), "main", "B")
        self.assertEqual(git(self.repo, "rev-parse", "main"), before)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")


class ClosureTipTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.work = self.base / "work"
        self.remote = self.base / "origin.git"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.work)], check=True)
        self.audited = commit(self.work, "app.py", "x = 1\n", "inicial")
        git(self.work, "checkout", "-q", "-b", "B")
        self.audited_b = commit(self.work, "b.py", "b = 1\n", "B inicial")
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True)
        git(self.work, "push", "-q", str(self.remote), "main", "B")
        self.baseline = {"run_id": "r", "findings": [], "target": {"revision": self.audited_b, "ref": "B"}}

    def tearDown(self):
        self._tmp.cleanup()

    def cierre(self, head: str, branch: str = "B") -> dict:
        return {"run_id": "r", "base_revision": self.audited_b, "head_revision": head,
                "branch": branch, "findings": []}

    def tip_errors(self, cierre: dict) -> list[str]:
        check = check_closure(self.baseline, cierre, self.work, remote=str(self.remote))
        return [e for e in check["errors"] if "punta" in e or "audit/" in e or "no existe" in e]

    def test_cierre_with_the_current_tip_is_accepted(self):
        self.assertEqual(self.tip_errors(self.cierre(self.audited_b)), [])

    def test_tip_moved_after_the_declared_head_is_rejected(self):
        # El integrador declara B1 y después alguien empuja B2: el cierre ya no describe la punta.
        b1 = commit(self.work, "b.py", "b = 2\n", "corrección")
        git(self.work, "push", "-q", str(self.remote), "B")
        b2 = commit(self.work, "b.py", "b = 3\n", "otro cambio")
        git(self.work, "push", "-q", str(self.remote), "B")
        errors = self.tip_errors(self.cierre(b1))
        self.assertEqual(len(errors), 1)
        self.assertIn("exclusión mutua", errors[0])
        self.assertEqual(self.tip_errors(self.cierre(b2)), [])

    def test_closure_cannot_declare_an_audit_branch(self):
        errors = self.tip_errors(self.cierre(self.audited_b, branch="audit/20261203T000000Z-demo"))
        self.assertTrue(errors)
        self.assertIn("auditoría", errors[0])


if __name__ == "__main__":
    unittest.main()
