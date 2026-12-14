"""H-03 (decisión Q1): fuera_del_diff y regla_cambiada son informativos. No se piden al integrador ni
se exigen en el cierre. Un hallazgo que bloquea (always_block) sigue siendo corregible."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import unittest

from dlc_audit.common import corregibles


def hallazgo(fid: str, bloquea: bool, motivo: str | None, severity: str = "medium") -> dict:
    return {"id": fid, "severity": severity, "confidence": "verified", "rule_id": "X-001",
            "bloqueo": {"bloquea": bloquea, "motivo": motivo}}


class InformativosTests(unittest.TestCase):
    def test_fuera_del_diff_y_regla_cambiada_no_son_corregibles(self):
        findings = [hallazgo("F-fuera", False, "fuera_del_diff"), hallazgo("F-cambio", False, "regla_cambiada"),
                    hallazgo("F-pend", False, "severidad")]
        self.assertEqual([f["id"] for f in corregibles(findings)], ["F-pend"])

    def test_bloqueante_fuera_del_diff_sigue_siendo_corregible(self):
        # always_block: el motivo queda None y bloquea; no puede quedar sin pedirse al integrador (no hay bucle).
        findings = [hallazgo("F-critico", True, None, severity="critical")]
        self.assertEqual([f["id"] for f in corregibles(findings)], ["F-critico"])


if __name__ == "__main__":
    unittest.main()
