"""Resolución temporal con microsegundos (UTC): una decisión aprobada justo antes de iniciar la ronda se aplica.
Decisión 20261214-resolucion-temporal-microsegundos.md."""
from __future__ import annotations

import unittest

from tests import aislamiento
aislamiento.comprobar()

import dlc_audit.bloqueo as bloqueo  # noqa: E402
from dlc_audit.common import utc_now_us  # noqa: E402


class ResolucionTemporalTests(unittest.TestCase):
    def test_decision_del_mismo_segundo_que_la_ronda_se_aplica_si_es_anterior(self):
        decision = {"huella": "SQL-002-aaaaaaaaaa", "tipo": "falso_positivo", "approved_by": "Diego",
                    "approved_at": "2026-12-14T16:50:21.200000Z"}
        validas = bloqueo.decisiones_validas([decision], "2026-12-14T16:50:21.800000Z", "r2")
        self.assertIn("SQL-002-aaaaaaaaaa", validas)

    def test_decision_posterior_al_inicio_no_se_aplica(self):
        decision = {"huella": "SQL-002-aaaaaaaaaa", "tipo": "falso_positivo", "approved_by": "Diego",
                    "approved_at": "2026-12-14T16:50:21.900000Z"}
        validas = bloqueo.decisiones_validas([decision], "2026-12-14T16:50:21.800000Z", "r2")
        self.assertNotIn("SQL-002-aaaaaaaaaa", validas)

    def test_formato_antiguo_sin_microsegundos_sigue_valido(self):
        decision = {"huella": "X-1", "tipo": "falso_positivo", "approved_by": "Diego",
                    "approved_at": "2026-12-14T16:50:20Z"}
        self.assertIn("X-1", bloqueo.decisiones_validas([decision], "2026-12-14T16:50:21Z", "r"))

    def test_utc_now_us_tiene_microsegundos_y_zona_utc(self):
        ahora = utc_now_us()
        self.assertRegex(ahora, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$")


if __name__ == "__main__":
    unittest.main()
