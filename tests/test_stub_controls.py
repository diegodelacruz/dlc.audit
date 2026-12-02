"""Controles stub (STB-001 a STB-004, señales deterministas) y STB-005/006 como juicio.

Decisiones: 20261202-deteccion-controles-stub-aceptada.md y 20261202-politica-bloqueo-senales-stub.md.
Los candidatos quedan en severidad low con certeza inferential; no bloquean aprobación.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dlc_audit.common import is_blocking, load_profile
from dlc_audit.scan import run_scan
from dlc_audit.validate import validate_run


def scan_rules(files: dict[str, str]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "objetivo"
        for rel, text in files.items():
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        run = run_scan(repo)
        errors, _ = validate_run(run, repo)
        return {"run": run, "errors": errors}  # la evidencia de cada hallazgo se verifica contra el archivo


def findings(files: dict[str, str], rule_id: str) -> list[dict]:
    result = scan_rules(files)
    assert result["errors"] == [], result["errors"]
    return [f for f in result["run"]["findings"] if f["rule_id"] == rule_id]


class PythonStubTests(unittest.TestCase):
    def test_s1_empty_control_is_flagged(self):
        hits = findings({"app/auth.py": "def validate_token(t):\n    pass\n"}, "STB-001")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["confidence"], "inferential")
        self.assertEqual(hits[0]["severity"], "low")

    def test_s1_control_with_logic_is_not_flagged(self):
        self.assertEqual(findings({"app/auth.py": "def validate_token(t):\n    return t.valid()\n"}, "STB-001"), [])

    def test_s1_not_implemented_counts_as_stub(self):
        code = "def verify_key(k):\n    raise NotImplementedError\n"
        self.assertEqual(len(findings({"app/k.py": code}, "STB-001")), 1)

    def test_s2_always_true_control_is_flagged(self):
        hits = findings({"app/a.py": "def check_access(u):\n    return True\n"}, "STB-002")
        self.assertEqual(len(hits), 1)

    def test_s2_control_with_a_real_negative_return_is_not_flagged(self):
        code = "def check_access(u):\n    if not u:\n        return False\n    return True\n"
        self.assertEqual(findings({"app/a.py": code}, "STB-002"), [])

    def test_legitimate_status_check_returning_a_dict_is_not_flagged(self):
        code = "def check_status():\n    return {\"ok\": True}\n"
        self.assertEqual(findings({"app/s.py": code}, "STB-002"), [])
        self.assertEqual(findings({"app/s.py": code}, "STB-001"), [])

    def test_s4_constant_condition_inside_a_control_is_flagged(self):
        code = "def verify_x(v):\n    if True:\n        return v\n"
        self.assertEqual(len(findings({"app/v.py": code}, "STB-002")), 1)

    def test_s4_constant_condition_outside_a_control_is_not_flagged(self):
        code = "def compute(v):\n    if True:\n        return v\n"
        self.assertEqual(findings({"app/v.py": code}, "STB-002"), [])

    def test_s3_discarded_verdict_is_flagged(self):
        code = ("def validate_input(x):\n    return x > 0\n\n"
                "def handler(x):\n    validate_input(x)\n    return x\n")
        hits = findings({"app/h.py": code}, "STB-003")
        self.assertEqual(len(hits), 1)

    def test_s3_used_verdict_is_not_flagged(self):
        code = ("def validate_input(x):\n    return x > 0\n\n"
                "def handler(x):\n    ok = validate_input(x)\n    return ok\n")
        self.assertEqual(findings({"app/h.py": code}, "STB-003"), [])

    def test_s3_control_that_raises_is_not_flagged_when_called_as_statement(self):
        code = ("def check_x(x):\n    if x < 0:\n        raise ValueError('negativo')\n    return True\n\n"
                "def handler(x):\n    check_x(x)\n")
        self.assertEqual(findings({"app/h.py": code}, "STB-003"), [])


class JavaScriptStubTests(unittest.TestCase):
    def test_s5_empty_control_is_flagged(self):
        self.assertEqual(len(findings({"src/a.js": "function validateToken(t) {\n}\n"}, "STB-001")), 1)

    def test_s5_always_true_arrow_is_flagged(self):
        code = "const isAllowed = (u) => {\n  return true;\n};\n"
        self.assertEqual(len(findings({"src/a.js": code}, "STB-002")), 1)

    def test_s6_passthrough_auth_middleware_is_flagged(self):
        code = "function requireAuth(req, res, next) {\n  next();\n}\n"
        self.assertEqual(len(findings({"src/m.js": code}, "STB-004")), 1)

    def test_middleware_that_checks_the_request_is_not_flagged(self):
        code = ("function requireAuth(req, res, next) {\n"
                "  if (!req.headers.authorization) return res.status(401).end();\n  next();\n}\n")
        self.assertEqual(findings({"src/m.js": code}, "STB-004"), [])

    def test_passthrough_middleware_without_control_name_is_not_flagged(self):
        code = "function logger(req, res, next) {\n  next();\n}\n"
        self.assertEqual(findings({"src/m.js": code}, "STB-004"), [])


class SqlStubTests(unittest.TestCase):
    def test_s7_plsql_null_body_control_is_flagged(self):
        code = "create or replace procedure validar_x as\nbegin\n  null;\nend validar_x;\n/\n"
        self.assertEqual(len(findings({"sql/validar.sql": code}, "STB-001")), 1)

    def test_plsql_control_with_logic_is_not_flagged(self):
        code = "create or replace procedure validar_x as\nbegin\n  if 1 = 2 then\n    null;\n  end if;\nend;\n/\n"
        self.assertEqual(findings({"sql/validar.sql": code}, "STB-001"), [])


class PolicyTests(unittest.TestCase):
    def test_candidates_are_low_and_do_not_block_approval(self):
        profile = load_profile("default")
        candidate = {"severity": "low", "confidence": "inferential"}
        self.assertFalse(is_blocking(candidate, profile))

    def test_judgment_rules_stay_pending_and_are_not_scanned(self):
        result = scan_rules({"app/a.py": "x = 1\n"})
        status = {r["id"]: r["status"] for r in result["run"]["rules"]}
        self.assertEqual(status["STB-005"], "pending")
        self.assertEqual(status["STB-006"], "pending")
        self.assertEqual([f for f in result["run"]["findings"] if f["rule_id"] in ("STB-005", "STB-006")], [])


if __name__ == "__main__":
    unittest.main()
