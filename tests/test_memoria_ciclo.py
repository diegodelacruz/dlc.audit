"""P4 y P8: memoria del ciclo (decisiones.json) y aprobaciones registradas por el auditor
(decisión 20261210-memoria-del-ciclo-y-aprobaciones)."""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dlc_audit import memoria
from dlc_audit.__main__ import main
from dlc_audit.bloqueo import asignar_bloqueo
from dlc_audit.closure import check_closure
from dlc_audit.common import finding_id, load_json, load_profile, save_json, verdict
from dlc_audit.gitops import fetch
from apoyo_ciclo import commit, git, hallazgo, remoto_con_rama, run_sintetico


def cli(*args: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), mock.patch("dlc_audit.__main__.auditor_errors", return_value=[], create=True):
        code = main(list(args))
    return code, buf.getvalue()


class DecisionesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.profile = load_profile("default")
        ev = [{"type": "file", "path": "a.py", "line_start": 4, "line_end": 4, "excerpt": "except:"}]
        self.fid = finding_id("PYT-002", ev)
        self.baseline = run_sintetico([hallazgo(self.fid, "a.py", excerpt="except:", line=4)],
                                      started_at="2026-12-09T10:00:00Z")
        self.baseline_path = self.base / "baseline" / "hallazgos.json"
        save_json(self.baseline_path, self.baseline)

    def test_p4_approved_false_positive_does_not_reappear_as_blocking(self):
        entry = memoria.registrar(self.baseline_path, self.fid, "falso_positivo", "es código de ejemplo",
                                  "usuario", now="2026-12-10T09:00:00Z")
        self.assertEqual(entry["huella"], self.fid)
        decisiones = memoria.cargar(self.baseline_path.parent)
        # La ronda siguiente vuelve a detectar exactamente lo mismo (misma huella).
        run = run_sintetico([hallazgo(self.fid, "a.py", excerpt="except:", line=9)], round_no=2)
        asignar_bloqueo(run, self.profile, decisiones)
        self.assertEqual(run["findings"][0]["bloqueo"], {"bloquea": False, "motivo": "falso_positivo"})
        self.assertEqual(verdict(run["findings"], self.profile), "APROBADO")

    def test_p4_new_case_of_same_rule_in_same_file_is_not_silenced(self):
        memoria.registrar(self.baseline_path, self.fid, "falso_positivo", "m", "usuario", now="2026-12-10T09:00:00Z")
        other = hallazgo("PYT-002-otra", "a.py", excerpt="except Exception:")
        run = run_sintetico([other], round_no=2)
        asignar_bloqueo(run, self.profile, memoria.cargar(self.baseline_path.parent))
        self.assertTrue(run["findings"][0]["bloqueo"]["bloquea"])

    def test_p4_decide_rejects_unknown_findings_and_bad_limitations(self):
        with self.assertRaises(ValueError):
            memoria.registrar(self.baseline_path, "NO-EXISTE", "falso_positivo", "m", "usuario")
        high = hallazgo("H", "b.py", severity="high", rule_id="PYT-007")
        stub = hallazgo("S", "c.py", rule_id="STB-005")
        self.baseline["findings"] += [high, stub]
        save_json(self.baseline_path, self.baseline)
        for fid in ("H", "S"):
            with self.assertRaises(ValueError):
                memoria.registrar(self.baseline_path, fid, "limitacion", "m", "usuario", profile=self.profile)
        with self.assertRaises(ValueError):
            memoria.registrar(self.baseline_path, self.fid, "otro", "m", "usuario")
        with self.assertRaises(ValueError):
            memoria.registrar(self.baseline_path, self.fid, "falso_positivo", " ", "usuario")

    def test_p8_approved_at_is_computed_by_code_in_utc(self):
        entry = memoria.registrar(self.baseline_path, self.fid, "limitacion", "m", "usuario", profile=self.profile)
        self.assertRegex(entry["approved_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_p4_decisions_are_inherited_by_the_next_run(self):
        memoria.registrar(self.baseline_path, self.fid, "falso_positivo", "m", "usuario", now="2026-12-10T09:00:00Z")
        dest = self.base / "ronda2"
        memoria.heredar(self.baseline_path, dest)
        self.assertEqual([d["huella"] for d in memoria.cargar(dest)], [self.fid])

    def test_p4_memory_is_a_replaceable_interface(self):
        self.assertTrue(issubclass(memoria.MemoriaRamaAuditoria, memoria.MemoriaCiclo))
        for name in ("leer", "descargar"):
            self.assertTrue(callable(getattr(memoria.MemoriaCiclo, name)))


class MemoriaEnRamaTests(unittest.TestCase):
    """Conversación nueva: la memoria se recupera de la rama audit/<run_id>, no del directorio temporal."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(os.environ.pop, "DLC_AUDIT_WORKDIR", None)
        self.work, self.bare = remoto_con_rama(self.base)
        self.rid = "20261210T100000Z-ficticio"
        git(self.work, "checkout", "-q", "-b", f"audit/{self.rid}", "A")
        data = {"schema_version": "1.0", "decisiones": [
            {"huella": "PYT-002-abc", "tipo": "falso_positivo", "motivo": "m", "approved_by": "usuario",
             "approved_at": "2026-12-10T09:00:00Z", "run_id": self.rid}]}
        commit(self.work, {f".audit/{self.rid}/hallazgos.json": json.dumps(run_sintetico([])),
                           f".audit/{self.rid}/decisiones.json": json.dumps(data)}, "auditoría")
        git(self.work, "push", "-q", "origin", f"audit/{self.rid}")
        git(self.work, "checkout", "-q", "main")
        self.clone = Path(fetch(str(self.bare), self.base / "wd" / "clones", "A")["path"])

    def test_p4_reads_decisions_from_the_audit_branch(self):
        data = memoria.MemoriaRamaAuditoria(self.clone).leer(self.rid)
        self.assertEqual([d["huella"] for d in data], ["PYT-002-abc"])

    def test_p4_baseline_command_downloads_findings_and_decisions(self):
        code, out = cli("baseline", str(self.clone), "--run-id", self.rid)
        self.assertEqual(code, 0, out)
        dest = Path(out.split("Baseline: ")[1].splitlines()[0])
        self.assertTrue(dest.is_file())
        self.assertEqual([d["huella"] for d in memoria.cargar(dest.parent)], ["PYT-002-abc"])

    def test_p4_missing_decisions_file_means_empty_memory(self):
        self.assertEqual(memoria.MemoriaRamaAuditoria(self.clone).leer("20261201T000000Z-otro"), [])


class PropuestaDelIntegradorTests(unittest.TestCase):
    """P8: una aprobación escrita por el integrador en el cierre se degrada a propuesta (aviso)."""

    def test_p8_integrator_approval_becomes_a_proposal(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            work, bare = remoto_con_rama(base)
            clone = Path(fetch(str(bare), base / "clones", "A")["path"])
            rev = git(clone, "rev-parse", "HEAD")
            baseline = run_sintetico([hallazgo("X", "app.py")])
            baseline["target"]["revision"] = rev
            cierre = {"run_id": baseline["run_id"], "base_revision": rev, "head_revision": rev, "branch": "A",
                      "findings": [{"id": "X", "status": "not_fixed", "note": "n",
                                    "limitation": {"kind": "security_control", "approved_by": "integrador",
                                                   "approved_at": "2030-01-01T00:00:00Z"}}]}
            check = check_closure(baseline, cierre, clone)
            self.assertEqual([e for e in check["errors"] if "limitaci" in e], [])
            self.assertTrue(any("propuesta" in w for w in check["warnings"]), check["warnings"])


if __name__ == "__main__":
    unittest.main()
