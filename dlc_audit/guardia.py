"""H-11 (P5): guardia de integridad de la evaluación de juicio.

El orquestador toma una instantánea de `git status --porcelain` del objetivo y de dlc.audit antes de delegar el
juicio (`guardia antes`) y la compara después (`guardia despues`). `validate` rechaza la ronda si la comparación
falló. Límites: no ve escrituras fuera del clon ni en archivos ignorados (decisión 20261214-guardia-de-integridad).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .common import ROOT, load_json, save_json, utc_now

FILE = "guardia.json"


def _estado(path: Path) -> list[str]:
    proc = subprocess.run(["git", "-C", str(path), "status", "--porcelain"], capture_output=True, encoding="utf-8", errors="replace",
                          check=False, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"no se pudo leer el estado de git de {path}: {proc.stderr.strip()[:200]}")
    return sorted(line for line in proc.stdout.splitlines() if line.strip())


def _ramas(repo: Path) -> list[str]:
    """Puntas de todas las ramas locales del repositorio del usuario (decisión B): ni una rama puede moverse."""
    proc = subprocess.run(["git", "-C", str(repo), "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads/"],
                          capture_output=True, encoding="utf-8", errors="replace", check=False, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"no se pudieron leer las ramas de {repo}: {proc.stderr.strip()[:200]}")
    return sorted(line for line in proc.stdout.splitlines() if line.strip())


def foto(repo: Path) -> dict:
    return {"objetivo": str(repo), "objetivo_status": _estado(repo), "objetivo_ramas": _ramas(repo),
            "auditor_status": _estado(ROOT), "fecha": utc_now()}


def antes(run_dir: Path, repo: Path) -> Path:
    save_json(Path(run_dir) / FILE, {"antes": foto(repo)})
    return Path(run_dir) / FILE


def despues(run_dir: Path, repo: Path) -> list[str]:
    """Devuelve los cambios detectados (lista vacía si no hay). Sin `antes`, deja constancia del fallo."""
    path = Path(run_dir) / FILE
    data = load_json(path) if path.is_file() else {}
    if "antes" not in data:
        save_json(path, {"error": "falta 'guardia antes' antes de la evaluación de juicio"})
        raise ValueError("falta 'guardia antes': ejecútelo antes de delegar la evaluación de juicio.")
    now = foto(repo)
    cambios = [f"objetivo: {l}" for l in sorted(set(now["objetivo_status"]) ^ set(data["antes"]["objetivo_status"]))]
    cambios += [f"dlc.audit: {l}" for l in sorted(set(now["auditor_status"]) ^ set(data["antes"]["auditor_status"]))]
    cambios += [f"objetivo ramas: {l}" for l in sorted(set(now.get("objetivo_ramas", [])) ^
                                                       set(data["antes"].get("objetivo_ramas", [])))]
    save_json(path, {**data, "despues": now, "cambios": cambios})
    return cambios


def errores(run_dir: Path) -> list[str]:
    """Errores que `validate` debe mostrar. Sin archivo de guardia no hay nada que comprobar."""
    path = Path(run_dir) / FILE
    if not path.is_file():
        return []
    data = load_json(path)
    if data.get("error"):
        return [str(data["error"])]
    if "despues" not in data:
        return ["falta 'guardia despues' tras la evaluación de juicio."]
    return [f"la evaluación de juicio cambió {c}" for c in data.get("cambios", [])]
