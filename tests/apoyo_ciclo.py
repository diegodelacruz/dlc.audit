"""Apoyo para las pruebas del ciclo auditor-integrador: repositorios ficticios y hallazgos sintéticos.

Solo datos inventados (regla 1 de AGENTS.md): ningún informe real.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

ID = ["-c", "user.name=t", "-c", "user.email=t@t"]


def git(path: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(path), *ID, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def commit(repo: Path, files: dict[str, str | None], msg: str) -> str:
    """Escribe (o borra, con None) archivos y crea un commit. Devuelve el SHA."""
    for rel, text in files.items():
        path = repo / rel
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


BASE_FILES = {
    "README.md": "# Proyecto ficticio\n\nRepositorio inventado para pruebas del auditor. Sin datos reales.\n",
    "CHANGELOG.md": "# Changelog\n",
    ".gitignore": "__pycache__/\n",
    ".github/workflows/ci.yml": "name: ci\n",
    "tests/test_x.py": "def test_x():\n    assert True\n",
    # Heredado de main: excepción genérica (PYT-002, medium, verified).
    "legado.py": "def viejo():\n    try:\n        return 1\n    except:\n        return 0\n",
}


def remoto_con_rama(base: Path, name: str = "ficticio") -> tuple[Path, Path]:
    """Crea un remoto desnudo con `main` (hallazgo heredado en legado.py) y la rama `A`
    (hallazgo propio en app.py). Devuelve (repositorio de trabajo, remoto desnudo)."""
    work = base / f"trabajo-{name}"
    work.mkdir(parents=True)
    git(work, "init", "-q", "-b", "main")
    commit(work, BASE_FILES, "inicial")
    bare = base / f"{name}.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(work), str(bare)], check=True, capture_output=True)
    git(work, "remote", "add", "origin", str(bare))
    git(work, "fetch", "-q", "origin")
    git(work, "checkout", "-q", "-b", "A")
    commit(work, {"app.py": "def nuevo():\n    try:\n        return 2\n    except:\n        return 0\n"}, "A agrega app.py")
    git(work, "push", "-q", "origin", "A")
    git(work, "checkout", "-q", "main")
    return work, bare


def hallazgo(fid: str, path: str, severity: str = "medium", confidence: str = "verified",
             rule_id: str = "PYT-002", rule_version: str = "1.0.0", detected_by: str = "scan",
             excerpt: str = "x", line: int = 1) -> dict:
    return {"id": fid, "rule_id": rule_id, "rule_version": rule_version, "severity": severity,
            "confidence": confidence, "title": "t", "description": "d", "recommendation": "r",
            "effort": "S", "change_group": "g", "detected_by": detected_by, "status": "open",
            "evidence": [{"type": "file", "path": path, "line_start": line, "line_end": line, "excerpt": excerpt}]}


def run_sintetico(findings: list[dict], round_no: int = 1, started_at: str = "2026-12-10T10:00:00Z",
                  rule_versions: dict | None = None) -> dict:
    rule_versions = rule_versions or {"PYT-002": "1.0.0"}
    return {"run_id": f"20261210T100000Z-r{round_no}-ficticio" if round_no > 1 else "20261210T100000Z-ficticio",
            "round": round_no, "started_at": started_at,
            "auditor": {"name": "dlc.audit", "version": "x", "revision": "a" * 40},
            "profile": {"name": "default", "version": "1.8.0"},
            "target": {"name": "ficticio", "path": "", "revision": "c" * 40, "dirty": False},
            "rules": [{"id": r, "version": v, "method": "deterministic", "status": "evaluated"}
                      for r, v in rule_versions.items()],
            "coverage": {"files_total": 1, "files_by_domain": {}, "excluded": [], "accepted_exceptions": []},
            "limitations": [], "executive_summary": "", "findings": findings}


def ciclo_ronda2(run: dict, baseline_findings: list[dict], diff_files: list[str] | None,
                 rule_versions: dict | None = None, profile_version: str = "1.8.0") -> dict:
    """Contexto de ciclo de una ronda 2, como lo deja `contexto_ciclo`."""
    run["ciclo"] = {
        "origen": {"auditor_revision": "a" * 40, "profile_version": profile_version,
                   "rule_versions": rule_versions or {r["id"]: r["version"] for r in run["rules"]}},
        "baseline_run_id": "20261209T100000Z-ficticio", "baseline_revision": "b" * 40,
        "baseline_findings": [{"id": f["id"], "rule_id": f["rule_id"], "evidence": [f["evidence"][0]],
                               **({"occurrences": f["occurrences"]} if "occurrences" in f else {})}
                              for f in baseline_findings],
        "diff_files": diff_files,
    }
    return run
