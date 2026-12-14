"""Bloque 3: sospechas graves sin verificar, propuesta del integrador, perfil explícito y un solo ciclo abierto
(decisiones 20261210-bloqueo-calculado-y-dictamen, 20261210-memoria-del-ciclo-y-aprobaciones y
20261210-conversacion-nueva-y-una-rama-en-ciclo)."""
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

from dlc_audit import memoria
from dlc_audit.__main__ import main
from dlc_audit.bloqueo import DEFAULT_ALWAYS_BLOCK, DEFAULT_NO_LIMITATION, asignar_bloqueo
from dlc_audit.closure import check_closure
from dlc_audit.common import load_profile, save_json
from dlc_audit.gitops import fetch, open_cycles
from dlc_audit.render import render_integrator_prompt, render_report
from apoyo_ciclo import commit, git, hallazgo, remoto_con_rama, run_sintetico


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()


class SospechasGravesTests(unittest.TestCase):
    """critical y high unverified no bloquean, pero el informe los destaca al inicio: decide el usuario."""

    def test_unverified_critical_and_high_are_highlighted_first(self):
        profile = load_profile("default")
        run = run_sintetico([hallazgo("TRN-001-aaaaaaaaaa", "a.py", severity="critical", confidence="unverified",
                                      rule_id="TRN-001"),
                             hallazgo("PYT-007-bbbbbbbbbb", "b.py", severity="high", confidence="unverified",
                                      rule_id="PYT-007", excerpt="b"),
                             hallazgo("PYT-002-cccccccccc", "c.py", severity="medium", confidence="unverified",
                                      excerpt="c")],
                            rule_versions={"TRN-001": "1.0.0", "PYT-007": "1.0.0", "PYT-002": "1.0.0"})
        run["executive_summary"], run["limitations"] = "r", ["l"]
        asignar_bloqueo(run, profile)
        self.assertFalse(any(f["bloqueo"]["bloquea"] for f in run["findings"]))
        with tempfile.TemporaryDirectory() as tmp:
            text = render_report(run, Path(tmp), []).read_text(encoding="utf-8")
        head = "## Sospechas graves sin verificar: decide el usuario"
        self.assertIn(head, text)
        section = text.split(head)[1].split("\n## ")[0]
        self.assertIn("TRN-001-aaaaaaaaaa", section)
        self.assertIn("PYT-007-bbbbbbbbbb", section)
        self.assertNotIn("PYT-002-cccccccccc", section)
        self.assertLess(text.index(head), text.index("## Resumen ejecutivo"))

    def test_no_section_without_serious_suspicions(self):
        run = run_sintetico([hallazgo("A", "a.py")])
        run["executive_summary"], run["limitations"] = "r", ["l"]
        asignar_bloqueo(run, load_profile("default"))
        with tempfile.TemporaryDirectory() as tmp:
            text = render_report(run, Path(tmp), []).read_text(encoding="utf-8")
        self.assertNotIn("Sospechas graves", text)


class ConteoObservacionesTests(unittest.TestCase):
    """El dictamen solo cuenta como "observación" lo pendiente; lo decidido, heredado e informativo va aparte."""

    def test_verdict_text_counts_only_pending_observations(self):
        motivos = ["severidad", "no_verificado", "falso_positivo", "limitacion_aceptada", "heredado",
                   "fuera_del_diff", "regla_cambiada"]
        findings = []
        for i, motivo in enumerate(motivos):
            f = hallazgo(f"PYT-002-{i:010d}", f"m{i}.py", excerpt=f"x{i}")
            f["bloqueo"] = {"bloquea": False, "motivo": motivo}
            findings.append(f)
        run = run_sintetico(findings)
        run["executive_summary"], run["limitations"] = "r", ["l"]
        with tempfile.TemporaryDirectory() as tmp:
            text = render_report(run, Path(tmp), []).read_text(encoding="utf-8")
        self.assertIn("## Dictamen: APROBADO CON OBSERVACIONES", text)
        self.assertIn("Hay 2 observación(es) pendiente(s), ninguna bloqueante.", text)
        self.assertNotIn("Hay 7 observación", text)
        self.assertIn("| Bloqueantes | 0 |", text)
        self.assertIn("| Observaciones pendientes (no bloquean, pero siguen abiertas) | 2 |", text)
        self.assertIn("| Resueltas por decisión del usuario (falso positivo aprobado, limitación aceptada) | 2 |", text)
        self.assertIn("| Heredadas de la base | 1 |", text)
        self.assertIn("| Informativas (fuera del diff, regla cambiada en el ciclo) | 2 |", text)

    def test_no_pending_observations_is_said_explicitly(self):
        f = hallazgo("PYT-002-aaaaaaaaaa", "a.py")
        f["bloqueo"] = {"bloquea": False, "motivo": "heredado"}
        run = run_sintetico([f])
        run["executive_summary"], run["limitations"] = "r", ["l"]
        with tempfile.TemporaryDirectory() as tmp:
            text = render_report(run, Path(tmp), []).read_text(encoding="utf-8")
        self.assertIn("No hay observaciones pendientes.", text)


class ConfirmacionGraveTests(unittest.TestCase):
    """Un falso positivo sobre un hallazgo de always_block exige --confirmo-grave y se destaca en el informe
    (decisión 20261210-memoria-del-ciclo-y-aprobaciones, punto 10)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.profile = load_profile("default")
        grave = hallazgo("TRN-001-aaaaaaaaaa", "config.py", severity="critical", rule_id="TRN-001",
                         excerpt="TOKEN = (redactado)")
        self.baseline_path = self.base / "baseline" / "hallazgos.json"
        save_json(self.baseline_path, run_sintetico([grave], started_at="2026-12-09T10:00:00Z",
                                                    rule_versions={"TRN-001": "1.0.0"}))

    def ronda2(self) -> dict:
        f = hallazgo("TRN-001-aaaaaaaaaa", "config.py", severity="critical", rule_id="TRN-001",
                     excerpt="TOKEN = (redactado)")
        run = run_sintetico([f], round_no=2, rule_versions={"TRN-001": "1.0.0"})
        run["executive_summary"], run["limitations"] = "r", ["l"]
        asignar_bloqueo(run, self.profile, memoria.cargar(self.baseline_path.parent))
        return run

    def test_false_positive_on_always_block_requires_explicit_flag(self):
        with self.assertRaises(ValueError) as ctx:
            memoria.registrar(self.baseline_path, "TRN-001-aaaaaaaaaa", "falso_positivo", "token de ejemplo",
                              "usuario", now="2026-12-10T09:00:00Z", confirmacion="Lo apruebo en esta conversación")
        self.assertIn("--confirmo-grave", str(ctx.exception))
        self.assertIn("Pregúnteselo explícitamente", str(ctx.exception))
        self.assertEqual(memoria.cargar(self.baseline_path.parent), [])

    def test_cli_decide_without_flag_fails_and_with_flag_records(self):
        buf = io.StringIO()
        args = ["decide", str(self.baseline_path), "--finding", "TRN-001-aaaaaaaaaa", "--tipo", "falso_positivo",
                "--motivo", "token de ejemplo", "--aprobado-por", "usuario",
                "--confirmacion", "Lo apruebo en esta conversación"]
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(args), 1)
            self.assertEqual(main([*args, "--confirmo-grave"]), 0)
        self.assertIn("ERROR: TRN-001-aaaaaaaaaa es un hallazgo grave", buf.getvalue())
        self.assertTrue(memoria.cargar(self.baseline_path.parent)[0]["confirmo_grave"])

    def test_confirmed_false_positive_does_not_block_and_is_shown_first(self):
        memoria.registrar(self.baseline_path, "TRN-001-aaaaaaaaaa", "falso_positivo", "token | de ejemplo",
                          "usuario-ficticio", now="2026-12-10T09:00:00Z", confirmo_grave=True, confirmacion="Lo apruebo en esta conversación")
        run = self.ronda2()
        self.assertEqual(run["findings"][0]["bloqueo"], {"bloquea": False, "motivo": "falso_positivo"})
        with tempfile.TemporaryDirectory() as tmp:
            text = render_report(run, Path(tmp), [], decisiones=memoria.cargar(self.baseline_path.parent)
                                 ).read_text(encoding="utf-8")
        head = "## Hallazgos graves marcados como falso positivo por el usuario"
        self.assertIn(head, text)
        section = text.split(head)[1].split("\n## ")[0]
        for dato in ("`TRN-001`", "`config.py:1`", "token \\| de ejemplo", "usuario-ficticio", "2026-12-10T09:00:00Z"):
            self.assertIn(dato, section)
        self.assertLess(text.index(head), text.index("## Resumen ejecutivo"))

    def test_hand_written_decision_without_confirmation_still_blocks(self):
        entry = {"huella": "TRN-001-aaaaaaaaaa", "rule_id": "TRN-001", "path": "config.py", "tipo": "falso_positivo",
                 "motivo": "m", "approved_by": "agente", "approved_at": "2026-12-10T09:00:00Z", "run_id": "x"}
        memoria.guardar(self.baseline_path.parent, [entry])
        run = self.ronda2()
        self.assertEqual(run["findings"][0]["bloqueo"], {"bloquea": True, "motivo": None})
        with tempfile.TemporaryDirectory() as tmp:
            text = render_report(run, Path(tmp), [], decisiones=[entry]).read_text(encoding="utf-8")
        self.assertNotIn("marcados como falso positivo", text)

    def test_extension_of_a_serious_false_positive_also_requires_the_flag(self):
        memoria.registrar(self.baseline_path, "TRN-001-aaaaaaaaaa", "falso_positivo", "m", "usuario",
                          now="2026-12-10T09:00:00Z", confirmo_grave=True, confirmacion="Lo apruebo en esta conversación")
        run_dir = self.base / "r2"
        otro = hallazgo("TRN-001-bbbbbbbbbb", "config.py", severity="critical", rule_id="TRN-001",
                        excerpt="OTRO = (redactado)", line=2)
        save_json(run_dir / "hallazgos.json", run_sintetico([otro], round_no=2, rule_versions={"TRN-001": "1.0.0"}))
        memoria.heredar(self.baseline_path, run_dir)
        with self.assertRaises(ValueError):
            memoria.extender(run_dir / "hallazgos.json", "TRN-001-bbbbbbbbbb", "TRN-001-aaaaaaaaaa", "usuario", confirmacion="Lo apruebo en esta conversación")
        entry = memoria.extender(run_dir / "hallazgos.json", "TRN-001-bbbbbbbbbb", "TRN-001-aaaaaaaaaa", "usuario",
                                 confirmo_grave=True, confirmacion="Lo apruebo en esta conversación")
        self.assertTrue(entry["confirmo_grave"])

    def test_medium_false_positive_needs_no_flag(self):
        f = hallazgo("PYT-002-cccccccccc", "a.py")
        path = self.base / "b2" / "hallazgos.json"
        save_json(path, run_sintetico([f], started_at="2026-12-09T10:00:00Z"))
        self.assertNotIn("confirmo_grave", memoria.registrar(path, "PYT-002-cccccccccc", "falso_positivo", "m", "u", confirmacion="Lo apruebo en esta conversación"))


class PropuestaIntegradorTests(unittest.TestCase):
    """El integrador no aprueba: propone un falso positivo o una limitación con su motivo."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def test_prompt_asks_for_proposals_and_never_for_approval(self):
        run = run_sintetico([hallazgo("A", "a.py")])
        text = render_integrator_prompt(run, self.base).read_text(encoding="utf-8")
        self.assertNotIn("approved_by", text)
        self.assertNotIn("approved_at", text)
        self.assertIn('"proposal"', text)
        self.assertIn("decide", text)

    def test_closure_lists_valid_proposals_and_warns_on_invalid_ones(self):
        work, bare = remoto_con_rama(self.base)
        clone = Path(fetch(str(bare), self.base / "clones", "A")["path"])
        rev = git(clone, "rev-parse", "HEAD")
        baseline = run_sintetico([hallazgo("X", "app.py"), hallazgo("Y", "app.py", excerpt="y")])
        baseline["target"]["revision"] = rev
        cierre = {"run_id": baseline["run_id"], "base_revision": rev, "head_revision": rev, "branch": "A",
                  "findings": [{"id": "X", "status": "not_applicable", "note": "n",
                                "proposal": {"tipo": "falso_positivo", "motivo": "código de ejemplo"}},
                               {"id": "Y", "status": "not_fixed", "note": "n", "proposal": {"tipo": "otro"}}]}
        check = check_closure(baseline, cierre, clone)
        self.assertEqual(check["proposals"], [{"id": "X", "tipo": "falso_positivo", "motivo": "código de ejemplo"}])
        self.assertTrue(any("Y" in w and "propuesta" in w for w in check["warnings"]), check["warnings"])
        self.assertFalse([e for e in check["errors"] if "propuesta" in e or "proposal" in e])


class PerfilTests(unittest.TestCase):
    def test_profile_declares_handoff_and_approval_policies_explicitly(self):
        profile = load_profile("default")
        self.assertEqual(profile["version"], "1.10.0")
        self.assertEqual(profile["handoff"]["integrator"]["conversation"], "NUEVA")
        self.assertEqual(profile["handoff"]["auditor"]["conversation"], "NUEVA")
        self.assertEqual(profile["approval"]["always_block"], DEFAULT_ALWAYS_BLOCK)
        self.assertEqual(profile["approval"]["no_limitation_rules"], DEFAULT_NO_LIMITATION)


class CicloAbiertoTests(unittest.TestCase):
    """P12: una sola rama en ciclo a la vez. fetch se detiene ante el ciclo abierto de otra rama y avisa de los ciclos
    abandonados de la misma rama."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)
        self.work, self.bare = remoto_con_rama(self.base)
        rid = "20261210T100000Z-ficticio"
        git(self.work, "checkout", "-q", "-b", f"audit/{rid}", "A")
        run = run_sintetico([])
        run["target"]["ref"] = "A"
        commit(self.work, {f".audit/{rid}/hallazgos.json": json.dumps(run)}, "auditoría de A")
        git(self.work, "push", "-q", "origin", f"audit/{rid}")
        git(self.work, "checkout", "-q", "main")
        git(self.work, "checkout", "-q", "-b", "B")
        git(self.work, "push", "-q", "origin", "B")
        git(self.work, "checkout", "-q", "main")
        self.rid = rid

    def fetch_cli(self, *args: str, code: int = 0) -> str:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["fetch", str(self.bare), *args]), code)
        return buf.getvalue()

    def publicar_ciclo(self, rid: str, ref: str, baseline_run_id: str | None = None) -> None:
        git(self.work, "checkout", "-q", "-b", f"audit/{rid}", ref)
        run = run_sintetico([])
        run["run_id"], run["baseline_run_id"] = rid, baseline_run_id
        run["target"]["ref"] = ref
        commit(self.work, {f".audit/{rid}/hallazgos.json": json.dumps(run)}, f"auditoría {rid}")
        git(self.work, "push", "-q", "origin", f"audit/{rid}")
        git(self.work, "checkout", "-q", "main")

    def test_open_cycles_lists_the_audited_branch(self):
        clone = Path(fetch(str(self.bare), self.base / "clones", "B")["path"])
        self.assertEqual(open_cycles(clone), [{"branch": f"audit/{self.rid}", "ref": "A", "run_id": self.rid,
                                               "baseline_run_id": None, "ilegible": False}])

    def test_fetch_stops_on_an_open_cycle_of_another_branch(self):
        out = self.fetch_cli("--ref", "B", code=1)
        self.assertIn("ERROR: ciclo abierto de la rama 'A'", out)
        self.assertIn(f"audit/{self.rid}", out)
        self.assertIn("--allow-open-cycle", out)

    def test_allow_open_cycle_continues_with_a_warning(self):
        out = self.fetch_cli("--ref", "B", "--allow-open-cycle", "--confirmacion", "Lo apruebo en esta conversación")
        self.assertIn("AVISO: ciclo abierto de la rama 'A'", out)
        self.assertNotIn("ERROR", out)

    def test_round_one_on_the_same_branch_warns_about_an_abandoned_cycle(self):
        out = self.fetch_cli("--ref", "A")
        self.assertIn(f"AVISO: audit/{self.rid} es de un ciclo abandonado", out)
        self.assertNotIn("ERROR", out)

    def test_reaudit_of_the_cycle_in_progress_does_not_warn(self):
        r2 = "20261211T100000Z-r2-ficticio"
        self.publicar_ciclo(r2, "A", self.rid)
        out = self.fetch_cli("--ref", "A", "--run-id", r2)
        self.assertNotIn("abandonado", out)
        self.assertNotIn("ciclo abierto", out)

    def test_reaudit_warns_only_about_branches_outside_its_chain(self):
        viejo = "20261201T100000Z-ficticio"
        self.publicar_ciclo(viejo, "A")
        out = self.fetch_cli("--ref", "A", "--run-id", self.rid)
        self.assertIn(f"AVISO: audit/{viejo} es de un ciclo abandonado", out)
        self.assertNotIn(f"audit/{self.rid} es de un ciclo abandonado", out)


def publicar_auditoria(work: Path, rid: str, ref: str, baseline_run_id: str | None = None,
                       extra: dict | None = None) -> None:
    """Rama audit/<rid> como la deja publish: un commit con .audit/<rid>/ sobre la revisión auditada."""
    git(work, "checkout", "-q", "-B", f"audit/{rid}", f"origin/{ref}")
    run = run_sintetico([])
    run["run_id"], run["baseline_run_id"] = rid, baseline_run_id
    run["target"].update(ref=ref, revision=git(work, "rev-parse", "HEAD"))
    commit(work, {f".audit/{rid}/hallazgos.json": json.dumps(run), **(extra or {})}, f"auditoría {rid}")
    git(work, "push", "-q", "origin", f"audit/{rid}")
    git(work, "checkout", "-q", "main")


class CiclosAbandonadosTests(unittest.TestCase):
    """cleanup --abandoned (decisión 20261210-limpieza-de-ciclos-abandonados): solo ramas audit/* de ciclos
    abandonados de la misma rama; nunca otras ramas ni el ciclo en curso; --delete con la lista confirmada."""

    VIEJO = "20261201T100000Z-ficticio"
    SUCIO = "20261202T100000Z-ficticio"
    R1 = "20261210T100000Z-ficticio"
    R2 = "20261211T100000Z-r2-ficticio"
    DE_B = "20261209T100000Z-ficticio"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)
        self.work, self.bare = remoto_con_rama(self.base)
        git(self.work, "fetch", "-q", "origin")
        git(self.work, "checkout", "-q", "-b", "B", "main")
        git(self.work, "push", "-q", "-u", "origin", "B")
        git(self.work, "checkout", "-q", "main")
        publicar_auditoria(self.work, self.VIEJO, "A")
        publicar_auditoria(self.work, self.SUCIO, "A", extra={"app.py": "# alguien añadió código\n"})
        publicar_auditoria(self.work, self.R1, "A")
        publicar_auditoria(self.work, self.R2, "A", self.R1)
        publicar_auditoria(self.work, self.DE_B, "B")
        self.clone = str(fetch(str(self.bare), self.base / "clones", "A")["path"])

    def cleanup_cli(self, *args: str, code: int = 0) -> str:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["cleanup", "--abandoned", "--repo", self.clone, "--branch", "A",
                                   "--run-id", self.R2, *args]), code, buf.getvalue())
        return buf.getvalue()

    def remotas(self) -> str:
        return git(self.work, "ls-remote", "origin")

    def test_simulation_lists_only_abandoned_cycles_of_the_same_branch(self):
        out = self.cleanup_cli(code=1)  # código 1: hay una rama rechazada (SUCIO)
        self.assertIn(f"SE ELIMINARÍA (simulación; con la confirmación del usuario use --delete --ramas): audit/{self.VIEJO}", out)
        self.assertIn(f"RECHAZADA: audit/{self.SUCIO}", out)
        for b in (self.R1, self.R2, self.DE_B):
            self.assertIn(f"NO TOCADA (otra rama o ciclo en curso): audit/{b}", out)
        self.assertIn(f"audit/{self.VIEJO}", self.remotas())

    def test_delete_requires_the_confirmed_list(self):
        self.cleanup_cli("--delete", "--confirmacion", "Lo apruebo en esta conversación", code=2)
        self.cleanup_cli("--delete", "--ramas", f"audit/{self.R1}", "--confirmacion", "Lo apruebo en esta conversación", code=1)
        self.assertIn(f"audit/{self.VIEJO}", self.remotas())
        self.assertIn(f"audit/{self.R1}", self.remotas())

    def test_delete_with_the_confirmed_list_removes_only_abandoned_branches(self):
        out = self.cleanup_cli("--delete", "--ramas", f"audit/{self.VIEJO}", "--confirmacion", "Lo apruebo en esta conversación", code=1)
        self.assertIn(f"ELIMINADA: audit/{self.VIEJO}", out)
        remotas = self.remotas()
        self.assertNotIn(f"audit/{self.VIEJO}", remotas)
        for b in (self.SUCIO, self.R1, self.R2, self.DE_B):
            self.assertIn(f"audit/{b}", remotas)


if __name__ == "__main__":
    unittest.main()
