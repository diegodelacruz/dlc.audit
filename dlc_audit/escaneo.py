"""Orquestación de scan: recorre el objetivo, aplica las reglas y las excepciones (H-21)."""

from __future__ import annotations

import fnmatch
from pathlib import Path

from . import __version__
from .common import (
    codificacion_no_soportada,
    utc_now_us,
    SCHEMA_VERSION,
    ROOT,
    _git,
    current_ref,
    finding_id,
    git_info,
    load_catalog,
    load_profile,
    sanitize_url,
)
from .common import borrar_arbol, subcarpeta_trabajo, workdir
from .objetos import cambios_sin_commit, contenidos, exportar, manifiesto, recorrer
from .scan import BINARY_EXT, MAX_TEXT_BYTES, Ctx, DETECTORS, domains_of, package_domains, walk


def active_exceptions(profile: dict, target_name: str, today: str) -> list[dict]:
    """Excepciones del perfil vigentes hoy y aplicables al objetivo (por nombre o '*')."""
    out = []
    for exc in profile.get("accepted_exceptions", []):
        if exc.get("repo") not in (target_name, "*"):
            continue
        if exc.get("valid_from", "0000-01-01") > today:
            continue
        if exc.get("valid_to") and exc["valid_to"] < today:
            continue
        out.append(exc)
    return out


def apply_exceptions(findings: list[dict], exceptions: list[dict]) -> tuple[list[dict], list[dict]]:
    """Separa (hallazgos vigentes, excepciones usadas). Un hallazgo queda cubierto solo si
    toda su evidencia coincide con los globs de una excepción de su misma regla."""
    kept, used = [], {}
    for f in findings:
        covering = None
        for exc in exceptions:
            if exc["rule_id"] != f["rule_id"]:
                continue
            if all(any(fnmatch.fnmatchcase(ev["path"], g) for g in exc["paths"]) for ev in f["evidence"]):
                covering = exc
                break
        if covering is None:
            kept.append(f)
        else:
            entry = used.setdefault(covering["id"], {"id": covering["id"], "rule_id": covering["rule_id"],
                                                     "reason": covering["reason"],
                                                     "approved_by": covering["approved_by"], "paths": []})
            entry["paths"].extend(ev["path"] for ev in f["evidence"])
    return kept, list(used.values())


# ---------------------------------------------------------------- orquestación

def _codificaciones_no_soportadas(crudo: dict[str, bytes], limitaciones: list[str]) -> set[str]:
    """Archivos UTF-16/UTF-32: no se analizan ni se exportan; se declara la limitación (decisión 20261214-codificaciones)."""
    no = set()
    for rel in sorted(crudo):
        if codificacion_no_soportada(crudo[rel]):
            no.add(rel)
            limitaciones.append(f"{rel}: codificación UTF-16/UTF-32 no soportada; no se analizó.")
    return no


def run_scan(target: Path, profile_name: str = "default", root: Path = ROOT,
             ref: str | None = None, baseline: dict | None = None, commit: str | None = None) -> dict:
    """Audita `commit` (por defecto, HEAD del checkout). Con un commit distinto de HEAD (modo local), el estado del
    checkout no forma parte de lo auditado."""
    target = target.resolve()
    if not target.is_dir():
        raise SystemExit(f"El objetivo no es un directorio: {target}")
    profile = load_profile(profile_name, root)
    catalog = load_catalog(profile, root)
    started = utc_now_us()
    globs = profile.get("exclude_globs", [])
    info = git_info(target)
    head_checkout = info["revision"]
    if commit is not None:
        info = {**info, "revision": commit}
    if info["revision"] != "no-git":
        # Decisión d02: el análisis lee el commit desde git, no el disco del clon.
        entradas, lim_objetos = manifiesto(target, info["revision"])
        files, sizes, excluded = recorrer(entradas, globs)
        sha_de = {e.ruta: e.sha for e in entradas}
        por_sha = contenidos(target, [sha_de[r] for r in files])
        crudo = {r: por_sha[sha_de[r]] for r in files}
        no_soportados = _codificaciones_no_soportadas(crudo, ctx_limitations := [])
        ctx = Ctx(target, files, sizes, {r: raw for r, raw in crudo.items() if r not in no_soportados})
        ctx.limitations.extend(lim_objetos)
        ctx.limitations.extend(ctx_limitations)
        # Exportación del commit para el juicio y validate (decisión d02): bytes exactos, carpeta purgable.
        destino = subcarpeta_trabajo("exportaciones") / target.name / info["revision"]
        if destino.exists():
            borrar_arbol(destino, [workdir()])
        legibles = [r for r in files if Path(r).suffix.lower() not in BINARY_EXT and sizes[r] <= MAX_TEXT_BYTES
                    and r not in no_soportados]
        exportar({r: por_sha[sha_de[r]] for r in legibles}, destino)
        exportacion = {"carpeta": str(destino), "revision": info["revision"], "archivos": len(legibles),
                       "bytes": sum(sizes[r] for r in legibles)}
    else:
        files, sizes, excluded = walk(target, globs)
        disco = {r: (target / r).read_bytes() for r in files
                 if Path(r).suffix.lower() not in BINARY_EXT and sizes[r] <= MAX_TEXT_BYTES}
        no_soportados = _codificaciones_no_soportadas(disco, ctx_limitations := [])
        ctx = Ctx(target, files, sizes, {r: raw for r, raw in disco.items() if r not in no_soportados})
        ctx.limitations.extend(ctx_limitations)
        exportacion = None

    by_domain: dict[str, int] = {}
    for rel in files:
        for d in domains_of(rel):
            by_domain[d] = by_domain.get(d, 0) + 1
    for doms in package_domains(ctx).values():
        for d in doms:
            by_domain[d] = by_domain.get(d, 0) + 1
    present = set(by_domain)

    rules_status, findings = [], []
    for rule in catalog.values():
        applies = rule["applies_to"]
        applicable = "*" in applies or bool(present.intersection(applies))
        entry = {"id": rule["id"], "version": rule["version"], "method": rule["method"]}
        if not applicable:
            entry.update(status="not_applicable", note=f"Sin archivos de dominio: {', '.join(applies)}.")
        elif rule["method"] == "judgment":
            entry["status"] = "pending"
        else:
            entry["status"] = "evaluated"
            findings.extend(DETECTORS[rule["detector"]](ctx, rule))
        rules_status.append(entry)

    exceptions = active_exceptions(profile, target.name, started[:10])
    findings, exceptions_used = apply_exceptions(findings, exceptions)

    for f in findings:
        f["id"] = finding_id(f["rule_id"], f["evidence"])

    limitations = sorted(set(ctx.limitations))
    for exc in exceptions_used:
        limitations.append(
            f"Excepción aceptada {exc['id']} ({exc['rule_id']}, aprobada por {exc['approved_by']}): "
            f"{len(exc['paths'])} hallazgo(s) no se informan. Motivo: {exc['reason']}")
    if info["dirty"] and info["revision"] != "no-git" and head_checkout == info["revision"]:
        cambios = cambios_sin_commit(target)
        lista = ", ".join(ruta + (" (sin seguimiento)" if sin else "") for ruta, sin in sorted(cambios))
        limitations.append(f"Se auditó el commit {info['revision']}. Los cambios sin commit NO se auditaron "
                           f"({len(cambios)}): {lista}.")
    elif info["dirty"] and info["revision"] == "no-git":
        limitations.append("El repositorio objetivo tiene cambios sin commitear; la auditoría no es reproducible por revisión.")
    if info["revision"] == "no-git":
        limitations.append("El objetivo no es un repositorio git (o git no está disponible); no hay revisión registrada.")
    limitations.append("Los hallazgos con confidence=inferential provienen de detección heurística y pueden ser falsos positivos.")

    name = target.name
    stamp = started.replace("-", "").replace(":", "")[:15] + "Z"
    round_no = (baseline.get("round", 1) + 1) if baseline else 1
    run_id = f"{stamp}-{name}" if round_no == 1 else f"{stamp}-r{round_no}-{name}"
    run = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "auditor": {"name": "dlc.audit", "version": __version__,
                    "revision": _git(root, "rev-parse", "HEAD") or "no-git"},
        "profile": {"name": profile["name"], "version": profile["version"]},
        "round": round_no,
        "baseline_run_id": baseline["run_id"] if baseline else None,
        "target": {"name": name, "path": str(target), **info,
                   "url": sanitize_url(_git(target, "remote", "get-url", "origin") or ""),
                   "ref": ref or current_ref(target)},
        "started_at": started, "finished_at": None,
        "coverage": {"files_total": len(files), "files_by_domain": dict(sorted(by_domain.items())),
                     "excluded": excluded, "accepted_exceptions": exceptions_used,
                     "exceptions_vigentes": exceptions},
        "exportacion": exportacion,
        "rules": rules_status,
        "executive_summary": "",
        "limitations": limitations,
        "findings": findings,
    }
    from .bloqueo import contexto_ciclo
    contexto_ciclo(run, baseline, target if baseline else None)
    return run
