"""P4 y P8: memoria del ciclo (decisiones.json) y aprobaciones registradas por el auditor
(decisión 20261210-memoria-del-ciclo-y-aprobaciones)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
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
from dlc_audit.bloqueo import asignar_bloqueo, decisiones_no_aplicadas
from dlc_audit.closure import check_closure
from dlc_audit.common import finding_id, line_key, load_profile, save_json, verdict
from dlc_audit.gitops import fetch
from apoyo_ciclo import commit, git, hallazgo, remoto_con_rama, run_sintetico


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()


def cli(*args: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), mock.patch("dlc_audit.ciclo.auditor_errors", return_value=[], create=True):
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
                                  "usuario", now="2026-12-10T09:00:00Z", confirmacion="Lo apruebo en esta conversación")
        self.assertEqual(entry["huella"], self.fid)
        decisiones = memoria.cargar(self.baseline_path.parent)
        # La ronda siguiente vuelve a detectar exactamente lo mismo (misma huella).
        run = run_sintetico([hallazgo(self.fid, "a.py", excerpt="except:", line=9)], round_no=2)
        asignar_bloqueo(run, self.profile, decisiones)
        self.assertEqual(run["findings"][0]["bloqueo"], {"bloquea": False, "motivo": "falso_positivo"})
        self.assertEqual(verdict(run["findings"], self.profile), "APROBADO")

    def test_p4_new_case_of_same_rule_in_same_file_is_not_silenced(self):
        memoria.registrar(self.baseline_path, self.fid, "falso_positivo", "m", "usuario", now="2026-12-10T09:00:00Z", confirmacion="Lo apruebo en esta conversación")
        other = hallazgo("PYT-002-otra", "a.py", excerpt="except Exception:")
        run = run_sintetico([other], round_no=2)
        asignar_bloqueo(run, self.profile, memoria.cargar(self.baseline_path.parent))
        self.assertTrue(run["findings"][0]["bloqueo"]["bloquea"])

    def test_p4_decide_rejects_unknown_findings_and_bad_limitations(self):
        with self.assertRaises(ValueError):
            memoria.registrar(self.baseline_path, "NO-EXISTE", "falso_positivo", "m", "usuario", confirmacion="Lo apruebo en esta conversación")
        high = hallazgo("H", "b.py", severity="high", rule_id="PYT-007")
        stub = hallazgo("S", "c.py", rule_id="STB-005")
        self.baseline["findings"] += [high, stub]
        save_json(self.baseline_path, self.baseline)
        for fid in ("H", "S"):
            with self.assertRaises(ValueError):
                memoria.registrar(self.baseline_path, fid, "limitacion", "m", "usuario", profile=self.profile, confirmacion="Lo apruebo en esta conversación")
        with self.assertRaises(ValueError):
            memoria.registrar(self.baseline_path, self.fid, "otro", "m", "usuario", confirmacion="Lo apruebo en esta conversación")
        with self.assertRaises(ValueError):
            memoria.registrar(self.baseline_path, self.fid, "falso_positivo", " ", "usuario", confirmacion="Lo apruebo en esta conversación")

    def test_p8_approved_at_is_computed_by_code_in_utc(self):
        entry = memoria.registrar(self.baseline_path, self.fid, "limitacion", "m", "usuario", profile=self.profile, confirmacion="Lo apruebo en esta conversación")
        self.assertRegex(entry["approved_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{6})?Z$")

    def test_p4_decisions_are_inherited_by_the_next_run(self):
        memoria.registrar(self.baseline_path, self.fid, "falso_positivo", "m", "usuario", now="2026-12-10T09:00:00Z", confirmacion="Lo apruebo en esta conversación")
        dest = self.base / "ronda2"
        memoria.heredar(self.baseline_path, dest)
        self.assertEqual([d["huella"] for d in memoria.cargar(dest)], [self.fid])

    def test_p4_memory_is_a_replaceable_interface(self):
        self.assertTrue(issubclass(memoria.MemoriaRamaAuditoria, memoria.MemoriaCiclo))
        for name in ("leer", "descargar"):
            self.assertTrue(callable(getattr(memoria.MemoriaCiclo, name)))


class DecisionPorOcurrenciasTests(unittest.TestCase):
    """Caso e (decisión 20261210-decision-por-huella-y-extracto-distinto): la decisión guarda la evidencia y las
    ocurrencias aprobadas; se aplica a otro extracto solo si sus líneas estaban aprobadas; si no, se pregunta."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.profile = load_profile("default")
        f = hallazgo("PYT-002-aaaa", "a.py", excerpt="except:", line=4)
        f["occurrences"] = [{"line": 4, "key": line_key("except:")}, {"line": 9, "key": line_key("except :  ")}]
        self.baseline_path = self.base / "baseline" / "hallazgos.json"
        save_json(self.baseline_path, run_sintetico([f], started_at="2026-12-09T10:00:00Z"))
        self.entry = memoria.registrar(self.baseline_path, "PYT-002-aaaa", "falso_positivo", "m", "usuario",
                                       now="2026-12-10T09:00:00Z", confirmacion="Lo apruebo en esta conversación")

    def ronda2(self, f: dict) -> dict:
        run = run_sintetico([f], round_no=2)
        asignar_bloqueo(run, self.profile, memoria.cargar(self.baseline_path.parent))
        return run

    def test_decide_stores_evidence_and_all_approved_occurrences(self):
        self.assertEqual(self.entry["evidence"]["excerpt"], "except:")
        self.assertEqual([o["line"] for o in self.entry["occurrences"]], [4, 9])
        self.assertTrue(all(o["key"] for o in self.entry["occurrences"]))

    def test_other_excerpt_on_an_approved_line_is_covered(self):
        run = self.ronda2(hallazgo("PYT-002-bbbb", "a.py", excerpt="except :", line=9))
        self.assertEqual(run["findings"][0]["bloqueo"], {"bloquea": False, "motivo": "falso_positivo"})

    def test_other_excerpt_on_a_line_not_approved_blocks_and_is_reported(self):
        run = self.ronda2(hallazgo("PYT-002-cccc", "a.py", excerpt="except Exception:", line=12))
        self.assertTrue(run["findings"][0]["bloqueo"]["bloquea"])
        self.assertEqual(decisiones_no_aplicadas(run, memoria.cargar(self.baseline_path.parent)),
                         [{"id": "PYT-002-cccc", "huella": "PYT-002-aaaa", "tipo": "falso_positivo"}])

    def test_a_finding_with_one_unapproved_occurrence_is_not_covered(self):
        f = hallazgo("PYT-002-dddd", "a.py", excerpt="except :", line=9)
        f["occurrences"] = [{"line": 9, "key": line_key("except:")}, {"line": 20, "key": line_key("except OSError:")}]
        self.assertTrue(self.ronda2(f)["findings"][0]["bloqueo"]["bloquea"])

    def test_extension_applies_in_the_same_round_only_with_a_valid_original(self):
        run_dir = self.base / "r2"
        run = run_sintetico([hallazgo("PYT-002-cccc", "a.py", excerpt="except Exception:", line=12)], round_no=2)
        run_path = run_dir / "hallazgos.json"
        save_json(run_path, run)
        memoria.heredar(self.baseline_path, run_dir)
        entry = memoria.extender(run_path, "PYT-002-cccc", "PYT-002-aaaa", "usuario", now="2026-12-10T10:05:00Z", confirmacion="Lo apruebo en esta conversación")
        self.assertEqual((entry["tipo"], entry["extiende"], entry["run_id"]),
                         ("falso_positivo", "PYT-002-aaaa", run["run_id"]))
        asignar_bloqueo(run, self.profile, memoria.cargar(run_dir))
        self.assertEqual(run["findings"][0]["bloqueo"]["motivo"], "falso_positivo")
        # Una extensión registrada en otra ronda no vale de forma retroactiva en esta.
        otra = dict(entry, run_id="20261201T100000Z-ficticio")
        memoria.guardar(run_dir, [self.entry, otra])
        asignar_bloqueo(run, self.profile, memoria.cargar(run_dir))
        self.assertTrue(run["findings"][0]["bloqueo"]["bloquea"])

    def test_extension_rejects_unknown_decisions_and_other_rules(self):
        run_dir = self.base / "r2"
        run = run_sintetico([hallazgo("TRN-005-x", "a.py", rule_id="TRN-005", excerpt="X = 1")], round_no=2,
                            rule_versions={"PYT-002": "1.0.0", "TRN-005": "1.0.0"})
        save_json(run_dir / "hallazgos.json", run)
        memoria.heredar(self.baseline_path, run_dir)
        with self.assertRaises(ValueError):
            memoria.extender(run_dir / "hallazgos.json", "TRN-005-x", "PYT-002-aaaa", "usuario", confirmacion="Lo apruebo en esta conversación")
        with self.assertRaises(ValueError):
            memoria.extender(run_dir / "hallazgos.json", "TRN-005-x", "PYT-002-noexiste", "usuario", confirmacion="Lo apruebo en esta conversación")


class MemoriaEnRamaTests(unittest.TestCase):
    """Conversación nueva: la memoria se recupera de la rama audit/<run_id>, no del directorio temporal."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)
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
