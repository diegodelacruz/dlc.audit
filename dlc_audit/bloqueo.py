"""Bloqueo calculado por hallazgo (P18) y contexto de ciclo (P1, P5, P10 y P14).

Decisión: docs/decisiones/20261210-bloqueo-calculado-y-dictamen.md. Cada hallazgo recibe
`bloqueo = {"bloquea": bool, "motivo": str | None}`; verdict(), render y el informe usan solo ese campo.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import re
from pathlib import Path

from .common import _git, match_findings, split_z

MOTIVOS = ("falso_positivo", "severidad", "no_verificado", "heredado", "limitacion_aceptada",
           "regla_cambiada", "fuera_del_diff", "max_rondas")
MOTIVO_ES = {
    "falso_positivo": "falso positivo aprobado",
    "severidad": "severidad que no bloquea",
    "no_verificado": "no verificado",
    "heredado": "heredado de la base",
    "limitacion_aceptada": "limitación aceptada",
    "regla_cambiada": "regla con versión cambiada en el ciclo",
    "fuera_del_diff": "nuevo en un archivo no tocado",
    "max_rondas": "observación por max_rondas",
}
DEFAULT_ALWAYS_BLOCK = [{"severity": "critical", "confidence": ["verified", "inferential", "unverified"]},
                        {"severity": "high", "confidence": ["verified"]}]
DEFAULT_NO_LIMITATION = ["STB-*", "TRN-001"]
UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{6})?Z$")


def _instant(text: object) -> dt.datetime | None:
    s = str(text or "")
    if not UTC_RE.match(s):
        return None
    try:
        formato = "%Y-%m-%dT%H:%M:%S.%fZ" if "." in s else "%Y-%m-%dT%H:%M:%SZ"
        return dt.datetime.strptime(s, formato).replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def always_blocks(finding: dict, profile: dict) -> bool:
    """`critical` (cualquier certeza) y `high` verified, configurable en `approval.always_block`."""
    rules = profile.get("approval", {}).get("always_block", DEFAULT_ALWAYS_BLOCK)
    return any(finding["severity"] == r["severity"] and finding["confidence"] in r["confidence"] for r in rules)


def limitation_rejection(finding: dict, profile: dict) -> str | None:
    """Motivo por el que un hallazgo no admite una limitación aceptada (P5); None si la admite."""
    if finding["severity"] in ("critical", "high"):
        return f"{finding['severity']} no admite limitación aceptada"
    patterns = profile.get("approval", {}).get("no_limitation_rules", DEFAULT_NO_LIMITATION)
    if any(fnmatch.fnmatch(finding["rule_id"], p) for p in patterns):
        return f"la regla {finding['rule_id']} es un control de seguridad: no admite limitación aceptada"
    return None


def decisiones_validas(decisiones: list[dict], started_at: str | None, run_id: str | None = None) -> dict[str, dict]:
    """{huella: decisión} con las decisiones aprobadas estrictamente antes del inicio de la ronda (P8).

    Única excepción (caso e): una extensión (`extiende`) registrada en la ronda `run_id` vale en esa misma ronda
    si la decisión que extiende es válida. La aprueba el usuario en la conversación del auditor."""
    start = _instant(started_at)
    out: dict[str, dict] = {}
    if start is None:
        return out  # sin inicio de ronda verificable no se aplica ninguna decisión (no se salta en silencio)
    extensiones = []
    for d in decisiones or []:
        at = _instant(d.get("approved_at"))
        if at is None or not str(d.get("approved_by", "")).strip():
            continue
        if d.get("tipo") not in ("falso_positivo", "limitacion") or not d.get("huella"):
            continue
        if at < start:
            out[d["huella"]] = d
        elif d.get("extiende") and run_id and d.get("run_id") == run_id:
            extensiones.append(d)
    for d in extensiones:
        if d["extiende"] in out:
            out[d["huella"]] = d
    return out


def claves_de(finding: dict, por_linea: bool = False) -> list:
    """`key` (line_key) de las líneas que cita un hallazgo: cada línea del extracto de la primera evidencia y sus
    `occurrences`. Una evidencia redactada no aporta claves (no hay texto comparable)."""
    from .common import line_key
    ev = finding["evidence"][0]
    pares: dict[int, str | None] = {}
    if ev.get("type") == "file" and not ev.get("redacted") and isinstance(ev.get("line_start"), int):
        for i, line in enumerate(str(ev.get("excerpt", "")).splitlines() or [""]):
            pares[ev["line_start"] + i] = line_key(line)
    for o in finding.get("occurrences") or []:
        if isinstance(o, dict) and isinstance(o.get("line"), int):
            pares.setdefault(o["line"], o.get("key"))
    if por_linea:
        return sorted(pares.items())
    return [k for _, k in sorted(pares.items())]


def decision_para(finding: dict, validas: dict[str, dict]) -> dict | None:
    """Decisión que cubre un hallazgo: por huella o, con otro extracto de la misma regla y archivo, si TODAS las
    líneas que cita estaban entre las ocurrencias aprobadas (caso e, punto 2)."""
    d = validas.get(finding.get("id"))
    if d or not validas or not finding.get("evidence"):
        return d
    path = finding["evidence"][0].get("path")
    claves = claves_de(finding)
    if not claves or any(k is None for k in claves):
        return None
    for d in validas.values():
        if d.get("rule_id") != finding["rule_id"] or d.get("path") != path:
            continue
        aprobadas = {o.get("key") for o in d.get("occurrences") or [] if o.get("key")}
        if aprobadas and set(claves) <= aprobadas:
            return d
    return None


def decisiones_no_aplicadas(run: dict, decisiones: list[dict]) -> list[dict]:
    """Caso e, punto 3: hallazgos que coinciden con una decisión vigente solo por regla y ruta. No se silencian:
    el auditor pregunta al usuario si extiende la decisión."""
    validas = decisiones_validas(decisiones, run.get("started_at"), run.get("run_id"))
    out = []
    for f in run.get("findings", []):
        if not f.get("id") or decision_para(f, validas):
            continue
        for d in validas.values():
            if (d.get("rule_id"), d.get("path")) == (f["rule_id"], f["evidence"][0].get("path")):
                out.append({"id": f["id"], "huella": d["huella"], "tipo": d["tipo"]})
                break
    return out


def _rule_versions(run: dict) -> dict[str, str]:
    versions = {r["id"]: r["version"] for r in run.get("rules", []) if "id" in r and "version" in r}
    for f in run.get("findings", []):
        versions.setdefault(f["rule_id"], f.get("rule_version"))
    return versions


def _changed_rules(run: dict) -> set[str]:
    origen = (run.get("ciclo") or {}).get("origen")
    if not origen:
        return set()
    old = origen.get("rule_versions", {})
    return {rid for rid, v in _rule_versions(run).items() if old.get(rid) != v}


def clasificar(finding: dict, profile: dict, run: dict | None = None, decisiones: dict | None = None,
               nuevos: set[str] | None = None, cambiadas: set[str] | None = None) -> dict:
    """Bloqueo de un hallazgo. Sin `run`, solo aplica severidad, certeza y origen (runs antiguos)."""
    cfg = profile.get("approval", {})
    decision = decision_para(finding, decisiones or {})

    def no(motivo: str) -> dict:
        return {"bloquea": False, "motivo": motivo}

    if decision and decision.get("tipo") == "falso_positivo" and (
            decision.get("confirmo_grave") is True or not always_blocks(finding, profile)):
        return no("falso_positivo")
    # El origen va antes que severidad y certeza: un hallazgo de la base es heredado con cualquier severidad,
    # y así no entra en el checklist ni en el prompt del integrador (corregibles).
    if finding.get("origen") == "base":
        return no("heredado")
    if finding["severity"] not in cfg.get("block_on", ["critical", "high", "medium"]):
        return no("severidad")
    if finding["confidence"] == "unverified" and not cfg.get("unverified_blocks", False):
        return no("no_verificado")
    if decision and decision.get("tipo") == "limitacion" and limitation_rejection(finding, profile) is None:
        return no("limitacion_aceptada")
    if run is None or always_blocks(finding, profile):
        return {"bloquea": True, "motivo": None}
    if finding["rule_id"] in (cambiadas or set()):
        return no("regla_cambiada")
    ciclo = run.get("ciclo") or {}
    diff = ciclo.get("diff_files")
    if run.get("round", 1) >= 2 and finding.get("id") in (nuevos or set()) and diff is not None:
        if not any(ev.get("path") in diff for ev in finding["evidence"]):
            return no("fuera_del_diff")
    max_rondas = profile.get("max_rondas")
    if max_rondas and run.get("round", 1) >= max_rondas:
        return no("max_rondas")
    return {"bloquea": True, "motivo": None}


def asignar_bloqueo(run: dict, profile: dict, decisiones: list[dict] | None = None) -> None:
    """Calcula y guarda `bloqueo` en cada hallazgo del run. Determinista: se puede recalcular siempre."""
    validas = decisiones_validas(decisiones or [], run.get("started_at"), run.get("run_id"))
    ciclo = run.get("ciclo") or {}
    nuevos: set[str] = set()
    if run.get("round", 1) >= 2 and "baseline_findings" in ciclo:
        nuevos = {f["id"] for f in match_findings(ciclo["baseline_findings"], run["findings"])["new"]}
    cambiadas = _changed_rules(run)
    for f in run["findings"]:
        f["bloqueo"] = clasificar(f, profile, run, validas, nuevos, cambiadas)


def _compact(finding: dict) -> dict:
    out = {"id": finding["id"], "rule_id": finding["rule_id"], "evidence": [finding["evidence"][0]]}
    if finding.get("occurrences"):
        out["occurrences"] = finding["occurrences"]
    return out


def contexto_ciclo(run: dict, baseline: dict | None = None, repo: Path | None = None,
                   head: str | None = None) -> None:
    """Guarda en `run["ciclo"]` lo necesario para clasificar sin releer el baseline: versiones del inicio del
    ciclo (P14), hallazgos del baseline (P1) y archivos cambiados desde la revisión del baseline (P1)."""
    if baseline is None:
        run["ciclo"] = {"origen": {"auditor_revision": run["auditor"]["revision"],
                                   "profile_version": run["profile"]["version"],
                                   "rule_versions": _rule_versions(run)}}
        return
    origen = (baseline.get("ciclo") or {}).get("origen") or {
        "auditor_revision": baseline.get("auditor", {}).get("revision"),
        "profile_version": baseline.get("profile", {}).get("version"),
        "rule_versions": _rule_versions(baseline)}
    base_rev = baseline["target"]["revision"]
    diff = None
    if repo is not None and re.fullmatch(r"[0-9a-f]{40}", str(base_rev)):
        out = _git(repo, "diff", "--name-only", "-z", base_rev, head or "HEAD")
        diff = sorted(split_z(out)) if out is not None else None
    # P4 (decisión 20261214-cadena-de-rondas-en-el-run): cadena de rondas del ciclo, para el prompt de merge.
    cadena = [*((baseline.get("ciclo") or {}).get("cadena") or [baseline["run_id"]]), run["run_id"]]
    run["ciclo"] = {"origen": origen, "baseline_run_id": baseline["run_id"], "baseline_revision": base_rev,
                    "cadena": cadena,
                    "baseline_findings": [_compact(f) for f in baseline.get("findings", []) if f.get("id")],
                    "diff_files": diff}
    if diff is None:
        run["limitations"].append(
            "No se pudo calcular el diff desde la revisión del baseline: todos los hallazgos nuevos se tratan como "
            "del diff (criterio conservador).")


def cambios_auditor(run: dict) -> list[str]:
    """Avisos de P14: el auditor, el perfil o alguna regla cambiaron desde el inicio del ciclo."""
    origen = (run.get("ciclo") or {}).get("origen")
    if not origen or run.get("round", 1) < 2:
        return []
    avisos = []
    if origen.get("auditor_revision") != run["auditor"]["revision"]:
        avisos.append(f"la revisión de dlc.audit cambió en el ciclo ({str(origen.get('auditor_revision'))[:12]} -> "
                      f"{run['auditor']['revision'][:12]}).")
    if origen.get("profile_version") != run["profile"]["version"]:
        avisos.append(f"la versión del perfil cambió en el ciclo ({origen.get('profile_version')} -> "
                      f"{run['profile']['version']}).")
    old = origen.get("rule_versions", {})
    for rid in sorted(_changed_rules(run)):
        avisos.append(f"la regla {rid} cambió en el ciclo ({old.get(rid, 'nueva')} -> {_rule_versions(run)[rid]}): "
                      "sus hallazgos son informativos en este ciclo.")
    return avisos
