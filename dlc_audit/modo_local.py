"""Modo local (decisiones 20261214-modo-local-d01, d03, d04, d05 y L2 ajustada).

Audita una rama de un repositorio git local. Nunca escribe en el repositorio del usuario: lee commits y
referencias. La memoria del ciclo vive en la carpeta persistente (memoria.carpeta_ciclo).
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import common
from .common import ciclos_dir, ensure_outside_repo, utc_now
from .memoria import Bloqueo, carpeta_ciclo
from .gitops import SAFE_REF, GitError, rama_base_por_defecto
from .objetos import ObjetosError, cambios_sin_commit, identidad_repo


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, encoding="utf-8", errors="replace",
                          timeout=600, check=False)


def es_raiz(repo: Path) -> bool:
    out = _git(repo, "rev-parse", "--show-toplevel")
    return out.returncode == 0 and Path(out.stdout.strip()).resolve() == Path(repo).resolve()


def rama_del_checkout(repo: Path) -> str | None:
    """Rama con la que está el checkout del usuario; None si la cabeza está desacoplada."""
    out = _git(repo, "symbolic-ref", "-q", "--short", "HEAD")
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def commit_de_rama(repo: Path, rama: str) -> str:
    if not SAFE_REF.match(rama) or ".." in rama:
        raise GitError(f"Nombre de rama no válido: {rama!r}.")
    out = _git(repo, "rev-parse", "--verify", "-q", f"refs/heads/{rama}^{{commit}}")
    if out.returncode != 0:
        raise GitError(f"La rama local '{rama}' no existe en el repositorio.")
    return out.stdout.strip()


def ciclos_abiertos(identidad: str, rama: str) -> list[dict]:
    """Ciclos abiertos del mismo repositorio en otra rama (P12: una sola rama en ciclo a la vez)."""
    abiertos = []
    raiz = ciclos_dir()
    if not raiz.is_dir():
        return abiertos
    for archivo in sorted(raiz.glob("*/ciclo.json")):
        try:
            datos = json.loads(archivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if datos.get("identidad") == identidad and datos.get("estado") == "abierto" and datos.get("rama") != rama:
            abiertos.append({"rama": datos.get("rama"), "carpeta": str(archivo.parent)})
    return abiertos


def fetch_local(ruta: str, ref: str | None = None) -> dict:
    """Abre (o reanuda) el ciclo de una rama local. No clona, no hace checkout, no escribe en el repositorio."""
    repo = Path(ruta).expanduser().resolve()
    if not repo.is_dir() or not es_raiz(repo):
        raise GitError(f"{ruta} no es la raíz de un repositorio git.")
    rama = ref or rama_del_checkout(repo)
    if rama is None:
        raise GitError("La cabeza del repositorio está desacoplada: indique la rama con --ref.")
    revision = commit_de_rama(repo, rama)
    identidad = identidad_repo(repo)
    otros = ciclos_abiertos(identidad, rama)
    carpeta = carpeta_ciclo(identidad, rama)
    carpeta.mkdir(parents=True, exist_ok=True)
    with Bloqueo(carpeta):
        archivo = carpeta / "ciclo.json"
        datos = json.loads(archivo.read_text(encoding="utf-8")) if archivo.is_file() else {}
        if datos.get("estado") == "abandonado":
            raise GitError(f"El ciclo de la rama '{rama}' fue abandonado. Su memoria no se reanuda: purge --ciclo "
                           "(con la frase literal del usuario) la borra antes de volver a auditar la rama.")
        ahora = utc_now()
        datos.update({"estado": "abierto", "modo": "local", "rama": rama, "identidad": identidad, "ruta": str(repo),
                      "actualizado_utc": ahora})
        datos.setdefault("creado_utc", ahora)
        datos.setdefault("rondas", [])
        archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"modo": "local", "ruta": str(repo), "rama": rama, "revision": revision, "identidad": identidad,
            "carpeta": str(carpeta), "otros_ciclos": otros}


def estado_rama_auditada(repo: Path, rama: str) -> tuple[list[str], list[str]]:
    """L2 ajustada: solo importan los cambios del checkout si el checkout es la rama auditada.
    Devuelve (errores, avisos)."""
    if rama_del_checkout(repo) != rama:
        return [], []
    cambios = cambios_sin_commit(repo)
    rastreados = sorted(ruta for ruta, sin in cambios if not sin)
    sin_seguimiento = sorted(ruta for ruta, sin in cambios if sin)
    errores, avisos = [], []
    if rastreados:
        errores.append(f"Cambios sin commit en la rama auditada ({rama}): {', '.join(rastreados)}. "
                       "Haga commit y repita scan: el análisis audita solo lo commiteado.")
    if sin_seguimiento:
        avisos.append(f"Archivos sin seguimiento (no detienen el análisis, no se auditan): "
                      f"{', '.join(sin_seguimiento)}.")
    return errores, avisos


def preparar_scan_local(repo: Path, ref: str | None, base: str | None) -> dict:
    """Comprobaciones previas al escaneo local. Lanza GitError si no se puede auditar."""
    if not es_raiz(repo):
        raise GitError(f"{repo} no es la raíz de un repositorio git.")
    rama = ref or rama_del_checkout(repo)
    if rama is None:
        raise GitError("La cabeza del repositorio está desacoplada: indique la rama con --ref.")
    commit = commit_de_rama(repo, rama)
    if base is None:
        base = rama_base_por_defecto(repo)
        if base is None:
            raise GitError("Sin remoto no hay rama base por defecto: indique --base <rama-base> "
                           "(no se asume main ni master).")
    commit_de_rama(repo, base)
    atras = int(_git(repo, "rev-list", "--count", f"refs/heads/{rama}..refs/heads/{base}").stdout.strip() or 0)
    errores, avisos = estado_rama_auditada(repo, rama)
    return {"rama": rama, "base": base, "commit": commit, "behind": atras, "errores": errores, "avisos": avisos,
            "identidad": identidad_repo(repo)}


def carpeta_de(identidad: str, rama: str) -> Path:
    return carpeta_ciclo(identidad, rama)


def ruta_ronda(identidad: str, rama: str, run_id: str) -> Path:
    return ensure_outside_repo(carpeta_ciclo(identidad, rama) / "rondas" / run_id / "hallazgos.json")


def anotar_confirmacion_ciclo(carpeta: Path, accion: str, frase: str) -> None:
    """Confirmaciones del modo local: se guardan en el ciclo, nunca en el repositorio del usuario."""
    archivo = Path(carpeta) / "ciclo.json"
    datos = json.loads(archivo.read_text(encoding="utf-8")) if archivo.is_file() else {}
    datos.setdefault("confirmaciones_pendientes", []).append({"accion": accion, "frase": frase, "fecha": utc_now()})
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def consumir_confirmaciones_ciclo(carpeta: Path) -> list[dict]:
    archivo = Path(carpeta) / "ciclo.json"
    if not archivo.is_file():
        return []
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    pendientes = list(datos.pop("confirmaciones_pendientes", []))
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return pendientes


def _dentro_de_trabajo(ruta: Path) -> bool:
    try:
        Path(ruta).resolve().relative_to(common.workdir().resolve())
        return True
    except ValueError:
        return False


def ciclo_local_de(target: Path, rama: str | None) -> dict | None:
    """Ciclo local abierto de este repositorio y rama (o de la rama del checkout), o None."""
    try:
        identidad = identidad_repo(target)
    except ObjetosError:
        return None
    rama = rama or rama_del_checkout(target)
    if not rama:
        return None
    archivo = carpeta_ciclo(identidad, rama) / "ciclo.json"
    if not archivo.is_file():
        return None
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    if datos.get("modo") != "local" or datos.get("estado") != "abierto":
        return None
    if Path(datos.get("ruta", "")).resolve() != Path(target).resolve():
        return None
    return {**datos, "carpeta": str(archivo.parent), "identidad": identidad}


def derivar_modo(target: Path, ref: str | None) -> tuple[str, dict]:
    """El modo lo deriva la carpeta (decisión D-01, revisada por el responsable el 2026-12-14). Nunca lo declara el
    usuario ni el agente. Metadatos de origen en el .git del clon = remoto; sin ellos, fuera de workdir y con ciclo
    local abierto = local. Cualquier otra combinación es error."""
    target = Path(target)
    meta = common.leer_origen(target) if target.is_dir() else None
    ciclo = ciclo_local_de(target, ref) if target.is_dir() else None
    if meta is not None:
        if ciclo is not None:
            raise ValueError("el repositorio tiene metadatos de origen remoto y un ciclo local: no se puede auditar "
                             "como remoto ni como local; revise el repositorio.")
        if meta.get("modo") != "remoto":
            raise ValueError("metadatos de origen no válidos en la carpeta.")
        return "remoto", meta
    if ciclo is not None:
        return "local", ciclo
    if _dentro_de_trabajo(target):
        raise ValueError("carpeta de trabajo sin metadatos de origen: prepárela con fetch (remoto) o simulate; "
                         "no hay modo local dentro de la carpeta de trabajo.")
    raise ValueError(f"repositorio local sin ciclo abierto para {ref or 'la rama del checkout'}: "
                     "ejecute fetch <ruta> --ref <rama> primero.")
