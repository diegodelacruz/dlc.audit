"""H-04 (Q6 y P4): el prompt de merge es inmutable (sin marcadores <...>), no ordena borrar la rama integrada y
borra las ramas y worktrees del ciclo con nombres literales, tomados de la cadena de rondas del run."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import unittest

from apoyo_ciclo import run_sintetico
from dlc_audit.render import PLACEHOLDER_RE, render_merge_prompt


class MergeSinHuecosTests(unittest.TestCase):
    def setUp(self):
        self.run = run_sintetico([], round_no=2)
        self.run["ciclo"] = {"cadena": ["20261210T100000Z-ficticio", self.run["run_id"]]}
        self.text = render_merge_prompt(self.run, "A", "main")

    def test_sin_marcadores_de_hueco(self):
        self.assertIsNone(PLACEHOLDER_RE.search(self.text), PLACEHOLDER_RE.search(self.text) and
                          PLACEHOLDER_RE.search(self.text).group(0))

    def test_no_ordena_borrar_la_rama_integrada(self):
        self.assertNotIn("git push origin --delete", self.text)
        self.assertIn("No borres la rama", self.text)

    def test_borra_ramas_y_worktrees_del_ciclo_con_nombres_literales(self):
        for rid in self.run["ciclo"]["cadena"]:
            sello = rid.split("-")[0]
            self.assertIn(f"git branch -D audit/{rid}", self.text)
            self.assertIn(f"git worktree remove --force ../audit-{sello}", self.text)

    def test_cadena_con_datos_extranos_se_ignora(self):
        self.run["ciclo"] = {"cadena": ["bien-ficticio", "x; rm -rf /"]}
        text = render_merge_prompt(self.run, "A", "main")
        self.assertNotIn("rm -rf", text)


if __name__ == "__main__":
    unittest.main()
