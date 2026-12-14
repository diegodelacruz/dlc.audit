"""Q5 (ajuste 2026-12-14): la frase de `fetch --allow-open-cycle` no queda solo impresa. Se guarda en el clon (.git/,
dentro del workdir) y el siguiente run la incorpora a sus confirmaciones con fecha UTC, una sola vez."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from apoyo_ciclo import remoto_con_rama
from dlc_audit.__main__ import main


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()

FRASE = "Acepto ver el ciclo abierto de otra rama"


def cli(*args: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), mock.patch("dlc_audit.ciclo.auditor_errors", return_value=[], create=True):
        code = main(list(args))
    return code, buf.getvalue()


class FetchConfirmacionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)
        _, self.bare = remoto_con_rama(self.base)

    def clon_con_confirmacion(self) -> Path:
        code, out = cli("fetch", str(self.bare), "--ref", "A", "--allow-open-cycle", "--confirmacion", FRASE)
        self.assertEqual(code, 0, out)
        return Path([l.split(": ", 1)[1] for l in out.splitlines() if l.startswith("Ruta:")][0])

    def test_fetch_guarda_la_frase_en_el_clon_y_no_en_el_arbol(self):
        clon = self.clon_con_confirmacion()
        pendiente = clon / ".git" / "dlc-audit-confirmaciones.json"
        self.assertTrue(pendiente.is_file())
        entrada = json.loads(pendiente.read_text(encoding="utf-8"))[0]
        self.assertEqual(entrada["frase"], FRASE)
        self.assertEqual(entrada["accion"], "fetch --allow-open-cycle")
        self.assertTrue(entrada["fecha"].endswith("Z"))
        estado = subprocess.run(["git", "-C", str(clon), "status", "--porcelain"], capture_output=True, text=True).stdout
        self.assertEqual(estado.strip(), "")  # el árbol de trabajo sigue limpio: el archivo vive en .git/

    def test_el_siguiente_scan_la_incorpora_una_sola_vez(self):
        clon = self.clon_con_confirmacion()
        code, out = cli("scan", str(clon), "--ref", "A")
        self.assertEqual(code, 0, out)
        archivo = Path([l.split(": ", 1)[1] for l in out.splitlines() if l.startswith("Archivo:")][0])
        run = json.loads(archivo.read_text(encoding="utf-8"))
        incorporadas = [c for c in run["confirmaciones"] if c["accion"] == "fetch --allow-open-cycle"]
        self.assertEqual(len(incorporadas), 1)
        self.assertEqual(incorporadas[0]["frase"], FRASE)
        self.assertTrue(incorporadas[0]["fecha"].endswith("Z"))
        self.assertFalse((clon / ".git" / "dlc-audit-confirmaciones.json").exists())
        # Un segundo run no la repite.
        code, out = cli("scan", str(clon), "--ref", "A")
        archivo2 = Path([l.split(": ", 1)[1] for l in out.splitlines() if l.startswith("Archivo:")][0])
        run2 = json.loads(archivo2.read_text(encoding="utf-8"))
        self.assertEqual([c for c in run2["confirmaciones"] if c["accion"] == "fetch --allow-open-cycle"], [])


if __name__ == "__main__":
    unittest.main()
