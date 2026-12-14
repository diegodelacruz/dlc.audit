"""Lectura de un commit desde los objetos de git (decisión 20261214-modo-local-d02).

El análisis no lee el disco del clon: el manifiesto sale de `git ls-tree` y el contenido de
`git cat-file --batch`. El resultado depende solo del commit: los finales de línea, `core.autocrlf`,
las mayúsculas del sistema de archivos y los enlaces del disco no cambian nada.
"""
from __future__ import annotations

import fnmatch
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .common import texto_analizable

LS_RE = re.compile(rb"(\d{6}) (blob|tree|commit) ([0-9a-f]{40})\s+(\d+|-)\t(.*)", re.S)


class ObjetosError(RuntimeError):
    pass


def _git(repo: Path, args: list[str], entrada: bytes | None = None) -> bytes:
    proc = subprocess.run(["git", "-C", str(repo), "-c", "core.autocrlf=false", *args], input=entrada,
                          capture_output=True, timeout=600, check=False)
    if proc.returncode != 0:
        raise ObjetosError(f"git {args[0]} falló: {proc.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return proc.stdout


@dataclass(frozen=True)
class Entrada:
    ruta: str     # POSIX, UTF-8
    modo: str     # 100644, 100755 o 120000 (enlace simbólico)
    sha: str
    tamano: int


def manifiesto(repo: Path, commit: str) -> tuple[list[Entrada], list[str]]:
    """Archivos del commit (sin carpetas). Submódulos y rutas no UTF-8 van a las limitaciones."""
    salida = _git(repo, ["ls-tree", "-r", "-z", "-l", "--full-tree", commit])
    entradas, limitaciones = [], []
    for registro in salida.split(b"\0"):
        if not registro:
            continue
        m = LS_RE.fullmatch(registro)
        if not m:
            raise ObjetosError("salida de ls-tree no reconocida")
        modo, tipo, sha, tamano, ruta_b = m.groups()
        try:
            ruta = ruta_b.decode("utf-8")
        except UnicodeDecodeError:
            limitaciones.append(f"Ruta no UTF-8 en el commit ({ruta_b[:80]!r}): no se analiza.")
            continue
        if tipo == b"commit":
            limitaciones.append(f"Submódulo {ruta} no se analiza (no forma parte del commit).")
            continue
        if tipo == b"blob":
            entradas.append(Entrada(ruta, modo.decode(), sha.decode(), int(tamano)))
    return entradas, limitaciones


def contenidos(repo: Path, shas: list[str]) -> dict[str, bytes]:
    """Contenido crudo de cada objeto (un solo proceso `cat-file --batch`)."""
    unicos = list(dict.fromkeys(shas))
    if not unicos:
        return {}
    salida = _git(repo, ["cat-file", "--batch"], ("\n".join(unicos) + "\n").encode("ascii"))
    out, pos = {}, 0
    for sha in unicos:
        fin = salida.index(b"\n", pos)
        cabecera = salida[pos:fin].split(b" ")
        pos = fin + 1
        if len(cabecera) != 3 or cabecera[1] != b"blob":
            raise ObjetosError(f"objeto {sha} no disponible en el repositorio")
        tamano = int(cabecera[2])
        out[sha] = salida[pos:pos + tamano]
        pos += tamano + 1
    return out


def exportar(contenido_por_ruta: dict[str, bytes], destino: Path) -> Path:
    """Copia por blobs (decisión d02): los bytes exactos del commit, sin checkout ni filtros. Se rechazan dos rutas
    que solo difieren en mayúsculas: no se pueden representar a la vez en Windows y macOS."""
    vistas: dict[str, str] = {}
    for rel in sorted(contenido_por_ruta):
        clave = rel.casefold()
        if clave in vistas:
            raise ObjetosError(f"Rutas que solo difieren en mayúsculas ({vistas[clave]} y {rel}): no se exportan.")
        vistas[clave] = rel
    for rel, raw in contenido_por_ruta.items():
        ruta = destino.joinpath(*rel.split("/"))
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(raw)
    return destino


def texto_de(raw: bytes) -> str:
    """Texto del análisis: el único punto de decodificación está en common.texto_analizable (BOM UTF-8 y limitación UTF-16/UTF-32)."""
    return texto_analizable(raw)


def identidad_repo(repo: Path) -> str:
    """Identidad del repositorio (decisión C): el commit raíz menor en orden lexicográfico, entre todas las
    referencias. Dos clones del mismo repositorio comparten identidad y ciclos."""
    raices = _git(repo, ["rev-list", "--max-parents=0", "--all"]).decode("ascii").split()
    if not raices:
        raise ObjetosError("el repositorio no tiene commits: no tiene identidad")
    return min(raices)


def cambios_sin_commit(repo: Path) -> list[tuple[str, bool]]:
    """Archivos con cambios sin commit: (ruta, sin_seguimiento). Incluye modificados, borrados, en staging y nuevos."""
    registros = _git(repo, ["status", "--porcelain", "-z", "--untracked-files=all"]).split(b"\0")
    cambios, i = [], 0
    while i < len(registros):
        registro = registros[i]
        i += 1
        if not registro:
            continue
        estado, ruta = registro[:2], registro[3:]
        if estado[:1] in (b"R", b"C"):
            i += 1  # en renombrados, la ruta original va en el registro siguiente
        cambios.append((ruta.decode("utf-8", errors="replace"), estado == b"??"))
    return cambios


def excluida_carpeta(rel: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(rel + "/x", g) or fnmatch.fnmatchcase(rel, g.rstrip("/*")) for g in globs)


def excluido_archivo(rel: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(rel, g) for g in globs)


def recorrer(entradas: list[Entrada], globs: list[str]) -> tuple[list[str], dict[str, int], list[str]]:
    """Mismo orden y mismas exclusiones que el recorrido de disco (os.walk): en cada carpeta, primero los
    archivos y después las subcarpetas, con nombres ordenados. Los enlaces simbólicos cuentan como archivos."""
    raiz: tuple[list, dict] = ([], {})
    for e in entradas:
        *carpetas, nombre = e.ruta.split("/")
        nodo = raiz
        for c in carpetas:
            nodo = nodo[1].setdefault(c, ([], {}))
        nodo[0].append((nombre, e.tamano))
    files: list[str] = []
    sizes: dict[str, int] = {}
    excluidos: list[str] = []

    def visitar(nodo: tuple[list, dict], rel_dir: str) -> None:
        archivos, subcarpetas = nodo
        mantenidas = []
        for d in sorted(subcarpetas):
            rel = d if rel_dir == "" else f"{rel_dir}/{d}"
            if excluida_carpeta(rel, globs):
                excluidos.append(rel + "/")
            else:
                mantenidas.append(d)
        for nombre, tamano in sorted(archivos):
            rel = nombre if rel_dir == "" else f"{rel_dir}/{nombre}"
            if excluido_archivo(rel, globs):
                excluidos.append(rel)
                continue
            files.append(rel)
            sizes[rel] = tamano
        for d in mantenidas:
            visitar(subcarpetas[d], d if rel_dir == "" else f"{rel_dir}/{d}")

    visitar(raiz, "")
    return files, sizes, excluidos


def recorrer_commit(repo: Path, commit: str, globs: list[str]) -> tuple[list[str], dict[str, int], list[str], list[str]]:
    """(archivos, tamaños, excluidos, limitaciones) del commit, sin tocar el disco."""
    entradas, limitaciones = manifiesto(repo, commit)
    files, sizes, excluidos = recorrer(entradas, globs)
    return files, sizes, excluidos, limitaciones
