"""Verifica que la suite no escribió en la carpeta persistente por defecto del sistema (se ejecuta el último)."""
import unittest
from pathlib import Path

import dlc_audit.common as common

DEFECTO = common.base_dlc_audit(env={})
EXISTIA_AL_CARGAR = DEFECTO.exists()


class AislamientoTests(unittest.TestCase):
    def test_nada_escribio_en_la_carpeta_por_defecto(self):
        self.assertTrue(EXISTIA_AL_CARGAR or not Path(DEFECTO).exists(),
                        f"la suite creó {DEFECTO}: alguna prueba no fijó DLC_AUDIT_WORKDIR")


if __name__ == "__main__":
    unittest.main()
