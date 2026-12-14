"""H-10: las credenciales de una URL se quitan en cualquier parte del texto, no solo al inicio."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import unittest

from dlc_audit.common import sanitize_url


class SaneadoUrlTests(unittest.TestCase):
    def test_quita_credenciales_en_mitad_de_un_mensaje_de_git(self):
        msg = ("fatal: unable to access 'https://usuario:TOKEN123@github.com/x/y.git/': "
               "The requested URL returned error: 403")
        out = sanitize_url(msg)
        self.assertNotIn("TOKEN123", out)
        self.assertNotIn("usuario:", out)
        self.assertIn("https://github.com/x/y.git/", out)

    def test_varias_lineas_y_urls(self):
        msg = "a https://u:t1@h1.com/x\nb ssh://u2:t2@h2.com/y\n"
        out = sanitize_url(msg)
        self.assertNotIn("t1", out)
        self.assertNotIn("t2", out)

    def test_urls_sin_credenciales_no_cambian(self):
        for url in ("https://github.com/x/y.git", "git@github.com:x/y.git", "ruta/local"):
            with self.subTest(url=url):
                self.assertEqual(sanitize_url(url), url)


if __name__ == "__main__":
    unittest.main()
