"""Límite entre limitación e incumplimiento: un stub no se cierra y una limitación exige aprobador y fecha previa."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dlc_audit.closure import check_closure, cross_check
from dlc_audit.gitops import fetch
from dlc_audit.scan import run_scan
from test_hardening import make_remote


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

    def test_security_limitation_is_rejected(self):
        lim = {"kind": "security_control", "approved_by": "el responsable del proyecto", "approved_at": "2026-01-01T09:00:00Z"}
        errs = self.errors({"status": "not_fixed", "note": "n", "limitation": lim})
        self.assertTrue(any("limitación no aceptable" in e for e in errs), errs)

    def test_limitation_requires_approver_and_date(self):
        errs = self.errors({"status": "partial", "note": "n", "limitation": {"kind": "functionality"}})
        self.assertTrue(any("approved_by" in e for e in errs))
        self.assertTrue(any("approved_at" in e for e in errs))

    def test_valid_functionality_limitation_is_accepted(self):
        lim = {"kind": "functionality", "approved_by": "el responsable del proyecto", "approved_at": "2026-01-01T09:00:00Z"}
        errs = self.errors({"status": "not_fixed", "note": "n", "limitation": lim})
        self.assertFalse(any("limitaci" in e for e in errs), errs)

    def test_limitation_not_allowed_on_fixed(self):
        lim = {"kind": "functionality", "approved_by": "el responsable del proyecto", "approved_at": "2026-01-01T09:00:00Z"}
        self.assertTrue(any("no admite" in e for e in self.errors(self.fixed(limitation=lim))))

    def test_limitation_approved_after_round_start_is_rejected(self):
        lim = {"kind": "functionality", "approved_by": "el responsable del proyecto", "approved_at": "2026-12-05T00:00:00Z"}
        cierre = self.closure({"status": "not_fixed", "note": "n", "limitation": lim})
        check = check_closure(self.run_doc, cierre, self.repo)
        new_run = {"started_at": "2026-12-01T10:00:00Z", "findings": []}
        check = cross_check(check, cierre, new_run, self.run_doc)
        self.assertEqual(check["limitations_late"], [self.fid])
        self.assertTrue(any("no antes del inicio" in e for e in check["errors"]))
        lim["approved_at"] = "2026-11-30T23:59:59Z"
        check = cross_check(check_closure(self.run_doc, cierre, self.repo), cierre, new_run, self.run_doc)
        self.assertEqual(check["limitations_late"], [])

    def test_mismo_dia_antes_de_la_hora_de_inicio_es_aceptada(self):
        lim = {"kind": "functionality", "approved_by": "el responsable del proyecto", "approved_at": "2026-12-01T09:59:59Z"}
        cierre = self.closure({"status": "not_fixed", "note": "n", "limitation": lim})
        new_run = {"started_at": "2026-12-01T10:00:00Z", "findings": []}
        check = cross_check(check_closure(self.run_doc, cierre, self.repo), cierre, new_run, self.run_doc)
        self.assertEqual(check["limitations_late"], [])

    def test_mismo_instante_que_el_inicio_es_rechazado(self):
        lim = {"kind": "functionality", "approved_by": "el responsable del proyecto", "approved_at": "2026-12-01T10:00:00Z"}
        cierre = self.closure({"status": "not_fixed", "note": "n", "limitation": lim})
        new_run = {"started_at": "2026-12-01T10:00:00Z", "findings": []}
        check = cross_check(check_closure(self.run_doc, cierre, self.repo), cierre, new_run, self.run_doc)
        self.assertEqual(check["limitations_late"], [self.fid])

    def test_fecha_sin_hora_es_rechazada(self):
        lim = {"kind": "functionality", "approved_by": "el responsable del proyecto", "approved_at": "2026-11-30"}
        errs = self.errors({"status": "not_fixed", "note": "n", "limitation": lim})
        self.assertTrue(any("AAAA-MM-DDThh:mm:ssZ" in e for e in errs), errs)

    def test_hora_sin_zona_utc_es_rechazada(self):
        lim = {"kind": "functionality", "approved_by": "el responsable del proyecto", "approved_at": "2026-11-30T10:00:00"}
        errs = self.errors({"status": "not_fixed", "note": "n", "limitation": lim})
        self.assertTrue(any("approved_at" in e for e in errs), errs)

    def test_started_at_invalido_no_se_salta_en_silencio(self):
        lim = {"kind": "functionality", "approved_by": "el responsable del proyecto", "approved_at": "2026-11-30T10:00:00Z"}
        cierre = self.closure({"status": "not_fixed", "note": "n", "limitation": lim})
        new_run = {"started_at": "2026-12-01", "findings": []}
        check = cross_check(check_closure(self.run_doc, cierre, self.repo), cierre, new_run, self.run_doc)
        self.assertTrue(any("started_at" in e for e in check["errors"]), check["errors"])


if __name__ == "__main__":
    unittest.main()
