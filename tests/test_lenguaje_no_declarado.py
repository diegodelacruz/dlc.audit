"""TRN-011: lenguaje de programación usado que ni el README ni un manifiesto declaran (repositorios ficticios)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dlc_audit.common import load_catalog, load_profile
from dlc_audit.scan import DETECTORS, run_scan
from dlc_audit.validate import validate_run

README_LARGO = ("# Proyecto ficticio\n\nRepositorio inventado para pruebas del auditor. Describe su propósito, "
                "cómo se instala y cómo se usa, con texto suficiente para no ser un README mínimo. "
                "No contiene datos reales ni credenciales de ningún tipo.\n")


def make_repo(base: Path, files: dict[str, str]) -> Path:
    root = base / "objetivo"
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


class CatalogTests(unittest.TestCase):
    def test_rule_is_deterministic_low_and_has_a_detector(self):
        rule = load_catalog(load_profile("default"))["TRN-011"]
        self.assertEqual(rule["method"], "deterministic")
        self.assertEqual(rule["severity"], "low")
        self.assertEqual(rule["applies_to"], ["*"])
        self.assertIn(rule["detector"], DETECTORS)


class UndeclaredLanguageTests(unittest.TestCase):
    def scan(self, files: dict[str, str]) -> list[dict]:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp), files)
            run = run_scan(repo)
            errors, _ = validate_run(run, repo)
            self.assertEqual(errors, [])  # la evidencia es verificable en el archivo
            return [f for f in run["findings"] if f["rule_id"] == "TRN-011"]

    def test_without_readme_or_manifest_is_verified(self):
        found = self.scan({"src/calculo.py": "def total(a, b):\n    return a + b\n"})
        self.assertEqual(len(found), 1)
        f = found[0]
        self.assertEqual(f["confidence"], "verified")
        self.assertIn("Python", f["description"])
        self.assertEqual(f["evidence"][0]["path"], "src/calculo.py")
        self.assertEqual(f["evidence"][1]["type"], "absence")

    def test_readme_without_the_language_is_inferential(self):
        found = self.scan({"README.md": README_LARGO, "sql/consulta.sql": "select 1\n\tfrom dual;\n"})
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["confidence"], "inferential")
        self.assertIn("SQL", found[0]["description"])

    def test_readme_that_names_the_language_declares_it(self):
        found = self.scan({"README.md": README_LARGO + "\nEscrito en Python 3.11.\n",
                           "src/calculo.py": "def total(a, b):\n    return a + b\n"})
        self.assertEqual(found, [])

    def test_manifest_declares_the_language(self):
        found = self.scan({"README.md": README_LARGO, "pyproject.toml": "[project]\nname = \"ficticio\"\n",
                           "src/calculo.py": "def total(a, b):\n    return a + b\n"})
        self.assertEqual(found, [])

    def test_typescript_declared_as_a_package_dependency(self):
        found = self.scan({"README.md": README_LARGO,
                           "package.json": '{\n  "devDependencies": {\n    "typescript": "5.4.0"\n  }\n}\n',
                           "src/app.ts": "export const total = (a: number, b: number) => a + b;\n"})
        self.assertEqual(found, [])

    def test_one_finding_per_undeclared_language(self):
        found = self.scan({"README.md": README_LARGO, "src/calculo.py": "x = 1\n", "scripts/run.sh": "echo hola\n"})
        self.assertEqual(sorted(f["description"].split(" en ")[0] for f in found),
                         ["Lenguaje no declarado: el repositorio usa Python", "Lenguaje no declarado: el repositorio usa Shell"])

    def test_evidence_skips_lines_that_look_like_credentials(self):
        valor = "valorInventado" + "123"
        found = self.scan({"src/config.py": f'password = "{valor}"\nTIEMPO = 30\n'})
        self.assertEqual(len(found), 1)
        ev = found[0]["evidence"][0]
        self.assertEqual(ev["line_start"], 2)
        self.assertNotIn(valor, ev["excerpt"])

    def test_repository_without_code_has_no_finding(self):
        self.assertEqual(self.scan({"README.md": README_LARGO, "docs/guia.md": "Guía.\n"}), [])


if __name__ == "__main__":
    unittest.main()
