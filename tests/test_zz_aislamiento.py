"""Verifica que la suite no escribió en la carpeta por defecto REAL del usuario (se ejecuta el último).
Compara rutas, tamaños y mtime contra la instantánea tomada al cargar, exista o no la carpeta antes."""
import unittest

import test_0_aislamiento as suite


class AislamientoTests(unittest.TestCase):
    def test_la_carpeta_por_defecto_real_no_cambio(self):
        final = suite.instantanea(suite.DEFECTO_REAL)
        self.assertEqual(final, suite.INSTANTANEA_INICIAL,
                         f"la suite modificó {suite.DEFECTO_REAL}: alguna prueba no respeta el aislamiento")


if __name__ == "__main__":
    unittest.main()
