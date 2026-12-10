"""Memoria del ciclo (P4): falsos positivos y limitaciones aprobadas por el usuario y registradas por el auditor.

Decisión: docs/decisiones/20261210-memoria-del-ciclo-y-aprobaciones.md.

- El archivo `decisiones.json` vive junto a `hallazgos.json` en el directorio de trabajo y se publica en
  `.audit/<run_id>/decisiones.json` de la rama de auditoría. Nunca en este repositorio (regla 1).
- La clave es la huella completa del hallazgo (su `id`): un caso nuevo de la misma regla no se silencia.
- `MemoriaCiclo` es la interfaz reemplazable: hoy se lee de la rama `audit/<run_id>`; el futuro modo local podrá
  guardarla en una carpeta implementando la misma interfaz.
"""
from __future__ import annotations

import json
from pathlib import Path

from .common import load_json, load_profile, save_json, utc_now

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


def guardar(run_dir: Path, decisiones: list[dict]) -> Path:
    path = Path(run_dir) / FILE
    save_json(path, {"schema_version": SCHEMA, "decisiones": decisiones})
    return path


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


def registrar(baseline_path: Path, finding_id: str, tipo: str, motivo: str, approved_by: str,
              profile: dict | None = None, now: str | None = None) -> dict:
    """Registra una decisión del usuario sobre un hallazgo del baseline. `approved_at` lo calcula el código (P8)."""
    from .bloqueo import limitation_rejection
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
    if tipo == "limitacion":
        why = limitation_rejection(finding, profile or load_profile(baseline["profile"]["name"]))
        if why:
            raise ValueError(f"{finding_id}: {why}.")
    entry = {"huella": finding_id, "rule_id": finding["rule_id"], "path": finding["evidence"][0]["path"],
             "tipo": tipo, "motivo": str(motivo).strip(), "approved_by": str(approved_by).strip(),
             "approved_at": now or utc_now(), "run_id": baseline["run_id"]}
    run_dir = Path(baseline_path).parent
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
