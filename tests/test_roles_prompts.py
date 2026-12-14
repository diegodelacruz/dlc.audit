"""El prompt del integrador solo contiene instrucciones del integrador.

Las órdenes del auditor (rol, skill reaudit, closure) no deben aparecer en el prompt
que se pega al integrador. El prompt de cierre para el auditor lo genera el integrador
a partir de la plantilla, con los datos y el JSON, sin instrucciones de rol."""

from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import subprocess
import tempfile
import unittest
from pathlib import Path

from dlc_audit.common import save_json
from dlc_audit.gitops import fetch
from dlc_audit.render import render_integrator_prompt, render_prompts, render_report
from dlc_audit.escaneo import run_scan
from test_audit import build_target
from test_protocol import finish, git


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()

# Frases que son órdenes dirigidas al auditor y no deben estar en el prompt del integrador.
AUDITOR_ORDERS = (
    "Rol: eres",
    "eres el AUDITOR",
    "Ejecuta la skill",
    "reaudit",
    "python -m dlc_audit closure",
    "publica la nueva rama",
    "Si el dictamen es NO APROBADO",
)


class RolesPromptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls._tmp.name)
        src = build_target(cls.base)
        git(src, "branch", "-M", "main")
        cls.remote = cls.base / "origin.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(src), str(cls.remote)], check=True)
        git(src, "remote", "add", "origin", str(cls.remote))
        git(src, "fetch", "-q", "origin")
        git(src, "branch", "-u", "origin/main", "main")
        cls.work = cls.base / "work"

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        info = fetch(str(self.remote), self.work, "main")
        run = run_scan(Path(info["path"]), ref="main")
        run = finish(run, Path(info["path"]))
        run_path = self.base / "roles" / "hallazgos.json"
        save_json(run_path, run)
        index = render_prompts(run, run_path.parent)
        render_integrator_prompt(run, run_path.parent)
        render_report(run, run_path.parent, index, has_integrator_prompt=True)
        self.run = run
        self.text = (run_path.parent / "prompt-integrador.md").read_text(encoding="utf-8")

    def test_01_integrator_prompt_has_no_auditor_orders(self):
        for order in AUDITOR_ORDERS:
            self.assertNotIn(order, self.text, f"El prompt del integrador no debe contener: {order!r}")

    def test_02_closure_prompt_is_data_only_and_has_header(self):
        closure = self.text.split("## Prompt de cierre para el auditor", 1)[1]
        self.assertIn(f"# Cierre de ronda {self.run.get('round', 1)}: solicitud de re-auditoría", closure)
        self.assertIn('"run_id": "' + self.run["run_id"] + '"', closure)
        self.assertIn("**CONVERSACIÓN: ", closure)
        self.assertIn(self.run["target"]["revision"], closure)

    def test_03_step_six_asks_integrator_to_generate_the_auditor_prompt(self):
        step6 = [line for line in self.text.splitlines() if line.startswith("6. ")][0]
        self.assertIn("Prompt de cierre para el auditor", step6)
        self.assertIn("CONVERSACIÓN:", step6)

    def test_04_every_finding_has_an_id_in_the_closure_template(self):
        closure = self.text.split("## Prompt de cierre para el auditor", 1)[1]
        for f in self.run["findings"]:
            if f.get("severity") and f["id"]:
                self.assertIn(f["id"], closure)


class RevisionPromptTests(RolesPromptTests):
    """El prompt de revisión se pega tal cual: sin marcadores ni datos por completar."""

    def revision(self, url=None, ref=None) -> str:
        from dlc_audit.render import render_revision_prompt
        return render_revision_prompt(self.run, url or self.run["target"]["url"], ref or self.run["target"]["ref"])

    def test_05_revision_prompt_has_no_placeholders(self):
        import re
        text = self.revision()
        self.assertIsNone(re.search(r"<[^>\n]*>", text), "El prompt de revisión no debe tener marcadores")
        self.assertNotIn("...", text)

    def test_06_revision_prompt_lists_every_baseline_finding(self):
        text = self.revision()
        for f in self.run["findings"]:
            self.assertIn(f"`{f['id']}`", text)
        self.assertIn(self.run["run_id"], text)
        self.assertIn(f"audit/{self.run['run_id']}", text)

    def test_07_revision_prompt_refuses_missing_repository_or_branch(self):
        from dlc_audit.render import render_revision_prompt
        with self.assertRaises(ValueError):
            render_revision_prompt(self.run, "", self.run["target"]["ref"])
        with self.assertRaises(ValueError):
            render_revision_prompt(self.run, self.run["target"]["url"], "")


if __name__ == "__main__":
    unittest.main()
