"""H-06 (decisión Q5): decide, cleanup --delete, cleanup --abandoned --delete y los --allow-* exigen una frase
literal del usuario (--confirmacion). El código no puede verificar que la frase sea del usuario: queda registrada."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import tempfile
import unittest
from pathlib import Path

from apoyo_ciclo import hallazgo, run_sintetico
from dlc_audit.common import exigir_confirmacion, save_json
from dlc_audit.gitops import GitError, cleanup, cleanup_abandoned
from dlc_audit import memoria


class ConfirmacionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        run = run_sintetico([hallazgo("PYT-002-aaaaaaaaaa", "app.py", severity="low")])
        self.baseline = self.dir / "hallazgos.json"
        save_json(self.baseline, run)

    def test_frase_vacia_o_de_plantilla_se_rechaza(self):
        for frase in (None, "", "   ", "ok", "<frase del usuario>"):
            with self.subTest(frase=frase):
                with self.assertRaises(ValueError):
                    exigir_confirmacion(frase)

    def test_frase_literal_se_normaliza_y_acepta(self):
        self.assertEqual(exigir_confirmacion("  Sí, lo apruebo  "), "Sí, lo apruebo")

    def test_decide_sin_confirmacion_no_registra(self):
        with self.assertRaises(ValueError):
            memoria.registrar(self.baseline, "PYT-002-aaaaaaaaaa", "limitacion", "motivo", "Diego")
        self.assertEqual(memoria.cargar(self.dir), [])

    def test_decide_guarda_la_frase_junto_a_aprobado_por(self):
        entry = memoria.registrar(self.baseline, "PYT-002-aaaaaaaaaa", "limitacion", "motivo", "Diego",
                                  confirmacion="Acepto esta limitación")
        self.assertEqual(entry["confirmacion"], "Acepto esta limitación")
        self.assertEqual(memoria.cargar(self.dir)[0]["confirmacion"], "Acepto esta limitación")

    def test_borrado_del_ciclo_sin_confirmacion_no_hace_nada(self):
        with self.assertRaises(GitError) as ctx:
            cleanup(self.dir, {}, delete=True, confirmacion=None)
        self.assertIn("confirmación", str(ctx.exception))

    def test_borrado_abandonadas_sin_confirmacion_no_hace_nada(self):
        # La comprobación va antes que cualquier operación git: el mensaje debe nombrar la frase, no un error de git.
        with self.assertRaises(GitError) as ctx:
            cleanup_abandoned(self.dir, "main", None, delete=True, confirmed=["audit/x"], confirmacion=None)
        self.assertIn("confirmación", str(ctx.exception))

    def test_informe_muestra_la_frase_junto_a_aprobado_por_y_fecha(self):
        from dlc_audit.render import render_prompts, render_report
        from dlc_audit.memoria import confirmacion_entry
        run = run_sintetico([hallazgo("PYT-002-aaaaaaaaaa", "app.py", severity="low")])
        run["executive_summary"], run["limitations"] = "r", ["l"]
        run["confirmaciones"] = [confirmacion_entry("simulate --allow-behind", "Acepto auditar la rama atrasada")]
        decision = {"huella": "PYT-002-aaaaaaaaaa", "tipo": "limitacion", "approved_by": "Diego",
                    "approved_at": "2026-12-10T09:00:00Z", "confirmacion": "Acepto esta limitación", "motivo": "m"}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            index = render_prompts(run, out)
            text = render_report(run, out, index, decisiones=[decision]).read_text(encoding="utf-8")
        self.assertIn("## Confirmaciones del usuario", text)
        self.assertIn("Acepto esta limitación", text)
        self.assertIn("Diego", text)
        self.assertIn("2026-12-10T09:00:00Z", text)
        self.assertIn("Acepto auditar la rama atrasada", text)


if __name__ == "__main__":
    unittest.main()
