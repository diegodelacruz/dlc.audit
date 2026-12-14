"""Aislamiento global de la suite. Se carga antes que el resto de módulos (orden alfabético de discover): fija
DLC_AUDIT_WORKDIR en una carpeta temporal para todas las pruebas. Ver test_zz_aislamiento.py."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="dlc-audit-suite-")
os.environ["DLC_AUDIT_WORKDIR"] = os.path.join(_TMP, "base")
