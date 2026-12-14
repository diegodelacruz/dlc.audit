"""Validación estructural: enlaces rotos, AGENTS.md, mezcla de responsabilidades, checklist y entrega sin permisos."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

from dlc_audit.common import load_catalog, load_profile, save_json
from dlc_audit.gitops import publish
from dlc_audit.__main__ import main
from dlc_audit.render import render_integrator_prompt, render_report
from dlc_audit.escaneo import run_scan
from dlc_audit.validate import validate_run
from test_protocol import finish


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()

GOOD_SKILL = "---\nname: buena-skill\ndescription: Hace algo y se usa cuando el usuario lo pide.\n---\ncuerpo\n"


def make_repo(base: Path, files: dict[str, str]) -> Path:
    root = base / "objetivo"
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def rule_ids(run: dict) -> set[str]:
    return {f["rule_id"] for f in run["findings"]}


class CatalogTests(unittest.TestCase):
    def test_new_rules_have_the_expected_method(self):
        catalog = load_catalog(load_profile("default"))
        self.assertEqual(catalog["TRN-010"]["method"], "deterministic")
        self.assertEqual(catalog["SKL-017"]["method"], "deterministic")
        self.assertEqual(catalog["PYT-008"]["method"], "judgment")

    def test_no_rule_limits_the_length_of_a_python_file(self):
        # El tamaño en líneas no es un criterio: la regla de juicio no fija ningún número.
        rule = load_catalog(load_profile("default"))["PYT-008"]
        self.assertNotRegex(rule["description"] + rule["acceptance"], r"\d+\s*(líneas|lineas)")


class StructuralDetectorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def scan(self, files: dict[str, str]) -> dict:
        repo = make_repo(self.base / str(abs(hash(tuple(sorted(files))))), files)
        run = run_scan(repo)
        errors, _ = validate_run(run, repo)
        self.assertEqual(errors, [])
        return run

    def test_broken_link_in_documentation_is_detected(self):
        run = self.scan({"README.md": "# Demo\n\nVer [guia](docs/guia.md) y [ok](README.md).\n"})
        self.assertIn("TRN-010", rule_ids(run))

    def test_links_inside_code_blocks_and_external_urls_are_ignored(self):
        text = "# Demo\n\n```\n[x](no-existe.md)\n```\n\nVer [web](https://ejemplo.com) y [propio](README.md).\n"
        run = self.scan({"README.md": text})
        self.assertNotIn("TRN-010", rule_ids(run))

    def test_skill_without_agents_md_is_reported(self):
        run = self.scan({".claude/skills/buena-skill/SKILL.md": GOOD_SKILL})
        self.assertIn("SKL-017", rule_ids(run))

    def test_skill_with_agents_md_and_claude_md_that_references_it_is_clean(self):
        run = self.scan({
            "AGENTS.md": "# Reglas\n",
            "CLAUDE.md": "Ver AGENTS.md para las reglas comunes.\n",
            ".claude/skills/buena-skill/SKILL.md": GOOD_SKILL,
        })
        self.assertNotIn("SKL-017", rule_ids(run))

    def test_claude_md_that_does_not_reference_agents_md_is_reported(self):
        run = self.scan({
            "AGENTS.md": "# Reglas\n",
            "CLAUDE.md": "Reglas duplicadas, sin referencia.\n",
            ".claude/skills/buena-skill/SKILL.md": GOOD_SKILL,
        })
        self.assertIn("SKL-017", rule_ids(run))

    def test_python_module_is_left_pending_for_judgment(self):
        run = self.scan({"src/calculo.py": "def interes(c, t):\n    return c * t\n"})
        status = {r["id"]: r["status"] for r in run["rules"]}
        self.assertEqual(status["PYT-008"], "pending")


class ChecklistAndFallbackTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def audited_run(self):
        repo = make_repo(self.base / "t", {
            "README.md": "# Demo\n\nVer [guia](docs/guia.md).\n",
            ".claude/skills/buena-skill/SKILL.md": GOOD_SKILL,
        })
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
                        "commit", "-q", "-m", "inicial"], check=True)
        run = finish(run_scan(repo, ref="main"), repo)
        run_path = self.base / "run" / "hallazgos.json"
        save_json(run_path, run)
        render_report(run, run_path.parent, index=[])
        return run, run_path, repo

    def test_report_contains_one_checkbox_per_finding(self):
        run, _, _ = self.audited_run()
        self.assertTrue(run["findings"])
        out = self.base / "report"
        text = render_report(run, out, index=[]).read_text(encoding="utf-8")
        self.assertIn("## Checklist para el integrador", text)
        for f in run["findings"]:
            self.assertIn(f"- [ ] `{f['id']}`", text)

    # P15 (decisión 20261210-rama-de-auditoria-obligatoria): en modo remoto la rama audit/<run_id> es obligatoria.
    # Sin permiso de escritura publish se detiene y pide permiso; no hay flujo sin rama publicada.
    def test_push_failure_stops_and_asks_for_write_permission(self):
        from dlc_audit.gitops import GitError
        run, run_path, _ = self.audited_run()
        not_a_remote = self.base / "no-es-un-remoto"
        not_a_remote.mkdir()
        with self.assertRaises(GitError) as ctx:
            publish(run_path, push=True, remote_url=str(not_a_remote))
        self.assertIn("permiso de escritura", str(ctx.exception))

    def test_integrator_prompt_always_points_to_the_audit_branch(self):
        import inspect
        run, _, _ = self.audited_run()
        self.assertNotIn("sin_rama", inspect.signature(render_integrator_prompt).parameters)
        text = render_integrator_prompt(run, self.base / "salida_integrador").read_text(encoding="utf-8")
        self.assertIn("git worktree add", text)
        self.assertIn(f"audit/{run['run_id']}", text)
        self.assertNotIn("directorio de trabajo del auditor", text)

    def test_cli_publish_failure_is_an_error_and_regenerates_nothing(self):
        run, run_path, _ = self.audited_run()
        render_integrator_prompt(run, run_path.parent)
        before = (run_path.parent / "prompt-integrador.md").read_text(encoding="utf-8")
        not_a_remote = self.base / "no-es-un-remoto"
        not_a_remote.mkdir()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["publish", str(run_path), "--push", "--remote-url", str(not_a_remote)])
        self.assertEqual(code, 1)
        self.assertIn("ERROR:", buf.getvalue())
        self.assertIn("permiso de escritura", buf.getvalue())
        self.assertEqual((run_path.parent / "prompt-integrador.md").read_text(encoding="utf-8"), before)

    def test_render_has_no_sin_rama_option(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["render", "x.json", "--sin-rama"])


if __name__ == "__main__":
    unittest.main()
