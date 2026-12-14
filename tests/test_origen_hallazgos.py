from tests import aislamiento
aislamiento.comprobar()
import unittest
from pathlib import Path

from dlc_audit.ciclo import _integration_run
from dlc_audit.common import corregibles, is_blocking, load_profile
from dlc_audit.render import render_integrator_prompt


def hallazgo(path: str, severity: str = "medium") -> dict:
    return {"id": f"X-{path}", "rule_id": "X-001", "rule_version": "1", "severity": severity,
            "confidence": "verified", "title": "t", "description": "d", "recommendation": "r",
            "effort": "S", "change_group": "g", "detected_by": "scan", "status": "open",
            "evidence": [{"type": "file", "path": path, "line_start": 1, "line_end": 1, "excerpt": "x"}]}


def run_base(findings: list[dict]) -> dict:
    return {"target": {"name": "demo", "path": "", "revision": "", "dirty": False},
            "profile": {"name": "default"}, "limitations": [], "findings": findings}


class OrigenHallazgosTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile("default", Path(__file__).resolve().parents[1])
        self.res = {"base_revision": "b" * 40, "branch_revision": "r" * 40, "merged": "m" * 40, "behind": 0,
                    "branch_files": ["src/b.py"]}

    def test_findings_are_tagged_by_origin(self):
        run = _integration_run(run_base([hallazgo("src/b.py"), hallazgo("README.md")]), self.res,
                               "/tmp/x", "main", "B")
        origenes = {f["evidence"][0]["path"]: f["origen"] for f in run["findings"]}
        self.assertEqual(origenes, {"src/b.py": "rama", "README.md": "base"})

    def test_inherited_finding_never_blocks(self):
        run = _integration_run(run_base([hallazgo("README.md", "high")]), self.res, "/tmp/x", "main", "B")
        self.assertFalse(is_blocking(run["findings"][0], self.profile))

    def test_branch_finding_still_blocks(self):
        run = _integration_run(run_base([hallazgo("src/b.py", "medium")]), self.res, "/tmp/x", "main", "B")
        self.assertTrue(is_blocking(run["findings"][0], self.profile))

    def test_inherited_findings_do_not_reach_integrator_prompt(self):
        run = _integration_run(run_base([hallazgo("README.md")]), self.res, "/tmp/x", "main", "B")
        self.assertEqual(corregibles(run["findings"]), [])
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(render_integrator_prompt(run, Path(tmp) / "out"))


if __name__ == "__main__":
    unittest.main()
