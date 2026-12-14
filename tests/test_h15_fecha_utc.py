"""H-15: la vigencia de las reglas se evalúa con la fecha UTC, igual que las excepciones y las aprobaciones.
Caso: 23:30 de America/Guayaquil = 04:30 UTC del día siguiente. Una regla con valid_to del día local ya ha vencido."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from dlc_audit.common import load_catalog

AHORA_UTC = dt.datetime(2026, 12, 15, 4, 30, tzinfo=dt.timezone.utc)   # 2026-12-14 23:30 en Guayaquil


class _Fecha(dt.date):
    @classmethod
    def today(cls):   # fecha LOCAL de un equipo en America/Guayaquil
        return dt.date(2026, 12, 14)


class _FechaHora(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return AHORA_UTC.astimezone(tz) if tz else AHORA_UTC.replace(tzinfo=None)


class FechaUtcTests(unittest.TestCase):
    def test_regla_vencida_en_utc_no_se_carga(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "rules").mkdir()
            (root / "rules" / "x.json").write_text(json.dumps({"rules": [
                {"id": "X-001", "valid_from": "2026-01-01", "valid_to": "2026-12-14", "severity": "low"}]}),
                encoding="utf-8")
            fake_dt = SimpleNamespace(date=_Fecha, datetime=_FechaHora, timezone=dt.timezone)
            with mock.patch("dlc_audit.common.dt", fake_dt):
                catalogo = load_catalog({"catalogs": ["x"]}, root)
        self.assertNotIn("X-001", catalogo)


if __name__ == "__main__":
    unittest.main()
