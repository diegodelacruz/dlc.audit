"""L7 (decisión 20261214-modo-local-d12): en remoto, las ramas que no se pueden borrar se listan para borrado manual
con su enlace; el cierre no se bloquea por eso."""
from __future__ import annotations

import unittest

from tests import aislamiento
aislamiento.comprobar()

import dlc_audit.ciclo as ciclo  # noqa: E402


class EnlaceDeRamasTests(unittest.TestCase):
    def test_https_y_ssh_dan_el_enlace_de_ramas(self):
        esperado = "https://github.com/diegodelacruz/dlc.audit/branches"
        for url in ["https://github.com/diegodelacruz/dlc.audit.git", "https://github.com/diegodelacruz/dlc.audit",
                    "git@github.com:diegodelacruz/dlc.audit.git", "ssh://git@github.com/diegodelacruz/dlc.audit.git"]:
            with self.subTest(url=url):
                self.assertEqual(ciclo.enlace_ramas(url), esperado)

    def test_credenciales_no_aparecen_en_el_enlace(self):
        enlace = ciclo.enlace_ramas("https://usuario:token123@github.com/owner/repo.git")
        self.assertEqual(enlace, "https://github.com/owner/repo/branches")
        self.assertNotIn("token123", enlace)

    def test_remoto_que_no_es_github_no_tiene_enlace(self):
        self.assertIsNone(ciclo.enlace_ramas("/home/u/origen.git"))
        self.assertIsNone(ciclo.enlace_ramas("https://gitlab.example.invalid/a/b.git"))


if __name__ == "__main__":
    unittest.main()
