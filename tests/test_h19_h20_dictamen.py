"""H-19 y H-20 (decisiones Q2, Q3 y P2): heredados e informativos no bloquean ni cuentan como observación
pendiente (dictamen APROBADO). Un critical o high heredado aparece en "Deuda grave heredada de la base"."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import tempfile
import unittest
from pathlib import Path

from apoyo_ciclo import ciclo_ronda2, hallazgo, run_sintetico
from dlc_audit.bloqueo import asignar_bloqueo
from dlc_audit.common import load_profile, verdict
from dlc_audit.render import render_prompts, render_report


def con_motivo(f: dict, origen: str | None = None) -> dict:
    if origen:
        f["origen"] = origen
    return f


class DictamenTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile("default")

    def test_solo_heredados_dan_aprobado(self):
        f = con_motivo(hallazgo("PYT-002-aaaaaaaaaa", "legado.py", severity="critical"), origen="base")
        run = run_sintetico([f], round_no=2)
        ciclo_ronda2(run, [], diff_files=["app.py"])
        asignar_bloqueo(run, self.profile)
        self.assertEqual(run["findings"][0]["bloqueo"]["motivo"], "heredado")
        self.assertEqual(verdict(run["findings"], self.profile), "APROBADO")

    def test_solo_informativos_dan_aprobado(self):
        f = hallazgo("PYT-002-bbbbbbbbbb", "otro.py")
        run = run_sintetico([f], round_no=2)
        ciclo_ronda2(run, [], diff_files=["app.py"])
        asignar_bloqueo(run, self.profile)
        self.assertEqual(run["findings"][0]["bloqueo"]["motivo"], "fuera_del_diff")
        self.assertEqual(verdict(run["findings"], self.profile), "APROBADO")

    def test_limitacion_aceptada_sigue_con_observaciones(self):
        f = hallazgo("PYT-002-cccccccccc", "app.py", severity="low")
        run = run_sintetico([f], round_no=1)
        f["bloqueo"] = {"bloquea": False, "motivo": "limitacion_aceptada"}
        self.assertEqual(verdict(run["findings"], self.profile), "APROBADO CON OBSERVACIONES")

    def test_pendiente_medio_sigue_con_observaciones_o_bloquea(self):
        f = hallazgo("PYT-002-dddddddddd", "app.py", severity="medium")
        run = run_sintetico([f], round_no=1)
        asignar_bloqueo(run, self.profile)
        self.assertEqual(verdict(run["findings"], self.profile), "NO APROBADO")

    def test_informe_muestra_deuda_grave_heredada_antes_de_las_sospechas(self):
        heredado = con_motivo(hallazgo("PYT-002-eeeeeeeeee", "legado.py", severity="critical"), origen="base")
        heredado["title"] = "Secreto heredado"
        run = run_sintetico([heredado], round_no=1)
        run["executive_summary"], run["limitations"] = "r", ["l"]
        asignar_bloqueo(run, self.profile)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            index = render_prompts(run, out)
            report = render_report(run, out, index).read_text(encoding="utf-8")
        self.assertIn("## Deuda grave heredada de la base", report)
        self.assertIn("PYT-002-eeeeeeeeee", report)
        self.assertIn("ciclo propio sobre", report)
        self.assertIn("## Dictamen: APROBADO\n", report)


if __name__ == "__main__":
    unittest.main()
