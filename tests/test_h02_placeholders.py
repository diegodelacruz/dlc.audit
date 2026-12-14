"""H-02 y P6: los placeholders de secretos solo aplican a valores EXACTOS o a marcadores que ocupan el valor
completo. Prefijos abiertos (test*, example*, dummy*, your*) no suprimen credenciales reales.
Valores inventados: ninguna credencial real (regla 1 de AGENTS.md)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import tempfile
import unittest
from pathlib import Path

from dlc_audit.escaneo import run_scan


def detecta(valor: str) -> bool:
    """True si TRN-001 reporta una credencial asignada con ese valor."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        (repo / "conf.py").write_text(f'password = "{valor}"\n', encoding="utf-8")
        run = run_scan(repo)
        return any(f["rule_id"] == "TRN-001" for f in run["findings"])


class PlaceholderTests(unittest.TestCase):
    def test_prefijos_abiertos_no_suprimen_credenciales(self):
        for valor in ("testSecret2026!", "example-prod-9f8e7d6c5b", "dummy_pass_123", "your-api-key-9f8e",
                      "${DB_PASS}abc123", "<token>real9f8e"):
            with self.subTest(valor=valor):
                self.assertTrue(detecta(valor))

    def test_placeholders_exactos_de_valor_completo_no_se_detectan(self):
        for valor in ("changeme", "xxxxxxxx", "${DB_PASS}", "{{ DB_PASS }}", "<password_ref>"):
            with self.subTest(valor=valor):
                self.assertFalse(detecta(valor))


if __name__ == "__main__":
    unittest.main()
