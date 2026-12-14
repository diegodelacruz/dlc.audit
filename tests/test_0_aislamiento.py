"""Aislamiento global de la suite. discover carga este módulo primero (orden alfabético).

- Antes de tocar el entorno, calcula la carpeta por defecto REAL (la del usuario) y guarda una instantánea de su
  contenido (rutas, tamaños y mtime). test_zz_aislamiento.py compara al final.
- Fija DLC_AUDIT_WORKDIR y redirige HOME, USERPROFILE, XDG_STATE_HOME y LOCALAPPDATA a carpetas temporales, de modo
  que incluso el valor por defecto caiga en una carpeta temporal.
"""
import os
import tempfile
from pathlib import Path

import dlc_audit.common as common


def instantanea(carpeta: Path):
    """Rutas, tamaños y mtime de una carpeta (None si no existe)."""
    carpeta = Path(carpeta)
    if not carpeta.exists():
        return None
    return [(p.relative_to(carpeta).as_posix(), p.stat().st_size, p.stat().st_mtime_ns, p.is_dir())
            for p in sorted(carpeta.rglob("*"))]


_ENTORNO_ORIGINAL = {k: v for k, v in os.environ.items() if k != "DLC_AUDIT_WORKDIR"}
DEFECTO_REAL = common.base_dlc_audit(env=_ENTORNO_ORIGINAL)
INSTANTANEA_INICIAL = instantanea(DEFECTO_REAL)

_TMP = Path(tempfile.mkdtemp(prefix="dlc-audit-suite-"))
_ENTORNO_SUITE = {
    "HOME": str(_TMP / "home"),
    "USERPROFILE": str(_TMP / "home"),
    "XDG_STATE_HOME": str(_TMP / "estado"),
    "LOCALAPPDATA": str(_TMP / "local"),
    "DLC_AUDIT_WORKDIR": str(_TMP / "base"),
}
os.environ.update(_ENTORNO_SUITE)
os.environ["DLC_AUDIT_SUITE_WORKDIR"] = _ENTORNO_SUITE["DLC_AUDIT_WORKDIR"]
