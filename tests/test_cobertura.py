"""Cobertura por dominio: cada regla de rules/*.json aparece en docs/cobertura.md con su dominio y sus pruebas."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import json
import re
import tempfile
import unittest
from pathlib import Path

from dlc_audit.common import ROOT
from dlc_audit.escaneo import run_scan
from dlc_audit.validate import validate_run
from test_javascript import make_repo

DOC = ROOT / "docs" / "cobertura.md"
JUDGMENT_FILES = {
    "sql/a.sql": "select 1 from dual;\n",
    "src/a.py": "x = 1\n",
    "src/a.js": "module.exports = {};\n",
    "skills/x/SKILL.md": "---\nname: x\ndescription: d\n---\n# x\n",
    ".claude/agents/a.md": "---\nname: a\ndescription: d\n---\ntexto\n",
    "package.json": json.dumps({"dependencies": {"react": "18.3.1", "vue": "3.5.0", "@angular/core": "19.0.0",
                                                  "next": "15.0.0", "express": "4.21.0"}}),
    "README.md": "# r\n",
}


def catalog_rules() -> dict[str, dict]:
    rules: dict[str, dict] = {}
    for path in sorted((ROOT / "rules").glob("*.json")):
        for rule in json.loads(path.read_text(encoding="utf-8"))["rules"]:
            rules[rule["id"]] = rule
    return rules


def table_rows() -> dict[str, list[str]]:
    rows: dict[str, list[str]] = {}
    for line in DOC.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        m = re.fullmatch(r"`([A-Z]+-\d{3})`", cells[0]) if cells else None
        if m:
            rows[m.group(1)] = cells
    return rows


class CoberturaTests(unittest.TestCase):
    def test_every_rule_is_in_the_coverage_table_with_its_domain_and_method(self):
        rows = table_rows()
        rules = catalog_rules()
        self.assertEqual(sorted(set(rules) - set(rows)), [], "reglas sin fila en docs/cobertura.md")
        self.assertEqual(sorted(set(rows) - set(rules)), [], "filas de reglas que no existen")
        for rid, rule in rules.items():
            cells = rows[rid]
            self.assertEqual(cells[1], f"`{rule['domain']}`", rid)
            expected = f"`{rule['detector']}`" if rule["method"] == "deterministic" else "juicio"
            self.assertTrue(cells[2].startswith(expected), f"{rid}: {cells[2]!r}")

    def test_every_rule_names_existing_test_files(self):
        for rid, cells in table_rows().items():
            files = re.findall(r"`(test_[a-z0-9_]+\.py)`", cells[3])
            self.assertTrue(files, f"{rid} no declara pruebas")
            for name in files:
                self.assertTrue((ROOT / "tests" / name).is_file(), f"{rid}: {name} no existe")

    def test_judgment_rules_stay_pending_until_the_agent_evaluates_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = run_scan(make_repo(Path(tmp), JUDGMENT_FILES))
        judgment = {rid for rid, r in catalog_rules().items() if r["method"] == "judgment"}
        pending = {r["id"] for r in run["rules"] if r["status"] == "pending"}
        self.assertEqual(sorted(judgment - pending), [])

    def test_sql011_flags_select_star_and_accepts_explicit_columns(self):
        for sql, expected in (("select *\n\tfrom t;\n", True), ("select a\n\t, b\n\tfrom t;\n", False)):
            with tempfile.TemporaryDirectory() as tmp:
                repo = make_repo(Path(tmp), {"sql/a.sql": sql})
                run = run_scan(repo)
                self.assertEqual(validate_run(run, repo)[0], [])
            self.assertEqual("SQL-011" in {f["rule_id"] for f in run["findings"]}, expected, sql)


if __name__ == "__main__":
    unittest.main()
