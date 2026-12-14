"""Bloque 2: E2E del ciclo completo para H-01 (ruta no ASCII), H-03 (informativos fuera del diff) y H-20 (solo
heredados aprueban). Reutiliza los helpers de test_e2e_ciclo sin heredar sus pruebas. Solo datos inventados: el
"secreto" es un valor de ejemplo con forma de clave de acceso (regla 1 de AGENTS.md)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
from pathlib import Path

from apoyo_ciclo import commit, git
from dlc_audit import common
from dlc_audit.common import load_json
import test_e2e_ciclo as e2e


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()

agente = e2e.agente
FP, LIM = e2e.FP, e2e.LIM
RUTA_NO_ASCII = "configuración-ñandú.py"
CLAVE_EJEMPLO = "AKIA" + "0123456789ABCDEF"   # forma de clave de acceso, valor inventado


class E2EHallazgosTests(e2e.unittest.TestCase):
    setUp = e2e.CicloExtremoAExtremoTests.setUp
    cli = e2e.CicloExtremoAExtremoTests.cli
    evaluar = e2e.CicloExtremoAExtremoTests.evaluar
    ronda1 = e2e.CicloExtremoAExtremoTests.ronda1
    integrador = e2e.CicloExtremoAExtremoTests.integrador
    conversacion_nueva = e2e.CicloExtremoAExtremoTests.conversacion_nueva
    ronda2 = e2e.CicloExtremoAExtremoTests.ronda2
    preparar = e2e.CicloExtremoAExtremoTests.preparar
    campo = e2e.CicloExtremoAExtremoTests.__dict__["campo"]
    por_ruta = e2e.CicloExtremoAExtremoTests.__dict__["por_ruta"]

    def test_h01_archivo_no_ascii_bloquea_en_la_ronda_1_y_converge_tras_corregirlo(self):
        # La rama A añade un archivo con tilde y ñ que contiene una clave de ejemplo (regla de secretos, critical).
        commit(self.work, {RUTA_NO_ASCII: f'clave = "{CLAVE_EJEMPLO}"\n'}, "A agrega archivo no ASCII con clave")
        git(self.work, "push", "-q", "origin", "A")
        r1 = self.ronda1()
        secreto = next(f for f in r1["findings"] if f["evidence"][0]["path"] == RUTA_NO_ASCII)
        # H-01: la ruta real (no entrecomillada) y origen de la rama; bloquea.
        self.assertEqual(secreto["origen"], "rama")
        self.assertTrue(secreto["bloqueo"]["bloquea"])
        # El integrador retira la clave en el mismo archivo, sin tocar nada más.
        git(self.work, "pull", "-q", "origin", "A")
        fix = commit(self.work, {RUTA_NO_ASCII: 'clave = os.environ["CLAVE_EJEMPLO"]\n'}, "retira la clave del archivo no ASCII")
        git(self.work, "push", "-q", "origin", "A")
        cierre = self.integrador(r1)
        cierre["findings"].append({"id": secreto["id"], "status": "fixed", "commits": [fix], "files": [RUTA_NO_ASCII],
                                   "verification": "la clave ya no está en el archivo", "note": ""})
        ctx = self.conversacion_nueva(r1, cierre)
        r2, _ = self.ronda2(ctx, [FP, LIM])
        # Tras la corrección, el hallazgo desaparece y el archivo consta en la diferencia del ciclo.
        self.assertFalse([f for f in r2["findings"] if f["evidence"][0]["path"] == RUTA_NO_ASCII])
        self.assertIn(RUTA_NO_ASCII, r2["ciclo"]["diff_files"])
        self.assertEqual(common.verdict(r2["findings"], common.load_profile("default")), "APROBADO CON OBSERVACIONES")

    def test_h03_informativo_fuera_del_diff_no_se_pide_al_integrador(self):
        ctx = self.preparar()
        nuevo = agente("TRN-005", "util.py", 2, "    return sum(xs) * 1.12")
        r2, _ = self.ronda2(ctx, [FP, LIM, nuevo])
        self.assertEqual(self.por_ruta(r2, "util.py", "TRN-005")["bloqueo"],
                         {"bloquea": False, "motivo": "fuera_del_diff"})
        # El prompt del integrador de la ronda 2 no lo pide; el informe lo muestra como informativo.
        self.cli("render", self.run2_path)
        prompt = (Path(self.run2_path).parent / "prompt-integrador.md").read_text(encoding="utf-8")
        self.assertNotIn("util.py", prompt)
        self.assertNotIn("TRN-005", prompt)

    def test_h20_solo_heredados_dan_aprobado_sin_permiso_de_observaciones(self):
        # Rama L sin cambios respecto a main: todo lo que sale es heredado de la base.
        git(self.work, "checkout", "-q", "-b", "L", "main")
        git(self.work, "push", "-q", "origin", "L")
        git(self.work, "checkout", "-q", "main")
        clone = self.campo(self.cli("fetch", str(self.bare), "--ref", "L"), "Ruta")
        run_path = self.campo(self.cli("simulate", clone, "--base", "main", "--branch", "L", "--scan"), "archivo")
        self.evaluar(run_path, [])
        run = load_json(Path(run_path))
        self.assertTrue(run["findings"])
        self.assertTrue(all(f["bloqueo"]["motivo"] == "heredado" for f in run["findings"]))
        self.assertEqual(common.verdict(run["findings"], common.load_profile("default")), "APROBADO")
        # cleanup en simulación: sin --allow-observations y sin ramas que borrar.
        out = self.cli("cleanup", run_path, "--repo", clone)
        self.assertIn("Dictamen: APROBADO", out)


if __name__ == "__main__":
    e2e.unittest.main()
