"""Controles stub (STB-001 a STB-004, señales deterministas) y STB-005/006 como juicio.

Decisiones: 20261202-deteccion-controles-stub-aceptada.md y 20261202-politica-bloqueo-senales-stub.md.
Los candidatos quedan en severidad low con certeza inferential; no bloquean aprobación.
"""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import tempfile
import unittest
from pathlib import Path

from dlc_audit.common import is_blocking, load_catalog, load_profile
from dlc_audit.escaneo import run_scan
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


class FalsePositiveGuardTests(unittest.TestCase):
    def test_abstract_method_with_empty_body_is_not_a_stub(self):
        code = ("import abc\n\nclass Base(abc.ABC):\n    @abc.abstractmethod\n"
                "    def verify(self, sig):\n        pass\n")
        self.assertEqual(findings({"app/base.py": code}, "STB-001"), [])

    def test_method_of_a_typing_protocol_is_not_a_stub(self):
        code = ("from typing import Protocol\n\nclass Checker(Protocol):\n"
                "    def validate(self, x: int) -> None: ...\n")
        self.assertEqual(findings({"app/proto.py": code}, "STB-001"), [])

    def test_validator_that_raises_on_failure_is_not_always_true(self):
        code = ("def check_bidi(label):\n    if not label:\n        raise ValueError('vacío')\n"
                "    return True\n")
        self.assertEqual(findings({"app/idna.py": code}, "STB-002"), [])

    def test_call_to_a_function_defined_in_another_module_is_not_flagged(self):
        defs = "def check_call(cmd):\n    return 0\n"
        caller = "import subprocess\n\ndef run(cmd):\n    check_call(cmd)\n"
        self.assertEqual(findings({"app/defs.py": defs, "app/caller.py": caller}, "STB-003"), [])


class DuplicateAndNameTests(unittest.TestCase):
    def test_identical_stub_methods_in_one_file_make_one_finding_with_valid_ids(self):
        code = "class A:\n    def validate(self):\n        pass\n\nclass B:\n    def validate(self):\n        pass\n"
        result = scan_rules({"src/a.py": code})
        self.assertEqual(result["errors"], [])  # sin ids duplicados
        hits = [f for f in result["run"]["findings"] if f["rule_id"] == "STB-001"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(len(hits[0]["evidence"]), 2)
        self.assertIn("2 apariciones", hits[0]["description"])

    def test_identical_js_stub_methods_make_one_finding(self):
        code = "class A {\n  validate(x) {\n  }\n}\nclass B {\n  validate(x) {\n  }\n}\n"
        result = scan_rules({"src/b.js": code})
        self.assertEqual(result["errors"], [])
        self.assertEqual(len([f for f in result["run"]["findings"] if f["rule_id"] == "STB-001"]), 1)

    def test_names_that_only_share_letters_with_a_prefix_are_not_controls(self):
        for name in ("author", "authority", "checkpoint", "checksum", "requirements"):
            code = f"def {name}(self):\n    pass\n"
            self.assertEqual(findings({"src/a.py": code}, "STB-001"), [], name)

    def test_snake_and_camel_case_controls_are_still_detected(self):
        self.assertEqual(len(findings({"src/a.py": "def check_token(t):\n    pass\n"}, "STB-001")), 1)
        self.assertEqual(len(findings({"src/a.py": "def authenticate(t):\n    pass\n"}, "STB-001")), 1)
        js = "function validateInput(x) {\n}\n"
        self.assertEqual(len(findings({"src/a.js": js}, "STB-001")), 1)
        self.assertEqual(findings({"src/a.js": "function authorName(x) {\n}\n"}, "STB-001"), [])

    def test_polling_loop_with_while_true_is_not_a_stub(self):
        code = "def check_updates():\n    while True:\n        poll()\n"
        self.assertEqual(findings({"src/a.py": code}, "STB-002"), [])

    def test_constant_if_in_a_control_is_still_flagged(self):
        code = "def check_access(user):\n    if True:\n        return user\n    return None\n"
        self.assertEqual(len(findings({"src/a.py": code}, "STB-002")), 1)

    def test_stb_rules_are_version_1_0_1(self):
        catalog = load_catalog(load_profile("default"))
        for rid in ("STB-001", "STB-002", "STB-003", "STB-004"):
            self.assertEqual(catalog[rid]["version"], "1.0.1", rid)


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


class TestPathExclusionTests(unittest.TestCase):
    CALL_WITHOUT_RESULT = ("def check_closure(x):\n    return {'errors': []}\n\n"
                           "def run(x):\n    check_closure(x)\n")

    def test_discarded_result_in_a_test_file_is_not_flagged(self):
        self.assertEqual(findings({"tests/test_x.py": self.CALL_WITHOUT_RESULT}, "STB-003"), [])

    def test_the_same_code_in_application_code_is_flagged(self):
        self.assertEqual(len(findings({"app/x.py": self.CALL_WITHOUT_RESULT}, "STB-003")), 1)

    def test_empty_control_in_a_js_spec_file_is_not_flagged(self):
        self.assertEqual(findings({"src/auth.spec.js": "function validateToken(t) {\n}\n"}, "STB-001"), [])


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
        self.assertEqual(status["STB-007"], "pending")
        self.assertEqual([f for f in result["run"]["findings"] if f["rule_id"] in ("STB-005", "STB-006")], [])


if __name__ == "__main__":
    unittest.main()
