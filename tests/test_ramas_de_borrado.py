"""Ramas de borrar_arbol según la versión de Python: onerror (3.11) y onexc (3.12 o superior). La matriz de CI con
Python 3.11 ejecuta la rama onerror; la de 3.x, la onexc. Ambas se prueban aquí en cualquier sistema."""
from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import aislamiento
aislamiento.comprobar()

import dlc_audit.common as common  # noqa: E402


class RamasDeBorradoTests(unittest.TestCase):
    def test_el_manejador_quita_solo_lectura_y_reintenta(self):
        with tempfile.TemporaryDirectory() as tmp:
            fichero = Path(tmp) / "ro.txt"
            fichero.write_text("x\n", encoding="utf-8")
            fichero.chmod(stat.S_IREAD)
            visto = {}

            def borrar(ruta):
                visto["escribible"] = bool(os.stat(ruta).st_mode & stat.S_IWRITE)
                os.remove(ruta)

            common._quitar_solo_lectura(borrar, str(fichero), PermissionError("solo lectura"))
            self.assertTrue(visto["escribible"], "el reintento debe ocurrir con el bit de escritura restaurado")
            self.assertFalse(fichero.exists())

    def test_el_manejador_propaga_el_error_original_si_el_reintento_falla(self):
        error = PermissionError("bloqueado")
        with self.assertRaises(PermissionError):
            common._quitar_solo_lectura(mock.Mock(side_effect=PermissionError("otra vez")), "/no/existe", error)

    def test_borrar_arbol_usa_onerror_antes_de_3_12_y_onexc_despues(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            carpeta = raiz / "x"
            carpeta.mkdir()
            with mock.patch("dlc_audit.common.sys.version_info", (3, 11, 9)), \
                    mock.patch("dlc_audit.common.shutil.rmtree") as rm:
                common.borrar_arbol(carpeta, [raiz])
            self.assertIn("onerror", rm.call_args.kwargs)
            self.assertNotIn("onexc", rm.call_args.kwargs)
            otra = raiz / "y"
            otra.mkdir()
            with mock.patch("dlc_audit.common.sys.version_info", (3, 13, 0)), \
                    mock.patch("dlc_audit.common.shutil.rmtree") as rm:
                common.borrar_arbol(otra, [raiz])
            self.assertIn("onexc", rm.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
