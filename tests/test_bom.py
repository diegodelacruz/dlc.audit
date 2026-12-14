"""BOM UTF-8 (EF BB BF) en archivos del repositorio auditado (defecto D1 de la prueba manual en Windows): el texto que
analizan scan, la exportación y validate es el mismo con o sin BOM, y ningún extracto contiene U+FEFF."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import aislamiento
aislamiento.comprobar()

from dlc_audit.common import load_json  # noqa: E402
from dlc_audit.escaneo import run_scan  # noqa: E402
from dlc_audit.validate import validate_run  # noqa: E402

BOM = b"\xef\xbb\xbf"
CODIGO = b"def run(x):\n    return eval(x)\n"
PACKAGE = b'{"name": "demo", "version": "1.0.0", "dependencies": {"react": "18.0.0"}}\n'
GIT = ["git", "-c", "user.name=u", "-c", "user.email=u@example.invalid"]


def repo(path: Path, archivos: dict[str, bytes]) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "-C", str(path), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(path), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    for rel, data in archivos.items():
        (path / rel).write_bytes(data)
    subprocess.run(["git", "-C", str(path), "add", "-A"], check=True)
    subprocess.run([*GIT, "-C", str(path), "commit", "-q", "-m", "base"], check=True)
    return path


class BomTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_py_con_bom_produce_los_mismos_hallazgos_que_sin_bom(self):
        con = run_scan(repo(self.tmp / "con_bom", {"app.py": BOM + CODIGO}), "default", ref="main")
        sin = run_scan(repo(self.tmp / "sin_bom", {"app.py": CODIGO}), "default", ref="main")
        self.assertEqual(sorted(f["id"] for f in con["findings"]), sorted(f["id"] for f in sin["findings"]))
        self.assertTrue(any(f["rule_id"] == "PYT-007" for f in con["findings"]), "PYT-007 debe aparecer con BOM")
        self.assertFalse([x for x in con["limitations"] if "sintaxis" in x], con["limitations"])

    def test_ningun_extracto_contiene_el_bom(self):
        run = run_scan(repo(self.tmp / "r", {"app.py": BOM + CODIGO}), "default", ref="main")
        for f in run["findings"]:
            for ev in f["evidence"]:
                self.assertNotIn("﻿", ev.get("excerpt", ""))

    def test_json_con_bom_se_analiza_igual(self):
        con = run_scan(repo(self.tmp / "con_bom", {"package.json": BOM + PACKAGE}), "default", ref="main")
        sin = run_scan(repo(self.tmp / "sin_bom", {"package.json": PACKAGE}), "default", ref="main")
        self.assertEqual(con["coverage"]["files_by_domain"], sin["coverage"]["files_by_domain"])
        self.assertEqual(sorted(f["id"] for f in con["findings"]), sorted(f["id"] for f in sin["findings"]))

    def test_validate_acepta_la_evidencia_de_un_archivo_con_bom(self):
        run = run_scan(repo(self.tmp / "r", {"app.py": BOM + CODIGO}), "default", ref="main")
        errores, _ = validate_run(run, final=False)
        self.assertFalse([e for e in errores if "extracto" in e or "no coincide" in e], errores)

    def test_load_json_acepta_bom(self):
        archivo = self.tmp / "cierre.json"
        archivo.write_bytes(BOM + json.dumps({"a": 1}).encode("utf-8"))
        self.assertEqual(load_json(archivo), {"a": 1})


if __name__ == "__main__":
    unittest.main()
