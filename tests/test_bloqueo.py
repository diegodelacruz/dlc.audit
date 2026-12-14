"""P18, P1, P5, P10 y P14: bloqueo calculado por hallazgo y dictamen
(decisión 20261210-bloqueo-calculado-y-dictamen)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import copy
import unittest

from dlc_audit.bloqueo import asignar_bloqueo, cambios_auditor
from dlc_audit.common import corregibles, is_blocking, load_profile, verdict
from apoyo_ciclo import ciclo_ronda2, hallazgo, run_sintetico


def motivos(run: dict) -> dict:
    return {f["id"]: (f["bloqueo"]["bloquea"], f["bloqueo"]["motivo"]) for f in run["findings"]}


class CampoBloqueoTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile("default")

    def test_p18_every_finding_gets_a_computed_field(self):
        run = run_sintetico([hallazgo("A", "a.py"), hallazgo("B", "b.py", severity="low")])
        asignar_bloqueo(run, self.profile)
        self.assertEqual(motivos(run), {"A": (True, None), "B": (False, "severidad")})

    def test_p18_verdict_uses_only_the_field(self):
        run = run_sintetico([hallazgo("A", "a.py", severity="high")])
        asignar_bloqueo(run, self.profile)
        self.assertEqual(verdict(run["findings"], self.profile), "NO APROBADO")
        # Si el campo dice que no bloquea, verdict lo respeta aunque la severidad sea alta.
        run["findings"][0]["bloqueo"] = {"bloquea": False, "motivo": "heredado"}
        self.assertFalse(is_blocking(run["findings"][0], self.profile))
        # Q3 (decisión 20261214-dictamen-heredados-aprobado): un heredado solo no pide observaciones.
        self.assertEqual(verdict(run["findings"], self.profile), "APROBADO")

    def test_p18_inherited_and_unverified_motives(self):
        f1 = hallazgo("A", "legado.py")
        f1["origen"] = "base"
        run = run_sintetico([f1, hallazgo("B", "b.py", confidence="unverified")])
        asignar_bloqueo(run, self.profile)
        self.assertEqual(motivos(run), {"A": (False, "heredado"), "B": (False, "no_verificado")})

    def test_p18_inherited_wins_over_severity_and_certainty(self):
        # Un hallazgo de la base de severidad baja o no verificado es heredado: no se pide al integrador.
        bajo = hallazgo("L", "legado.sql", severity="low")
        bajo["origen"] = "base"
        sospecha = hallazgo("U", "legado.py", confidence="unverified")
        sospecha["origen"] = "base"
        propio = hallazgo("R", "rama.py", severity="low")
        propio["origen"] = "rama"
        run = run_sintetico([bajo, sospecha, propio])
        asignar_bloqueo(run, self.profile)
        self.assertEqual(motivos(run), {"L": (False, "heredado"), "U": (False, "heredado"),
                                        "R": (False, "severidad")})
        self.assertEqual([f["id"] for f in corregibles(run["findings"])], ["R"])


class RondaDosTests(unittest.TestCase):
    """P1: desde la ronda 2 solo bloquean los persistentes y los nuevos del diff (salvo critical y high verified)."""

    def setUp(self):
        self.profile = load_profile("default")
        self.persistente = hallazgo("P", "viejo.py", excerpt="p")
        findings = [
            copy.deepcopy(self.persistente),
            hallazgo("N-diff", "tocado.py", excerpt="n1"),
            hallazgo("N-fuera", "no_tocado.py", excerpt="n2"),
            hallazgo("N-crit-inf", "no_tocado.py", severity="critical", confidence="inferential",
                     rule_id="TRN-001", excerpt="n3"),
            hallazgo("N-high-ver", "no_tocado.py", severity="high", excerpt="n4", rule_id="PYT-007"),
            hallazgo("N-high-inf", "no_tocado.py", severity="high", confidence="inferential",
                     rule_id="PYT-004", excerpt="n5"),
        ]
        versions = {"PYT-002": "1.0.0", "TRN-001": "1.0.0", "PYT-007": "1.0.0", "PYT-004": "1.0.0"}
        self.run = ciclo_ronda2(run_sintetico(findings, round_no=2, rule_versions=versions),
                                [self.persistente], diff_files=["tocado.py"])

    def test_p1_new_findings_outside_the_diff_are_informative(self):
        asignar_bloqueo(self.run, self.profile)
        m = motivos(self.run)
        self.assertEqual(m["P"], (True, None), "un persistente del baseline sigue bloqueando")
        self.assertEqual(m["N-diff"], (True, None), "una regresión en un archivo del diff bloquea")
        self.assertEqual(m["N-fuera"], (False, "fuera_del_diff"))
        self.assertEqual(m["N-crit-inf"], (True, None), "critical bloquea con cualquier certeza")
        self.assertEqual(m["N-high-ver"], (True, None), "high verified bloquea")
        self.assertEqual(m["N-high-inf"], (False, "fuera_del_diff"))

    def test_p1_round_two_without_regressions_is_approved_with_observations(self):
        self.run["findings"] = [f for f in self.run["findings"] if f["id"] in ("N-fuera", "N-high-inf")]
        asignar_bloqueo(self.run, self.profile)
        # P2 (decisión 20261214-informativos-no-bloquean-dictamen): solo informativos -> APROBADO.
        self.assertEqual(verdict(self.run["findings"], self.profile), "APROBADO")

    def test_p1_unknown_diff_is_conservative(self):
        self.run["ciclo"]["diff_files"] = None
        asignar_bloqueo(self.run, self.profile)
        self.assertEqual(motivos(self.run)["N-fuera"], (True, None))


class LimitacionAceptadaTests(unittest.TestCase):
    """P5: verdict respeta las limitaciones aceptadas válidas (APROBADO CON OBSERVACIONES, nunca APROBADO)."""

    def setUp(self):
        self.profile = load_profile("default")

    def decision(self, fid: str, at: str = "2026-12-10T09:00:00Z", tipo: str = "limitacion") -> dict:
        return {"huella": fid, "tipo": tipo, "motivo": "funcionalidad fuera de alcance",
                "approved_by": "usuario", "approved_at": at, "run_id": "x"}

    def test_p5_medium_with_accepted_limitation_gives_approved_with_observations(self):
        run = run_sintetico([hallazgo("M", "a.py")])
        asignar_bloqueo(run, self.profile, [self.decision("M")])
        self.assertEqual(motivos(run)["M"], (False, "limitacion_aceptada"))
        self.assertEqual(verdict(run["findings"], self.profile), "APROBADO CON OBSERVACIONES")

    def test_p5_limitation_on_high_or_stub_rule_is_not_accepted(self):
        run = run_sintetico([hallazgo("H", "a.py", severity="high", rule_id="PYT-007"),
                             hallazgo("S", "a.py", severity="medium", rule_id="STB-005", excerpt="s")],
                            rule_versions={"PYT-007": "1.0.0", "STB-005": "1.0.0"})
        asignar_bloqueo(run, self.profile, [self.decision("H"), self.decision("S")])
        self.assertEqual(motivos(run), {"H": (True, None), "S": (True, None)})

    def test_p5_limitation_approved_after_round_start_is_ignored(self):
        run = run_sintetico([hallazgo("M", "a.py")], started_at="2026-12-10T10:00:00Z")
        asignar_bloqueo(run, self.profile, [self.decision("M", at="2026-12-10T10:00:00Z")])
        self.assertEqual(motivos(run)["M"], (True, None))

    def test_p5_accepted_limitation_is_not_asked_again_to_the_integrator(self):
        run = run_sintetico([hallazgo("M", "a.py")])
        asignar_bloqueo(run, self.profile, [self.decision("M")])
        self.assertEqual(corregibles(run["findings"]), [])


class MaxRondasTests(unittest.TestCase):
    """P10: en la ronda max_rondas, critical siempre bloquea y high solo si es verified."""

    def test_p10_last_round_only_blocks_critical_and_verified_high(self):
        profile = load_profile("default")
        findings = [hallazgo("med", "a.py", excerpt="1"),
                    hallazgo("hi-inf", "a.py", severity="high", confidence="inferential", excerpt="2"),
                    hallazgo("hi-ver", "a.py", severity="high", excerpt="3"),
                    hallazgo("cr-inf", "a.py", severity="critical", confidence="inferential", excerpt="4")]
        run = run_sintetico(findings, round_no=profile["max_rondas"])
        asignar_bloqueo(run, profile)
        self.assertEqual(motivos(run), {"med": (False, "max_rondas"), "hi-inf": (False, "max_rondas"),
                                        "hi-ver": (True, None), "cr-inf": (True, None)})
        before = run_sintetico(copy.deepcopy(findings), round_no=profile["max_rondas"] - 1)
        asignar_bloqueo(before, profile)
        self.assertTrue(all(b for b, _ in motivos(before).values()))


class VersionAuditorTests(unittest.TestCase):
    """P14: si cambia la versión de una regla en el ciclo, AVISO y sus hallazgos son informativos."""

    def test_p14_findings_of_a_changed_rule_are_informative(self):
        profile = load_profile("default")
        run = run_sintetico([hallazgo("A", "a.py"), hallazgo("B", "b.py", rule_id="PYT-005", excerpt="b")],
                            round_no=2, rule_versions={"PYT-002": "1.0.0", "PYT-005": "1.0.0"})
        ciclo_ronda2(run, [], diff_files=["a.py", "b.py"],
                     rule_versions={"PYT-002": "0.9.0", "PYT-005": "1.0.0"}, profile_version="1.7.0")
        asignar_bloqueo(run, profile)
        self.assertEqual(motivos(run), {"A": (False, "regla_cambiada"), "B": (True, None)})
        avisos = cambios_auditor(run)
        self.assertTrue(any("PYT-002" in a for a in avisos), avisos)
        self.assertTrue(any("perfil" in a for a in avisos), avisos)

    def test_p14_no_change_no_warning(self):
        run = ciclo_ronda2(run_sintetico([], round_no=2), [], diff_files=[])
        self.assertEqual(cambios_auditor(run), [])


if __name__ == "__main__":
    unittest.main()


class RenderBloqueoTests(unittest.TestCase):
    """P18 y P7 en los entregables: el informe y el prompt muestran el motivo y todas las ocurrencias."""

    def test_report_and_prompt_show_motive_and_occurrences(self):
        import tempfile
        from pathlib import Path
        from dlc_audit.render import render_integrator_prompt, render_prompts, render_report
        profile = load_profile("default")
        propio = hallazgo("PYT-002-aaaaaaaaaa", "app.py")
        propio["occurrences"] = [{"line": n, "key": f"k{n}"} for n in (4, 9, 15, 22)]
        fuera = hallazgo("PYT-002-bbbbbbbbbb", "otro.py", excerpt="b")
        run = ciclo_ronda2(run_sintetico([propio, fuera], round_no=2), [], diff_files=["app.py"])
        run["executive_summary"], run["limitations"] = "r", ["l"]
        asignar_bloqueo(run, profile)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            index = render_prompts(run, out)
            prompt = render_integrator_prompt(run, out).read_text(encoding="utf-8")
            report = render_report(run, out, index).read_text(encoding="utf-8")
            change = "".join(p.read_text(encoding="utf-8") for p in (out / "prompts").glob("0*.md"))
        # Q1 (H-03): un hallazgo fuera del diff es informativo; el prompt del integrador no lo pide.
        self.assertNotIn("PYT-002-bbbbbbbbbb", prompt)
        self.assertIn("Bloquea: no (nuevo en un archivo no tocado)", report)
        self.assertIn("Bloquea: sí", report)
        for text in (report, change):
            self.assertIn("Ocurrencias (4): líneas 4, 9, 15, 22", text)
