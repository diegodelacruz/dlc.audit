"""Validación estructural: enlaces rotos, AGENTS.md, mezcla de responsabilidades, checklist y entrega sin permisos."""
from __future__ import annotations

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
from dlc_audit.scan import run_scan
from dlc_audit.validate import validate_run
from test_protocol import finish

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

    def test_push_failure_keeps_the_audit_and_reports_the_reason(self):
        run, run_path, _ = self.audited_run()
        not_a_remote = self.base / "no-es-un-remoto"
        not_a_remote.mkdir()
        res = publish(run_path, push=True, remote_url=str(not_a_remote))
        self.assertFalse(res["pushed"])
        self.assertIn("push_error", res)
        self.assertTrue(res["files"])

    def test_prompt_without_branch_points_to_the_delivered_report(self):
        run, _, _ = self.audited_run()
        normal = render_integrator_prompt(run, self.base / "con").read_text(encoding="utf-8")
        sin = render_integrator_prompt(run, self.base / "sin", sin_rama=True).read_text(encoding="utf-8")
        self.assertIn("git worktree add", normal)
        self.assertIn(f"audit/{run['run_id']}", normal)
        self.assertNotIn("git worktree add", sin)
        self.assertNotIn(f"rama `audit/{run['run_id']}`", sin)
        self.assertIn("informe.md", sin)
        self.assertNotIn("$", sin.replace("$ ", ""))  # sin variables de plantilla sin sustituir

    def test_cli_publish_failure_regenerates_the_prompt_without_branch(self):
        run, run_path, _ = self.audited_run()
        render_integrator_prompt(run, run_path.parent)
        not_a_remote = self.base / "no-es-un-remoto"
        not_a_remote.mkdir()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["publish", str(run_path), "--push", "--remote-url", str(not_a_remote)])
        self.assertEqual(code, 0)
        self.assertIn("regenerado sin rama", buf.getvalue())
        text = (run_path.parent / "prompt-integrador.md").read_text(encoding="utf-8")
        self.assertNotIn("git worktree add", text)


if __name__ == "__main__":
    unittest.main()
