"""Catálogos JavaScript, Node y frameworks de front-end: detectores y aplicabilidad.

Los repositorios son ficticios; ningún secreto es real.
"""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import json
import tempfile
import unittest
from pathlib import Path

from dlc_audit.common import ROOT, load_catalog, load_profile
from dlc_audit.requisitos import load_requirements
from dlc_audit.escaneo import run_scan
from dlc_audit.validate import validate_run

PKG_PINNED = json.dumps({"dependencies": {"left-pad": "1.3.0"}}, indent=2)
PKG_RANGE = json.dumps({"dependencies": {"left-pad": "^1.3.0"}}, indent=2)
PKG_EXPRESS = json.dumps({"dependencies": {"express": "4.21.0"}}, indent=2)


def make_repo(base: Path, files: dict[str, str]) -> Path:
    root = base / "objetivo"
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


class JsDetectorTests(unittest.TestCase):
    def scan(self, files: dict[str, str]) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp), files)
            run = run_scan(repo)
            errors, _ = validate_run(run, repo)
            self.assertEqual(errors, [])  # cada extracto literal existe en el archivo
            return run

    def status(self, run: dict, rid: str) -> str:
        return next(r["status"] for r in run["rules"] if r["id"] == rid)

    def ids(self, run: dict) -> set[str]:
        return {f["rule_id"] for f in run["findings"]}

    # JSS-001
    def test_jss001_flags_eval_on_a_string(self):
        run = self.scan({"src/app.js": "const v = eval(req.query.expr);\n"})
        self.assertIn("JSS-001", self.ids(run))

    def test_jss001_ignores_method_names_that_only_contain_eval(self):
        run = self.scan({"src/app.js": "const r = await page.evaluate(() => 1);\n"})
        self.assertNotIn("JSS-001", self.ids(run))

    def test_jss001_flags_new_function_and_string_timers(self):
        for code in ("const f = new Function('a', body);\n", "setTimeout('refresh()', 500);\n"):
            run = self.scan({"src/app.js": code})
            self.assertIn("JSS-001", self.ids(run), code)

    def test_jss001_ignores_callbacks_and_commented_lines(self):
        run = self.scan({"src/app.js": "setTimeout(() => refresh(), 500);\n// eval(x) fue retirado\n"})
        self.assertNotIn("JSS-001", self.ids(run))

    # JSS-002
    def test_jss002_flags_exec_with_a_variable_command(self):
        run = self.scan({"src/tools.js": "const { exec } = require('child_process');\nexec(cmd, cb);\n"})
        self.assertIn("JSS-002", self.ids(run))

    def test_jss002_ignores_exec_with_a_literal_command(self):
        run = self.scan({"src/tools.js": "const { execFile } = require('child_process');\nexecFile('node', ['-v']);\n"})
        self.assertNotIn("JSS-002", self.ids(run))

    def test_jss002_flags_shell_true_and_template_commands(self):
        for code in ("spawn(cmd, args, { shell: true });\n", "execSync(`ls ${dir}`);\n"):
            run = self.scan({"src/tools.js": "const cp = require('child_process');\n" + code})
            self.assertIn("JSS-002", self.ids(run), code)

    def test_jss002_ignores_files_without_child_process(self):
        run = self.scan({"src/db.js": "pool.exec(query, cb);\n"})
        self.assertNotIn("JSS-002", self.ids(run))

    # JSS-003
    def test_jss003_flags_ranges_and_missing_lockfile(self):
        run = self.scan({"package.json": PKG_RANGE, "src/index.js": "module.exports = {};\n"})
        finding = next(f for f in run["findings"] if f["rule_id"] == "JSS-003")
        kinds = {e["type"] for e in finding["evidence"]}
        self.assertEqual(kinds, {"file", "absence"})

    def test_jss003_accepts_exact_versions_with_a_lockfile(self):
        run = self.scan({"package.json": PKG_PINNED, "package-lock.json": "{}\n",
                         "src/index.js": "module.exports = {};\n"})
        self.assertNotIn("JSS-003", self.ids(run))

    def test_jss003_accepts_exact_versions_but_flags_loose_specs(self):
        for spec in ("~1.3.0", "latest", "*"):
            pkg = json.dumps({"dependencies": {"left-pad": spec}})
            run = self.scan({"package.json": pkg, "package-lock.json": "{}\n", "src/index.js": "module.exports = {};\n"})
            self.assertIn("JSS-003", self.ids(run), spec)

    def test_jss003_is_low_severity_in_version_1_1_0(self):
        rule = load_catalog(load_profile("default"))["JSS-003"]
        self.assertEqual((rule["severity"], rule["version"]), ("low", "1.1.0"))
        run = self.scan({"package.json": PKG_RANGE, "src/index.js": "module.exports = {};\n"})
        finding = next(f for f in run["findings"] if f["rule_id"] == "JSS-003")
        self.assertEqual((finding["severity"], finding["rule_version"]), ("low", "1.1.0"))

    # JSS-004
    def test_jss004_flags_math_random_for_tokens(self):
        run = self.scan({"src/session.js": "const token = Math.random().toString(36);\n"})
        self.assertIn("JSS-004", self.ids(run))

    def test_jss004_ignores_math_random_for_layout(self):
        run = self.scan({"src/anim.js": "const delay = Math.random() * 100;\n"})
        self.assertNotIn("JSS-004", self.ids(run))

    # JSS-005
    def test_jss005_flags_secret_with_public_prefix_and_redacts_the_value(self):
        env = "NEXT_PUBLIC_PAYMENT_API_SECRET=ejemplo-ficticio-123\n"
        run = self.scan({".env.local": env, "src/index.js": "module.exports = {};\n"})
        finding = next(f for f in run["findings"] if f["rule_id"] == "JSS-005")
        self.assertNotIn("ejemplo-ficticio-123", json.dumps(finding, ensure_ascii=False))
        self.assertIn("[REDACTED]", finding["evidence"][0]["excerpt"])

    def test_jss005_ignores_public_urls(self):
        run = self.scan({".env.local": "NEXT_PUBLIC_SITE_URL=https://ejemplo.invalid\n",
                         "src/index.js": "module.exports = {};\n"})
        self.assertNotIn("JSS-005", self.ids(run))

    def test_jss004_flags_math_random_for_sessions_and_ignores_crypto(self):
        run = self.scan({"src/s.js": "const sessionId = Math.random();\n"})
        self.assertIn("JSS-004", self.ids(run))
        run = self.scan({"src/s.js": "const token = crypto.randomUUID();\n"})
        self.assertNotIn("JSS-004", self.ids(run))

    def test_jss005_flags_vite_prefix_in_source_and_ignores_private_names(self):
        run = self.scan({"src/c.js": "const k = import.meta.env.VITE_API_KEY;\n"})
        self.assertIn("JSS-005", self.ids(run))
        run = self.scan({".env": "API_SECRET=ejemplo-ficticio\n", "src/index.js": "module.exports = {};\n"})
        self.assertNotIn("JSS-005", self.ids(run))

    # TRN-006 aplica también a JavaScript
    def test_trn006_flags_javascript_without_tests(self):
        run = self.scan({"src/index.js": "module.exports = {};\n"})
        self.assertIn("TRN-006", self.ids(run))

    def test_trn006_accepts_javascript_tests(self):
        run = self.scan({"src/index.js": "module.exports = {};\n",
                         "src/index.test.js": "test('x', () => {});\n"})
        self.assertNotIn("TRN-006", self.ids(run))

    # JSS-006 (juicio) queda pendiente
    def test_jss006_is_pending_judgment(self):
        run = self.scan({"src/index.js": "module.exports = {};\n"})
        self.assertEqual(self.status(run, "JSS-006"), "pending")

    # NOD-003
    def test_nod003_flags_wildcard_origin_with_credentials(self):
        code = "app.use(cors({ origin: '*', credentials: true }));\n"
        run = self.scan({"package.json": PKG_EXPRESS, "package-lock.json": "{}\n",
                         "server/app.js": "const express = require('express');\n" + code})
        self.assertIn("NOD-003", self.ids(run))

    def test_nod003_ignores_explicit_origin_list(self):
        code = "app.use(cors({ origin: ['https://app.ejemplo.invalid'], credentials: true }));\n"
        run = self.scan({"package.json": PKG_EXPRESS, "package-lock.json": "{}\n",
                         "server/app.js": "const express = require('express');\n" + code})
        self.assertNotIn("NOD-003", self.ids(run))

    def test_nod003_flags_reflected_origin_true_with_credentials(self):
        code = "app.use(cors({ origin: true, credentials: true }));\n"
        run = self.scan({"package.json": PKG_EXPRESS, "package-lock.json": "{}\n",
                         "server/app.js": "const express = require('express');\n" + code})
        self.assertIn("NOD-003", self.ids(run))

    def test_nod003_ignores_wildcard_without_credentials(self):
        code = "app.use(cors({ origin: '*' }));\n"
        run = self.scan({"package.json": PKG_EXPRESS, "package-lock.json": "{}\n",
                         "server/app.js": "const express = require('express');\n" + code})
        self.assertNotIn("NOD-003", self.ids(run))

    def test_node_rules_are_not_applicable_without_a_node_server(self):
        run = self.scan({"package.json": PKG_PINNED, "package-lock.json": "{}\n", "src/index.js": "module.exports = {};\n"})
        self.assertEqual(self.status(run, "NOD-003"), "not_applicable")

    # REA-001
    def test_rea001_flags_dangerously_set_inner_html_without_sanitizer(self):
        code = "export const C = ({ html }) => <div dangerouslySetInnerHTML={{ __html: html }} />;\n"
        run = self.scan({"package.json": json.dumps({"dependencies": {"react": "18.3.1"}}),
                         "package-lock.json": "{}\n", "src/C.jsx": code})
        self.assertIn("REA-001", self.ids(run))

    def test_rea001_passes_when_the_file_sanitizes(self):
        code = ("import DOMPurify from 'dompurify';\n"
                "export const C = ({ html }) => <div dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(html) }} />;\n")
        run = self.scan({"package.json": json.dumps({"dependencies": {"react": "18.3.1"}}),
                         "package-lock.json": "{}\n", "src/C.jsx": code})
        self.assertNotIn("REA-001", self.ids(run))

    def test_rea001_ignores_react_files_without_the_prop(self):
        code = "export const C = ({ text }) => <div>{{text}}</div>;\n"
        run = self.scan({"package.json": json.dumps({"dependencies": {"react": "18.3.1"}}),
                         "package-lock.json": "{}\n", "src/C.jsx": code})
        self.assertNotIn("REA-001", self.ids(run))

    # VUE-001
    def test_vue001_flags_v_html(self):
        page = "<template>\n  <p v-html=\"comentario\"></p>\n</template>\n"
        run = self.scan({"package.json": json.dumps({"dependencies": {"vue": "3.5.0"}}),
                         "package-lock.json": "{}\n", "src/Card.vue": page})
        self.assertIn("VUE-001", self.ids(run))

    def test_vue001_ignores_text_interpolation(self):
        page = "<template>\n  <p>{{{{ comentario }}}}</p>\n</template>\n"
        run = self.scan({"package.json": json.dumps({"dependencies": {"vue": "3.5.0"}}),
                         "package-lock.json": "{}\n", "src/Card.vue": page})
        self.assertNotIn("VUE-001", self.ids(run))

    def test_vue001_passes_when_the_file_sanitizes(self):
        page = ("<template>\n  <p v-html=\"limpio\"></p>\n</template>\n"
                "<script>\nimport DOMPurify from 'dompurify';\n</script>\n")
        run = self.scan({"package.json": json.dumps({"dependencies": {"vue": "3.5.0"}}),
                         "package-lock.json": "{}\n", "src/Card.vue": page})
        self.assertNotIn("VUE-001", self.ids(run))

    # NG-001
    def test_ng001_flags_bypass_security_trust(self):
        code = ("export class Svc {\n"
                "\tconstructor(private s: DomSanitizer) {}\n"
                "\tbad(v: string) { return this.s.bypassSecurityTrustHtml(v); }\n"
                "}\n")
        run = self.scan({"package.json": json.dumps({"dependencies": {"@angular/core": "19.0.0"}}),
                         "package-lock.json": "{}\n", "src/svc.ts": code})
        self.assertIn("NG-001", self.ids(run))

    def test_ng001_flags_other_bypass_variants(self):
        code = "const u = this.s.bypassSecurityTrustResourceUrl(link);\n"
        run = self.scan({"package.json": json.dumps({"dependencies": {"@angular/core": "19.0.0"}}),
                         "package-lock.json": "{}\n", "src/svc.ts": code})
        self.assertIn("NG-001", self.ids(run))

    def test_ng001_ignores_code_without_bypass_and_commented_calls(self):
        code = "// bypassSecurityTrustHtml(v) se eliminó\nexport const x = 1;\n"
        run = self.scan({"package.json": json.dumps({"dependencies": {"@angular/core": "19.0.0"}}),
                         "package-lock.json": "{}\n", "src/svc.ts": code})
        self.assertNotIn("NG-001", self.ids(run))

    # Aplicabilidad por framework
    def test_framework_rules_are_not_applicable_without_their_framework(self):
        run = self.scan({"package.json": PKG_PINNED, "package-lock.json": "{}\n",
                         "src/index.js": "module.exports = {};\n"})
        self.assertEqual(self.status(run, "REA-001"), "not_applicable")
        self.assertEqual(self.status(run, "VUE-001"), "not_applicable")
        self.assertEqual(self.status(run, "NG-001"), "not_applicable")
        self.assertEqual(self.status(run, "NXT-001"), "not_applicable")
        self.assertEqual(self.status(run, "NOD-001"), "not_applicable")

    def test_react_judgment_rule_is_pending_when_react_is_present(self):
        run = self.scan({"package.json": json.dumps({"dependencies": {"react": "18.3.1"}}),
                         "package-lock.json": "{}\n", "src/App.jsx": "export default () => null;\n"})
        self.assertEqual(self.status(run, "REA-002"), "pending")

    def test_coverage_reports_frameworks_detected_from_package_json(self):
        run = self.scan({"package.json": json.dumps({"dependencies": {"next": "15.0.0", "react": "19.0.0"}}),
                         "package-lock.json": "{}\n", "app/page.tsx": "export default () => null;\n"})
        self.assertIn("nextjs", run["coverage"]["files_by_domain"])
        self.assertIn("react", run["coverage"]["files_by_domain"])


class JsCatalogTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile("default")
        self.catalog = load_catalog(self.profile)
        self.reqs = load_requirements()

    def test_new_catalogs_are_enabled_in_the_default_profile(self):
        for name in ("javascript", "node", "frontend"):
            self.assertIn(name, self.profile["catalogs"])
            self.assertTrue((ROOT / "rules" / f"{name}.json").is_file())

    def test_expected_rules_exist_with_their_method(self):
        expected = {
            "JSS-001": "deterministic", "JSS-002": "deterministic", "JSS-003": "deterministic",
            "JSS-004": "deterministic", "JSS-005": "deterministic", "JSS-006": "judgment",
            "NOD-001": "judgment", "NOD-002": "judgment", "NOD-003": "deterministic",
            "REA-001": "deterministic", "REA-002": "judgment", "VUE-001": "deterministic",
            "NG-001": "deterministic", "NXT-001": "judgment",
        }
        for rid, method in expected.items():
            self.assertIn(rid, self.catalog)
            self.assertEqual(self.catalog[rid]["method"], method, rid)

    def test_every_deterministic_rule_has_a_detector(self):
        from dlc_audit.scan import DETECTORS
        for rule in self.catalog.values():
            if rule["method"] == "deterministic":
                self.assertIn(rule["detector"], DETECTORS, rule["id"])

    def test_verified_requirements_are_linked_and_exist(self):
        for rid in ("JSS-001", "JSS-002", "JSS-003", "JSS-004", "JSS-005", "NOD-001", "NOD-002", "NOD-003",
                    "REA-001", "VUE-001", "NG-001"):
            rule = self.catalog[rid]
            self.assertTrue(rule["source_verified"], rid)
            self.assertTrue(rule.get("requirements"), rid)
            for req in rule["requirements"]:
                self.assertIn(req, self.reqs, rid)
                self.assertTrue(self.reqs[req]["verified"], f"{rid} cita {req}, no verificado")

    def test_unverified_rules_do_not_claim_an_official_source(self):
        for rid in ("JSS-006", "REA-002", "NXT-001"):
            rule = self.catalog[rid]
            self.assertFalse(rule["source_verified"], rid)
            self.assertNotIn("docs/cumplimiento", rule["source"], rid)

    def test_readme_counts_the_new_rules(self):
        total = sum(len(json.loads((ROOT / "rules" / f"{n}.json").read_text(encoding="utf-8"))["rules"])
                    for n in ("transversal", "skills-agentes", "sql-plsql", "python", "javascript", "node", "frontend"))
        self.assertEqual(total, len(self.catalog))
        self.assertIn(f"({total} reglas)", (ROOT / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
