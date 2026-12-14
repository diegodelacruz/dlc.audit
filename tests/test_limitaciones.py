"""Límite entre limitación e incumplimiento: un stub no se cierra y una limitación exige aprobador y fecha previa."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import tempfile
import unittest
from pathlib import Path

from dlc_audit.bloqueo import decisiones_validas
from dlc_audit.closure import check_closure
from dlc_audit.gitops import fetch
from dlc_audit.escaneo import run_scan
from test_hardening import make_remote


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()


class LimitacionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        _, remote = make_remote(self.base)
        info = fetch(str(remote), self.base / "work", "main")
        self.repo = Path(info["path"])
        self.run_doc = run_scan(self.repo, ref="main")
        self.fid = self.run_doc["findings"][0]["id"]

    def closure(self, item):
        findings = [{"id": f["id"], "status": "not_fixed", "note": "pendiente"} for f in self.run_doc["findings"]]
        findings[0] = {"id": self.fid, **item}
        return {"run_id": self.run_doc["run_id"], "base_revision": self.run_doc["target"]["revision"],
                "head_revision": self.run_doc["target"]["revision"], "branch": "main", "findings": findings}

    def errors(self, item):
        return check_closure(self.run_doc, self.closure(item), self.repo)["errors"]

    def fixed(self, **extra):
        head = self.run_doc["target"]["revision"]
        return {"status": "fixed", "commits": [head], "files": ["x"], "verification": "v", **extra}

    def test_stub_control_cannot_be_marked_fixed(self):
        for state in ("stub", "absent"):
            errs = self.errors(self.fixed(control_state=state))
            self.assertTrue(any(self.fid in e and state in e for e in errs), errs)

    def test_implemented_control_is_accepted(self):
        errs = self.errors(self.fixed(control_state="implemented"))
        self.assertFalse(any("control" in e for e in errs), errs)

    def test_invalid_control_state_is_rejected(self):
        self.assertTrue(any("control_state inválido" in e for e in self.errors(self.fixed(control_state="x"))))

    def warnings(self, item):
        return check_closure(self.run_doc, self.closure(item), self.repo)["warnings"]

    # P8 (decisión 20261210-memoria-del-ciclo-y-aprobaciones): la limitación del cierre es una propuesta del
    # integrador. No produce errores; se avisa, y solo cuenta la aprobación registrada por el auditor con decide.
    def test_security_limitation_proposal_is_warned_and_not_accepted(self):
        lim = {"kind": "security_control", "approved_by": "el responsable del proyecto", "approved_at": "2026-01-01T09:00:00Z"}
        item = {"status": "not_fixed", "note": "n", "limitation": lim}
        self.assertFalse([e for e in self.errors(item) if "limitaci" in e])
        self.assertTrue(any("no aceptable" in w for w in self.warnings(item)))

    def test_limitation_proposal_without_approval_asks_for_decide(self):
        item = {"status": "partial", "note": "n", "limitation": {"kind": "functionality"}}
        self.assertFalse([e for e in self.errors(item) if "limitaci" in e])
        self.assertTrue(any("decide" in w for w in self.warnings(item)))

    def test_integrator_approval_is_only_a_proposal(self):
        lim = {"kind": "functionality", "approved_by": "el responsable del proyecto", "approved_at": "2026-01-01T09:00:00Z"}
        item = {"status": "not_fixed", "note": "n", "limitation": lim}
        self.assertFalse([e for e in self.errors(item) if "limitaci" in e])
        self.assertTrue(any("propuesta" in w for w in self.warnings(item)))

    def test_limitation_on_fixed_is_warned(self):
        lim = {"kind": "functionality"}
        self.assertTrue(any("solo tiene sentido" in w for w in self.warnings(self.fixed(limitation=lim))))

    # Las garantías de fecha de 20261202-fecha-aprobacion-limitacion siguen vigentes sobre las decisiones que
    # registra el auditor: instante UTC con hora y estrictamente anterior al inicio de la ronda.
    def valid(self, at, start="2026-12-01T10:00:00Z", by="el responsable del proyecto"):
        d = {"huella": self.fid, "tipo": "limitacion", "approved_by": by, "approved_at": at}
        return list(decisiones_validas([d], start))

    def test_decision_approved_before_round_start_is_valid(self):
        self.assertEqual(self.valid("2026-11-30T23:59:59Z"), [self.fid])
        self.assertEqual(self.valid("2026-12-01T09:59:59Z"), [self.fid])

    def test_decision_at_or_after_round_start_is_ignored(self):
        self.assertEqual(self.valid("2026-12-01T10:00:00Z"), [])
        self.assertEqual(self.valid("2026-12-05T00:00:00Z"), [])

    def test_decision_without_time_or_utc_zone_is_ignored(self):
        self.assertEqual(self.valid("2026-11-30"), [])
        self.assertEqual(self.valid("2026-11-30T10:00:00"), [])

    def test_decision_without_approver_is_ignored(self):
        self.assertEqual(self.valid("2026-11-30T10:00:00Z", by=" "), [])

    def test_invalid_started_at_applies_no_decision(self):
        self.assertEqual(self.valid("2026-11-30T10:00:00Z", start="2026-12-01"), [])


if __name__ == "__main__":
    unittest.main()
