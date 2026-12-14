"""UTF-16 y UTF-32 (con BOM) no se decodifican: se registran como limitación y no producen hallazgos ni exportación.
Decisión 20261214-codificaciones-no-soportadas.md."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import aislamiento
aislamiento.comprobar()

from dlc_audit.escaneo import run_scan  # noqa: E402

SQL = "select * from clientes\nwhere 1 = 1;\n"
GIT = ["git", "-c", "user.name=u", "-c", "user.email=u@example.invalid"]
CODIFICACIONES = {
    "utf16_le": b"\xff\xfe" + SQL.encode("utf-16-le"),
    "utf16_be": b"\xfe\xff" + SQL.encode("utf-16-be"),
    "utf32_le": b"\xff\xfe\x00\x00" + SQL.encode("utf-32-le"),
    "utf32_be": b"\x00\x00\xfe\xff" + SQL.encode("utf-32-be"),
}


def repo(path: Path, archivos: dict[str, bytes]) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "-C", str(path), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(path), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    for rel, data in archivos.items():
        (path / rel).write_bytes(data)
    subprocess.run(["git", "-C", str(path), "add", "-A"], check=True)
    subprocess.run([*GIT, "-C", str(path), "commit", "-q", "-m", "base"], check=True)
    return path


class CodificacionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_utf16_y_utf32_producen_limitacion_y_ningun_hallazgo(self):
        for nombre, raw in CODIFICACIONES.items():
            with self.subTest(codificacion=nombre):
                run = run_scan(repo(self.tmp / nombre, {"consulta.sql": raw}), "default", ref="main")
                self.assertIn("consulta.sql: codificación UTF-16/UTF-32 no soportada; no se analizó.", run["limitations"])
                self.assertEqual([f for f in run["findings"] if f["evidence"][0]["path"] == "consulta.sql"], [])

    def test_no_entran_en_la_exportacion(self):
        run = run_scan(repo(self.tmp / "r", {"consulta.sql": CODIFICACIONES["utf16_le"], "app.py": b"x = 1\n"}),
                       "default", ref="main")
        carpeta = Path(run["exportacion"]["carpeta"])
        self.assertEqual(sorted(p.name for p in carpeta.iterdir()), ["app.py"])

    def test_utf8_con_bom_se_analiza_normalmente(self):
        con = run_scan(repo(self.tmp / "con_bom", {"consulta.sql": b"\xef\xbb\xbf" + SQL.encode("utf-8")}), "default", ref="main")
        sin = run_scan(repo(self.tmp / "sin_bom", {"consulta.sql": SQL.encode("utf-8")}), "default", ref="main")
        self.assertEqual(sorted(f["id"] for f in con["findings"]), sorted(f["id"] for f in sin["findings"]))
        self.assertTrue(any(f["rule_id"].startswith("SQL-") for f in con["findings"]))
        self.assertFalse([x for x in con["limitations"] if "codificación" in x])


if __name__ == "__main__":
    unittest.main()
