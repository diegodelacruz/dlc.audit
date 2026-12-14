"""H-14: la comprobación de marcadores sin rellenar se hace sobre la PLANTILLA, no sobre el texto inyectado. Un título
de hallazgo con "<meta charset>" es dato y no impide generar el prompt."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import unittest

from apoyo_ciclo import hallazgo, run_sintetico
from dlc_audit.render import render_revision_prompt


class PlantillaTests(unittest.TestCase):
    def test_titulo_con_angulos_no_impide_generar_el_prompt(self):
        f = hallazgo("PYT-002-aaaaaaaaaa", "a.py")
        f["title"] = "Falta <meta charset>"
        run = run_sintetico([f])
        text = render_revision_prompt(run, "https://ejemplo.invalido/repo.git", "main")
        self.assertIn("Falta <meta charset>", text)

    def test_plantilla_con_marcador_sin_rellenar_sigue_fallando(self):
        from unittest import mock
        from string import Template
        with mock.patch("dlc_audit.render._template",
                        return_value=Template("ok $url $ref $run_id $revision $findings_list <ruta>")):
            with self.assertRaises(ValueError):
                render_revision_prompt(run_sintetico([]), "https://ejemplo.invalido/repo.git", "main")


if __name__ == "__main__":
    unittest.main()
