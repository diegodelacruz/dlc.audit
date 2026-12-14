"""Memoria del ciclo (P4): falsos positivos y limitaciones aprobadas por el usuario y registradas por el auditor.

Decisión: docs/decisiones/20261210-memoria-del-ciclo-y-aprobaciones.md.

- El archivo `decisiones.json` vive junto a `hallazgos.json` en el directorio de trabajo y se publica en
  `.audit/<run_id>/decisiones.json` de la rama de auditoría. Nunca en este repositorio (regla 1).
- La clave es la huella completa del hallazgo (su `id`): un caso nuevo de la misma regla no se silencia.
- `MemoriaCiclo` es la interfaz reemplazable: hoy se lee de la rama `audit/<run_id>`; el futuro modo local podrá
  guardarla en una carpeta implementando la misma interfaz.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
from pathlib import Path

from .common import ciclos_dir, ensure_outside_repo, exigir_confirmacion, load_json, load_profile, save_json, utc_now, utc_now_us


FILE = "decisiones.json"
TIPOS = ("falso_positivo", "limitacion")
SCHEMA = "1.0"


def cargar(run_dir: Path) -> list[dict]:
    """Decisiones guardadas junto a un run (lista vacía si no hay)."""
    path = Path(run_dir) / FILE
    if not path.is_file():
        return []
    data = load_json(path)
    return list(data.get("decisiones", [])) if isinstance(data, dict) else []


def _leer(run_dir: Path) -> dict:
    path = Path(run_dir) / FILE
    data = load_json(path) if path.is_file() else {}
    return data if isinstance(data, dict) else {}


def guardar(run_dir: Path, decisiones: list[dict]) -> Path:
    path = Path(run_dir) / FILE
    save_json(path, {"schema_version": SCHEMA, "decisiones": decisiones,
                     "confirmaciones": _leer(run_dir).get("confirmaciones", [])})
    return path


def confirmacion_entry(accion: str, frase: str, now: str | None = None) -> dict:
    return {"accion": accion, "frase": frase, "fecha": now or utc_now()}


PENDIENTES = "dlc-audit-confirmaciones.json"


def guardar_pendiente(clon: Path, accion: str, frase: str, now: str | None = None) -> dict:
    """Q5 (ajuste 2026-12-14): una confirmación de `fetch` no tiene run todavía. Se guarda en `.git/` del clon, fuera
    del árbol de trabajo (no ensucia git status) y dentro del workdir, para que la incorpore el siguiente run."""
    path = Path(clon) / ".git" / PENDIENTES
    previas = load_json(path) if path.is_file() else []
    entry = confirmacion_entry(accion, frase, now)
    save_json(path, [*previas, entry])
    return entry


def consumir_pendientes(clon: Path) -> list[dict]:
    """Devuelve las confirmaciones pendientes del clon y elimina el archivo (quedan en el run que las incorpora)."""
    path = Path(clon) / ".git" / PENDIENTES
    if not path.is_file():
        return []
    data = load_json(path)
    path.unlink()
    return list(data) if isinstance(data, list) else []


def anotar_confirmacion(run_dir: Path, accion: str, frase: str, now: str | None = None) -> dict:
    """H-06 (Q5): guarda la frase literal de una confirmación que no es una decisión (borrado, --allow-*)."""
    data = _leer(run_dir)
    entry = {"accion": accion, "frase": frase, "fecha": now or utc_now()}
    save_json(Path(run_dir) / FILE, {"schema_version": SCHEMA, "decisiones": list(data.get("decisiones", [])),
                                     "confirmaciones": list(data.get("confirmaciones", [])) + [entry]})
    return entry


def _merge(a: list[dict], b: list[dict]) -> list[dict]:
    """Une dos listas por huella; ante dos decisiones de la misma huella prevalece la más reciente (`b`)."""
    out = {d["huella"]: d for d in a if d.get("huella")}
    out.update({d["huella"]: d for d in b if d.get("huella")})
    return list(out.values())


def heredar(baseline_path: Path, run_dir: Path) -> list[dict]:
    """Copia al run nuevo las decisiones del baseline (incluidas las registradas con `decide` en esta ronda)."""
    data = _merge(cargar(Path(run_dir)), cargar(Path(baseline_path).parent))
    if data:
        guardar(Path(run_dir), data)
    return data


CONFIRMO_GRAVE_ERROR = ("{fid} es un hallazgo grave ({sev}, {conf}; approval.always_block). Marcarlo como falso "
                        "positivo exige --confirmo-grave, y solo puede usarse con la confirmación literal del usuario "
                        "en la conversación para este hallazgo concreto. Pregúnteselo explícitamente antes de repetir.")


def _exigir_confirmacion_grave(finding: dict, tipo: str, profile: dict, confirmo_grave: bool) -> None:
    """Salvaguarda: un falso positivo sobre un hallazgo de always_block no se registra sin --confirmo-grave
    (decisión 20261210-memoria-del-ciclo-y-aprobaciones, punto 10)."""
    from .bloqueo import always_blocks
    if tipo == "falso_positivo" and always_blocks(finding, profile) and not confirmo_grave:
        raise ValueError(CONFIRMO_GRAVE_ERROR.format(fid=finding["id"], sev=finding["severity"],
                                                     conf=finding["confidence"]))


def registrar(baseline_path: Path, finding_id: str, tipo: str, motivo: str, approved_by: str,
              profile: dict | None = None, now: str | None = None, confirmo_grave: bool = False,
              confirmacion: str | None = None) -> dict:
    """Registra una decisión del usuario sobre un hallazgo del baseline. `approved_at` lo calcula el código (P8)."""
    from .bloqueo import limitation_rejection
    confirmacion = exigir_confirmacion(confirmacion)
    if tipo not in TIPOS:
        raise ValueError(f"tipo inválido ({tipo!r}); use {', '.join(TIPOS)}.")
    if not str(motivo).strip():
        raise ValueError("la decisión requiere un motivo.")
    if not str(approved_by).strip():
        raise ValueError("la decisión requiere quién la aprobó (approved_by).")
    baseline = load_json(Path(baseline_path))
    finding = next((f for f in baseline["findings"] if f.get("id") == finding_id), None)
    if finding is None:
        raise ValueError(f"{finding_id} no existe en el baseline {baseline.get('run_id')}.")
    profile = profile or load_profile(baseline["profile"]["name"])
    if tipo == "limitacion":
        why = limitation_rejection(finding, profile)
        if why:
            raise ValueError(f"{finding_id}: {why}.")
    _exigir_confirmacion_grave(finding, tipo, profile, confirmo_grave)
    entry = {"huella": finding_id, "rule_id": finding["rule_id"], "path": finding["evidence"][0]["path"],
             "tipo": tipo, "motivo": str(motivo).strip(), "approved_by": str(approved_by).strip(),
             "approved_at": now or utc_now_us(), "run_id": baseline["run_id"], "confirmacion": confirmacion,
             **({"confirmo_grave": True} if confirmo_grave and tipo == "falso_positivo" else {}),
             **evidencia_aprobada(finding)}
    run_dir = Path(baseline_path).parent
    guardar(run_dir, _merge(cargar(run_dir), [entry]))
    return entry


def evidencia_aprobada(finding: dict) -> dict:
    """Caso e: la decisión guarda la primera evidencia y TODAS las ocurrencias aprobadas (línea y `key`).

    Las ocurrencias salen de `occurrences` y, además, de cada línea del extracto de la primera evidencia."""
    from .bloqueo import claves_de
    ev = dict(finding["evidence"][0])
    occ = {o["line"]: o.get("key") for o in finding.get("occurrences") or [] if isinstance(o, dict)}
    for line, key in claves_de(finding, por_linea=True):
        occ.setdefault(line, key)
    return {"evidence": ev, "occurrences": [{"line": n, "key": occ[n]} for n in sorted(occ)]}


def extender(run_path: Path, finding_id: str, huella: str, approved_by: str, motivo: str | None = None,
             now: str | None = None, confirmo_grave: bool = False, confirmacion: str | None = None) -> dict:
    """Caso e, punto 3: el usuario extiende, en la misma conversación, una decisión vigente a un hallazgo de la
    ronda actual que coincide con ella solo por regla y ruta. La extensión vale ya en esta ronda (excepción
    acotada de approved_at < started_at; decisión 20261210-decision-por-huella-y-extracto-distinto)."""
    from .bloqueo import decisiones_validas, limitation_rejection
    confirmacion = exigir_confirmacion(confirmacion)
    if not str(approved_by).strip():
        raise ValueError("la decisión requiere quién la aprobó (approved_by).")
    run = load_json(Path(run_path))
    run_dir = Path(run_path).parent
    finding = next((f for f in run["findings"] if f.get("id") == finding_id), None)
    if finding is None:
        raise ValueError(f"{finding_id} no existe en el run {run.get('run_id')}.")
    original = decisiones_validas(cargar(run_dir), run.get("started_at")).get(huella)
    if original is None:
        raise ValueError(f"no hay una decisión vigente para {huella} en este run (debe ser anterior a la ronda).")
    if (original["rule_id"], original["path"]) != (finding["rule_id"], finding["evidence"][0]["path"]):
        raise ValueError(f"{finding_id} no coincide en regla y ruta con la decisión {huella}.")
    profile = load_profile(run["profile"]["name"])
    if original["tipo"] == "limitacion":
        why = limitation_rejection(finding, profile)
        if why:
            raise ValueError(f"{finding_id}: {why}.")
    _exigir_confirmacion_grave(finding, original["tipo"], profile, confirmo_grave)
    entry = {"huella": finding_id, "rule_id": finding["rule_id"], "path": finding["evidence"][0]["path"],
             "tipo": original["tipo"], "motivo": str(motivo or original["motivo"]).strip(),
             "approved_by": str(approved_by).strip(), "approved_at": now or utc_now_us(), "run_id": run["run_id"],
             "extiende": huella, "confirmacion": confirmacion,
             **({"confirmo_grave": True} if confirmo_grave and original["tipo"] == "falso_positivo" else {}),
             **evidencia_aprobada(finding)}
    guardar(run_dir, _merge(cargar(run_dir), [entry]))
    return entry


class MemoriaCiclo:
    """Interfaz reemplazable de la memoria del ciclo."""

    def leer(self, run_id: str) -> list[dict]:
        """Decisiones registradas en la ronda `run_id`."""
        raise NotImplementedError

    def descargar(self, run_id: str, dest_dir: Path) -> Path:
        """Deja en `dest_dir` el `hallazgos.json` (baseline) y el `decisiones.json` de la ronda. Devuelve la ruta
        del baseline."""
        raise NotImplementedError


class MemoriaRamaAuditoria(MemoriaCiclo):
    """Modo remoto: la memoria se lee de la rama `audit/<run_id>` del clon del repositorio auditado."""

    def __init__(self, repo: Path):
        self.repo = Path(repo)

    def _show(self, run_id: str, name: str) -> str | None:
        from .gitops import RUN_ID_RE, _run
        if not RUN_ID_RE.match(run_id):
            raise ValueError(f"run_id no válido: {run_id[:60]!r}")
        proc = _run(["show", f"origin/audit/{run_id}:.audit/{run_id}/{name}"], cwd=self.repo, check=False)
        return proc.stdout if proc.returncode == 0 else None

    def leer(self, run_id: str) -> list[dict]:
        text = self._show(run_id, FILE)
        if not text:
            return []
        data = json.loads(text)
        return list(data.get("decisiones", [])) if isinstance(data, dict) else []

    def descargar(self, run_id: str, dest_dir: Path) -> Path:
        text = self._show(run_id, "hallazgos.json")
        if text is None:
            raise ValueError(f"No existe la rama audit/{run_id} con su hallazgos.json en el remoto "
                             "(ejecute fetch antes; sin rama publicada no hay baseline).")
        dest = Path(dest_dir) / "hallazgos.json"
        save_json(dest, json.loads(text))
        guardar(Path(dest_dir), self.leer(run_id))
        return dest


class BloqueoError(RuntimeError):
    """El ciclo está bloqueado por otro proceso (o quedó un bloqueo huérfano)."""


def clave_ciclo(identidad: str, rama: str) -> str:
    """Clave del ciclo: identidad del repositorio + rama, sin depender de la ruta (decisión d04)."""
    return hashlib.sha1(f"{identidad}\n{rama}".encode("utf-8")).hexdigest()[:16]


def carpeta_ciclo(identidad: str, rama: str) -> Path:
    return ensure_outside_repo(ciclos_dir() / clave_ciclo(identidad, rama))


def _leer_bloqueo(ruta: Path) -> dict:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


class Bloqueo:
    """ciclo.lock con creación exclusiva (decisión A). Nunca se libera solo: un bloqueo huérfano se informa y
    solo se libera con la frase literal del usuario (`ciclo liberar`)."""
    NOMBRE = "ciclo.lock"

    def __init__(self, carpeta: Path):
        self.carpeta = Path(carpeta)
        self.ruta = self.carpeta / self.NOMBRE
        self._propio = False

    def tomar(self) -> None:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self.ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            datos = _leer_bloqueo(self.ruta)
            raise BloqueoError(
                f"El ciclo está bloqueado por el proceso {datos.get('pid', '?')} en el equipo {datos.get('host', '?')} "
                f"desde {datos.get('fecha', '?')} (UTC). Si ese proceso ya no existe, pida la confirmación del usuario y "
                f"libere con: ciclo liberar {self.carpeta.name} --confirmacion \"<frase literal del usuario>\".")
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"pid": os.getpid(), "host": socket.gethostname(), "fecha": utc_now()}, fh)
        self._propio = True

    def liberar(self, frase: str) -> None:
        exigir_confirmacion(frase)  # ValueError si no es una frase literal
        if self.ruta.exists():
            self.ruta.unlink()
        self._propio = False

    def __enter__(self):
        self.tomar()
        return self

    def __exit__(self, *_exc) -> None:
        if self._propio and self.ruta.exists():
            self.ruta.unlink()
        self._propio = False


class MemoriaCarpetaCiclo(MemoriaCiclo):
    """Modo local: la memoria vive en `<ciclo>/rondas/<run_id>/` (decisión d04), no en una rama."""

    def __init__(self, carpeta: Path):
        self.carpeta = Path(carpeta)

    def _ronda(self, run_id: str) -> Path:
        if not re.fullmatch(r"[\w.-]+", run_id or ""):
            raise ValueError(f"run_id no válido: {str(run_id)[:60]!r}")
        return self.carpeta / "rondas" / run_id

    def guardar_ronda(self, run_id: str, hallazgos: dict, decisiones: list[dict]) -> Path:
        ronda = self._ronda(run_id)
        save_json(ronda / "hallazgos.json", hallazgos)
        guardar(ronda, decisiones)
        return ronda

    def leer(self, run_id: str) -> list[dict]:
        return cargar(self._ronda(run_id))

    def descargar(self, run_id: str, dest_dir: Path) -> Path:
        ronda = self._ronda(run_id)
        if not (ronda / "hallazgos.json").is_file():
            raise ValueError(f"No hay hallazgos guardados para la ronda {run_id} en {self.carpeta}.")
        dest = Path(dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ronda / "hallazgos.json", dest / "hallazgos.json")
        guardar(dest, self.leer(run_id))
        return dest / "hallazgos.json"
