"""Aislamiento de las pruebas, independiente del orden de carga.

Se aplica al importar este módulo, una sola vez (una marca en el entorno evita repetirlo si el módulo se carga
con dos nombres). Todo módulo de prueba lo importa con `from tests import aislamiento`:
- fija DLC_AUDIT_WORKDIR en una carpeta temporal;
- redirige HOME, USERPROFILE, XDG_STATE_HOME y LOCALAPPDATA a carpetas temporales, de modo que incluso el valor
  por defecto caiga en una carpeta temporal;
- guarda la carpeta por defecto REAL del usuario y una instantánea de su contenido, para que test_zz_aislamiento
  compruebe que la suite no la modificó.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

_MARCA = "DLC_AUDIT_AISLAMIENTO"
_SUITE_KEY = "DLC_AUDIT_SUITE_WORKDIR"
_DEFECTO_KEY = "DLC_AUDIT_DEFECTO_REAL"
_SNAPSHOT_KEY = "DLC_AUDIT_SNAPSHOT_FILE"


def _instantanea(carpeta: Path):
    """Rutas, tamaños y mtime de una carpeta (None si no existe). Normalizada a listas para comparar."""
    carpeta = Path(carpeta)
    if not carpeta.exists():
        return None
    return [[p.relative_to(carpeta).as_posix(), p.stat().st_size, p.stat().st_mtime_ns, p.is_dir()]
            for p in sorted(carpeta.rglob("*"))]


def _aplicar() -> None:
    if os.environ.get(_MARCA) == "1":
        return
    import dlc_audit.common as common  # noqa: WPS433 (import local a propósito: el entorno aún es el original)

    original = {k: v for k, v in os.environ.items() if k != "DLC_AUDIT_WORKDIR"}
    defecto = common.base_dlc_audit(env=original)
    tmp = Path(tempfile.mkdtemp(prefix="dlc-audit-suite-"))
    entorno = {
        "HOME": str(tmp / "home"),
        "USERPROFILE": str(tmp / "home"),
        "XDG_STATE_HOME": str(tmp / "estado"),
        "LOCALAPPDATA": str(tmp / "local"),
        "DLC_AUDIT_WORKDIR": str(tmp / "base"),
    }
    # Configuración de git de la suite: sin configuración del sistema y con core.autocrlf=false, para que los
    # resultados no dependan de los runners (Windows suele tener autocrlf=true en el sistema).
    git_global = tmp / "gitconfig"
    git_global.write_text("[core]\n\tautocrlf = false\n\tsafecrlf = false\n", encoding="utf-8")
    entorno["GIT_CONFIG_NOSYSTEM"] = "1"
    entorno["GIT_CONFIG_GLOBAL"] = str(git_global)
    snapshot = tmp.parent / f"{tmp.name}-snapshot.json"
    snapshot.write_text(json.dumps(_instantanea(defecto)), encoding="utf-8")  # ANTES de cambiar nada
    os.environ.update(entorno)
    os.environ[_SUITE_KEY] = entorno["DLC_AUDIT_WORKDIR"]
    os.environ[_DEFECTO_KEY] = str(defecto)
    os.environ[_SNAPSHOT_KEY] = str(snapshot)
    os.environ[_MARCA] = "1"


_aplicar()


def restaurar_workdir() -> None:
    """Las pruebas no deben quitar DLC_AUDIT_WORKDIR: esto devuelve el valor de la suite."""
    valor = os.environ.get(_SUITE_KEY)
    if valor is None:
        os.environ.pop("DLC_AUDIT_WORKDIR", None)
    else:
        os.environ["DLC_AUDIT_WORKDIR"] = valor


def defecto_real() -> Path:
    return Path(os.environ[_DEFECTO_KEY])


def instantanea_inicial():
    return json.loads(Path(os.environ[_SNAPSHOT_KEY]).read_text(encoding="utf-8"))


def instantanea_actual():
    return _instantanea(defecto_real())


def comprobar() -> None:
    """Cada módulo de prueba la llama al cargarse: falla si el aislamiento no está activo."""
    if os.environ.get(_MARCA) != "1" or os.environ.get("DLC_AUDIT_WORKDIR") != os.environ.get(_SUITE_KEY):
        raise RuntimeError("aislamiento no activo: importe tests.aislamiento antes que dlc_audit")
