"""Verifica que la suite no escribió en la carpeta por defecto REAL del usuario (se ejecuta el último).
Compara rutas, tamaños y mtime contra la instantánea tomada antes de cambiar el entorno."""
import unittest

from tests import aislamiento
aislamiento.comprobar()


class AislamientoTests(unittest.TestCase):
    def test_la_carpeta_por_defecto_real_no_cambio(self):
        self.assertEqual(aislamiento.instantanea_actual(), aislamiento.instantanea_inicial(),
                         f"la suite modificó {aislamiento.defecto_real()}: alguna prueba no respeta el aislamiento")


if __name__ == "__main__":
    unittest.main()
