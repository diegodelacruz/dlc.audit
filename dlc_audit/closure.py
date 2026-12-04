"""Verifica el cierre del integrador contra el repositorio real (no se confía en lo declarado)."""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .common import match_findings
from .gitops import _run

STATUSES = ("fixed", "not_applicable", "not_fixed", "partial")
NEEDS_NOTE = ("not_applicable", "not_fixed", "partial")
CONTROL_STATES = ("implemented", "stub", "absent")
UTC_INSTANT = "%Y-%m-%dT%H:%M:%SZ"
UTC_INSTANT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
HEX = re.compile(r"^[0-9a-f]{7,40}$")
SAFE_BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
REQUIRED = ("run_id", "base_revision", "head_revision", "branch", "findings")


def _git_ok(repo: Path, *args: str) -> bool:
    return _run(list(args), cwd=repo, check=False).returncode == 0


def _tip_errors(cierre: dict, head: str, remote: str | None) -> list[str]:
    """Exclusión mutua: la rama del integrador debe seguir en la punta declarada y no puede
    haber commits posteriores a `head_revision`. Sin remoto no se puede comprobar: se avisa fuera."""
    branch = str(cierre.get("branch", ""))
    if branch.startswith("audit/"):
        return ["cierre: 'branch' apunta a una rama de auditoría; el integrador debe declarar su propia rama."]
    if not remote or not branch or not SAFE_BRANCH.match(branch):
        return []
    out = _run(["ls-remote", "--heads", remote, f"refs/heads/{branch}"], check=False).stdout.split()
    if not out:
        return [f"cierre: la rama '{branch}' no existe en el remoto (¿falta el push?)."]
    tip = out[0]
    if tip != head:
        return [f"cierre: la punta de '{branch}' es {tip[:12]} y el cierre declara {head[:12]}. "
                "La rama cambió después de declarar el cierre (exclusión mutua): el cierre se rechaza."]
    return []


def _parse_instant(value: object) -> dt.datetime | None:
    """Instante UTC con el formato de started_at; None si no cumple el formato."""
    text = str(value or "")
    if not UTC_INSTANT_RE.match(text):
        return None
    try:
        return dt.datetime.strptime(text, UTC_INSTANT).replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def _check_limitation(fid: str, status: str, lim: object) -> list[str]:
    """Una limitación solo es aceptable si es de funcionalidad, con aprobador y fecha."""
    if status not in ("not_fixed", "partial"):
        return [f"cierre: {fid} ({status}) no admite 'limitation'; solo not_fixed o partial."]
    if not isinstance(lim, dict):
        return [f"cierre: {fid} 'limitation' debe ser un objeto con kind, approved_by y approved_at."]
    errors: list[str] = []
    if lim.get("kind") != "functionality":
        errors.append(f"cierre: {fid} limitación no aceptable (kind={lim.get('kind')!r}): solo es aceptable una limitación "
                      "de funcionalidad que no afecta a un control de seguridad; lo demás es hallazgo.")
    if not str(lim.get("approved_by", "")).strip():
        errors.append(f"cierre: {fid} la limitación no registra quién la aprobó (approved_by).")
    if _parse_instant(lim.get("approved_at")) is None:
        errors.append(f"cierre: {fid} la limitación requiere approved_at en UTC con formato AAAA-MM-DDThh:mm:ssZ.")
    return errors


def check_closure(baseline: dict, cierre: dict, repo: Path, remote: str | None = None) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    for key in REQUIRED:
        if key not in cierre:
            errors.append(f"cierre: falta '{key}'.")
    if errors:
        return {"errors": errors, "warnings": warnings, "changed_files": [], "claims": {}}

    base, head = baseline["target"]["revision"], str(cierre["head_revision"])
    # El cierre es dato no confiable: ningún valor llega a git sin validarse como SHA.
    if not HEX.match(head):
        errors.append(f"cierre: head_revision inválida ({head[:40]!r}); se esperaba un SHA hexadecimal.")
        return {"errors": errors, "warnings": warnings, "changed_files": [], "claims": {}}
    if not HEX.match(str(base)):
        errors.append("cierre: la revisión del baseline no es un SHA válido.")
        return {"errors": errors, "warnings": warnings, "changed_files": [], "claims": {}}
    if cierre["run_id"] != baseline["run_id"]:
        errors.append(f"cierre: run_id {cierre['run_id']} no corresponde al baseline {baseline['run_id']}.")
    if cierre["base_revision"] != base:
        errors.append("cierre: base_revision no coincide con la revisión auditada en el baseline.")

    changed: list[str] = []
    in_range: set[str] = set()
    if not _git_ok(repo, "cat-file", "-e", f"{head}^{{commit}}"):
        errors.append(f"cierre: head_revision {head[:12]} no existe en el repositorio (¿falta el push?).")
    else:
        if not _git_ok(repo, "merge-base", "--is-ancestor", base, head):
            errors.append("cierre: head_revision no desciende de la revisión auditada (historia reescrita o rama distinta).")
        else:
            changed = _run(["diff", "--name-only", base, head], cwd=repo).stdout.split()
            in_range = set(_run(["rev-list", f"{base}..{head}"], cwd=repo).stdout.split())
        if any(c.startswith(".audit/") for c in changed):
            warnings.append("cierre: la rama del integrador contiene archivos de .audit/ (no debe fusionar la rama del auditor).")
        tree = _run(["ls-tree", "-r", "--name-only", head, "--", ".audit"], cwd=repo, check=False).stdout.strip()
        if tree and not any(c.startswith(".audit/") for c in changed):
            warnings.append("cierre: el árbol auditado contiene .audit/ (fue incorporado antes de esta ronda).")

    expected = {f["id"] for f in baseline["findings"]}
    seen: set[str] = set()
    claimed_files: set[str] = set()
    claims = {s: 0 for s in STATUSES}
    statuses: dict[str, str] = {}
    for item in cierre["findings"]:
        fid = item.get("id")
        if fid in seen:
            errors.append(f"cierre: {fid} aparece más de una vez.")
        seen.add(fid)
        if fid not in expected:
            errors.append(f"cierre: {fid} no existe en el baseline.")
            continue
        status = item.get("status")
        if status not in STATUSES:
            errors.append(f"cierre: {fid} tiene status inválido ({status!r}); use {', '.join(STATUSES)}.")
            continue
        claims[status] += 1
        statuses[fid] = status
        if status in NEEDS_NOTE and not str(item.get("note", "")).strip():
            errors.append(f"cierre: {fid} ({status}) requiere 'note' con el motivo.")
        if status == "fixed":
            state = item.get("control_state")
            if state is not None and state not in CONTROL_STATES:
                errors.append(f"cierre: {fid} tiene control_state inválido ({state!r}); use {', '.join(CONTROL_STATES)}.")
            elif state in ("stub", "absent"):
                errors.append(f"cierre: {fid} (fixed) declara un control de seguridad '{state}': un control ausente o un stub "
                              "es un hallazgo, no se puede cerrar como corregido.")
        if item.get("limitation") is not None:
            errors.extend(_check_limitation(fid, status, item["limitation"]))
        if status in ("fixed", "partial"):
            if not item.get("verification"):
                warnings.append(f"cierre: {fid} sin 'verification'.")
            commits = item.get("commits") or []
            if status == "fixed" and not commits:
                errors.append(f"cierre: {fid} (fixed) sin commits.")
            for c in commits:
                if not HEX.match(str(c)):
                    errors.append(f"cierre: {fid} cita un commit inválido ({str(c)[:40]!r}).")
                    continue
                full = _run(["rev-parse", "--verify", "-q", f"{c}^{{commit}}"], cwd=repo, check=False).stdout.strip()
                if not full:
                    errors.append(f"cierre: {fid} cita el commit {c} que no existe.")
                elif in_range and full not in in_range:
                    warnings.append(f"cierre: {fid} cita el commit {c[:10]} fuera del rango auditado..head.")
            for f in item.get("files") or []:
                claimed_files.add(f)
                if changed and f not in changed:
                    warnings.append(f"cierre: {fid} declara haber cambiado {f}, pero no figura en el diff.")
    for missing in sorted(expected - seen):
        errors.append(f"cierre: falta el hallazgo {missing}.")

    declared_extra: set[str] = set()
    for i, x in enumerate(cierre.get("out_of_scope_changes") or []):
        if not isinstance(x, dict):
            warnings.append(f"cierre: out_of_scope_changes[{i}] no es un objeto con 'path' y 'reason'.")
            continue
        path = x.get("path")
        if not path and x.get("file"):
            path = x["file"]
            warnings.append(f"cierre: out_of_scope_changes[{i}] usa 'file'; se aceptó como alias de 'path' (use 'path').")
        if not path or not isinstance(path, str):
            warnings.append(f"cierre: out_of_scope_changes[{i}] no tiene 'path' (ni 'file'); no se pudo asociar a ningún archivo.")
            continue
        declared_extra.add(path)
        if not str(x.get("reason", "")).strip():
            warnings.append(f"cierre: out_of_scope_changes[{i}] ({path}) no tiene 'reason'.")
    for path in changed:
        if path not in claimed_files and path not in declared_extra:
            warnings.append(f"deriva: {path} cambió y ningún hallazgo ni 'out_of_scope_changes' lo declara.")

    errors.extend(_tip_errors(cierre, head, remote))
    return {"errors": errors, "warnings": warnings, "changed_files": changed, "claims": claims, "statuses": statuses,
            "base_revision": base, "head_revision": head, "contradicted": []}


def cross_check(check: dict, cierre: dict, new_run: dict, baseline: dict | None = None) -> dict:
    """Marca como contradichas las correcciones `fixed` cuyo hallazgo la nueva auditoría sigue detectando.

    Con baseline, el vínculo es por regla y ubicación lógica (no depende del texto citado).
    Sin baseline, se vincula solo por id.
    """
    if baseline is None:
        still_open = {f["id"] for f in new_run["findings"]}
    else:
        still_open = {old["id"] for old, _ in match_findings(baseline["findings"], new_run["findings"])["pairs"]}
    start_text = str(new_run.get("started_at", ""))
    start = _parse_instant(start_text)
    check["limitations_late"] = []
    has_limitations = any(isinstance(i.get("limitation"), dict) for i in cierre["findings"])
    if has_limitations and start is None:
        check.setdefault("errors", []).append(
            f"ronda: started_at ({start_text!r}) no tiene formato UTC; no se puede verificar approved_at.")
    for item in cierre["findings"]:
        lim = item.get("limitation")
        at_text = str(lim.get("approved_at", "")) if isinstance(lim, dict) else ""
        at = _parse_instant(at_text)
        if at is None or start is None:
            continue  # un approved_at inválido ya lo reporta check_closure
        if at >= start:
            check["limitations_late"].append(item["id"])
            check.setdefault("errors", []).append(
                f"cierre: {item['id']} la limitación se aprobó el {at_text}, no antes del inicio de la ronda ({start_text}).")
    check["contradicted"] = sorted(
        i["id"] for i in cierre["findings"] if i.get("status") == "fixed" and i.get("id") in still_open)
    return check
