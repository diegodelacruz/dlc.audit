"""Genera informe.md y prompts de cambio desde el JSON del run."""
from __future__ import annotations

import re
import json
from pathlib import Path
from string import Template

from .bloqueo import MOTIVO_ES
from .requisitos import load_requirements
from .common import (
    CONFIDENCE_LABEL, ROOT, SEVERITIES, corregibles, politica_observaciones, ensure_outside_repo, es_heredado,
    grupos_observacion, is_blocking, load_catalog, load_profile, match_findings, motivo_de, normalize, verdict,
)

SEV_ES = {"critical": "Crítica", "high": "Alta", "medium": "Media", "low": "Baja", "info": "Informativa"}
EFFORT_ES = {"S": "S (menos de 1 h)", "M": "M (menos de 1 día)", "L": "L (más de 1 día)"}


def _template(name: str, root: Path) -> Template:
    return Template((root / "templates" / name).read_text(encoding="utf-8-sig"))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "grupo"


def _fence(text: str) -> str:
    return "```" if "```" not in text else "~~~~"


def _human_size(size) -> str:
    if not isinstance(size, int):
        return "tamaño desconocido"
    if size >= 1_000_000:
        return f"{size / 1_000_000:.1f} MB ({size} bytes)"
    if size >= 1_000:
        return f"{size / 1_000:.1f} KB ({size} bytes)"
    return f"{size} bytes"


def _evidence_md(finding: dict) -> str:
    lines = []
    for ev in finding["evidence"]:
        if ev["type"] == "absence":
            lines.append(f"- `{ev['path']}`: {ev.get('note', 'no existe')}")
            continue
        if ev["type"] == "file_size":
            note = f". {ev['note']}" if ev.get("note") else ""
            lines.append(f"- `{ev['path']}`: {_human_size(ev.get('size_bytes'))}{note}")
            continue
        loc = f"{ev['path']}:{ev['line_start']}" + (f"-{ev['line_end']}" if ev["line_end"] != ev["line_start"] else "")
        tag = " (valor redactado)" if ev.get("redacted") else ""
        fence = _fence(ev["excerpt"])
        lines.append(f"- `{loc}`{tag}\n\n{fence}\n{ev['excerpt']}\n{fence}\n")
    return "\n".join(lines)


def _bloquea_txt(finding: dict, profile: dict) -> str:
    """P18: 'sí' o 'no (motivo)', leído del campo calculado `bloqueo`."""
    if is_blocking(finding, profile):
        return "sí"
    motivo = motivo_de(finding, profile)
    return f"no ({MOTIVO_ES.get(motivo, motivo)})" if motivo else "no"


def _occurrences_md(finding: dict) -> str:
    """P7: todas las ocurrencias del archivo, aunque solo se citen 3 extractos."""
    occ = finding.get("occurrences") or []
    if not occ:
        return ""
    path = finding["evidence"][0]["path"]
    lines = ", ".join(str(o["line"]) for o in occ)
    return f"- Ocurrencias ({len(occ)}): líneas {lines} de `{path}`. Corrige todas: la verificación se mide contra esta lista.\n"


def _sorted_findings(findings: list[dict]) -> list[dict]:
    return sorted(findings, key=lambda f: (SEVERITIES.index(f["severity"]), f["rule_id"], f["id"]))


def _groups(findings: list[dict]) -> list[tuple[str, list[dict]]]:
    groups: dict[str, list[dict]] = {}
    for f in _sorted_findings(findings):
        groups.setdefault(f["change_group"], []).append(f)
    return sorted(groups.items(), key=lambda kv: (SEVERITIES.index(kv[1][0]["severity"]), kv[0]))


def render_prompts(run: dict, out_dir: Path, root: Path = ROOT) -> list[tuple[str, str, list[dict]]]:
    profile = load_profile(run["profile"]["name"], root)
    catalog = load_catalog(profile, root)
    conventions_cfg = profile.get("prompt_conventions", {})
    tmpl = _template("prompt-cambio.md.tmpl", root)
    out_dir = ensure_outside_repo(out_dir)
    prompts_dir = out_dir / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)
    for old in prompts_dir.glob("*.md"):
        old.unlink()

    index = []
    for n, (group, items) in enumerate(_groups(corregibles(run["findings"], profile)), 1):
        number = f"{n:02d}"
        domains = {catalog[f["rule_id"]]["domain"] for f in items if f["rule_id"] in catalog}
        conv = list(conventions_cfg.get("*", []))
        for d in sorted(domains):
            conv += conventions_cfg.get(d, [])
        conventions = "\n".join(f"- {c}" for c in dict.fromkeys(conv))

        paths = sorted({ev["path"] for f in items for ev in f["evidence"]})
        scope = "\n".join(f"- `{p}`" for p in paths)

        blocks, acceptance, seen_rules = [], [], set()
        for f in items:
            rule = catalog.get(f["rule_id"], {})
            blocks.append(
                f"### {f['id']}: {f['title']}\n\n"
                f"- Severidad: {SEV_ES[f['severity']]}. Certeza: {CONFIDENCE_LABEL[f['confidence']]}. Esfuerzo: {EFFORT_ES[f['effort']]}.\n"
                f"- Problema: {f['description']}\n"
                f"- Qué hacer: {f['recommendation']}\n"
                f"- Bloquea: {_bloquea_txt(f, profile)}\n"
                f"{_occurrences_md(f)}\n"
                f"Evidencia:\n\n{_evidence_md(f)}\n"
            )
            acceptance.append(f"- `{f['id']}`: {rule.get('acceptance', 'La evidencia citada ya no existe y el comportamiento es correcto.')}")
            seen_rules.add(f["rule_id"])
        acceptance.append("- No se modificó ningún archivo fuera de Alcance.")
        acceptance.append("- Las pruebas existentes del repositorio, si las hay, siguen pasando.")

        text = tmpl.substitute(
            number=number, group=group, auditor_version=run["auditor"]["version"], run_id=run["run_id"],
            target_name=run["target"]["name"], revision=run["target"]["revision"],
            finding_ids=", ".join(f"`{f['id']}`" for f in items),
            conventions=conventions, scope=scope, findings_section="\n".join(blocks),
            acceptance="\n".join(acceptance),
        )
        fname = f"{number}-{_slug(group)}.md"
        (prompts_dir / fname).write_text(text, encoding="utf-8", newline="\n")
        index.append((fname, group, items))

    lines = ["# Índice de prompts de cambio", "",
             f"Run `{run['run_id']}`. El integrador los ejecuta en este orden, dentro de una misma sesión, con un commit por prompt.", "",
             "| # | Archivo | Grupo | Hallazgos | Severidad máxima |", "|---|---|---|---|---|"]
    for i, (fname, group, items) in enumerate(index, 1):
        lines.append(f"| {i} | [{fname}]({fname}) | {group} | {len(items)} | {SEV_ES[items[0]['severity']]} |")
    if not index:
        lines.append("| - | - | Sin hallazgos | 0 | - |")
    (prompts_dir / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return index


def _conversation(profile: dict, role: str) -> tuple[str, str]:
    """(MISMA|NUEVA, motivo) para el rol indicado; configurable en el perfil (handoff)."""
    cfg = profile.get("handoff", {}).get(role, {"conversation": "NUEVA", "reason": "el prompt es autosuficiente"})
    return cfg["conversation"], cfg["reason"][0].upper() + cfg["reason"][1:] + "."


def _detail_texts(run: dict) -> dict:
    """Dónde lee el integrador el detalle: la rama de auditoría, obligatoria en modo remoto (P15)."""
    branch, run_id = f"audit/{run['run_id']}", run["run_id"]
    short = run_id.split("-")[0]
    return {
        "detail_location": "el detalle y la evidencia están en la rama del auditor",
        "read_line": (f"el repositorio de trabajo, este prompt y la rama `{branch}` (solo para leer el detalle: "
                      "`informe.md`, `hallazgos.json`, `decisiones.json` y `prompts/`)."),
        "step_read": ("1. Lee el detalle sin fusionar la rama del auditor:\n\n"
                      "   ```\n"
                      f"   git fetch origin {branch}\n"
                      f"   git worktree add --detach ../audit-{short} FETCH_HEAD\n"
                      "   ```\n\n"
                      f"   También puedes leer los archivos de `.audit/{run_id}/` en la rama `{branch}` con las "
                      f"herramientas de GitHub. Empieza por `.audit/{run_id}/prompts/INDEX.md` y ejecuta los prompts en "
                      "el orden indicado: cada uno trae evidencia, qué hacer y criterios de aceptación."),
        "baseline_line": f"rama `{branch}`, archivo `.audit/{run_id}/hallazgos.json`",
    }


def render_integrator_prompt(run: dict, out_dir: Path, root: Path = ROOT) -> Path | None:
    """Prompt único para el integrador, con plantilla de cierre prellenada. None si no hay hallazgos."""
    findings = _sorted_findings(corregibles(run["findings"], load_profile(run["profile"]["name"], root)))
    if not findings:
        return None
    out_dir = ensure_outside_repo(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    profile = load_profile(run["profile"]["name"], root)
    rows = ["| Id | Severidad | Certeza | Bloquea | Título | Archivos |", "|---|---|---|---|---|---|"]
    for f in findings:
        paths = ", ".join(f"`{p}`" for p in dict.fromkeys(e["path"] for e in f["evidence"]))
        rows.append(f"| `{f['id']}` | {SEV_ES[f['severity']]} | {CONFIDENCE_LABEL[f['confidence']]} | "
                    f"{_bloquea_txt(f, profile)} | {f['title']} | {paths} |")
    entry = {"status": "<fixed|not_applicable|not_fixed|partial>", "commits": ["<sha>"], "files": ["<ruta>"],
             "verification": "<qué comprobaste y cómo>", "note": "<obligatorio si no es fixed>"}
    items = ",\n".join("    " + json.dumps({"id": f["id"], **entry}, ensure_ascii=False) for f in findings)
    closure_json = (
        "{\n"
        f'  "run_id": {json.dumps(run["run_id"])},\n'
        f'  "base_revision": {json.dumps(run["target"]["revision"])},\n'
        '  "head_revision": "<sha del último commit empujado>",\n'
        '  "branch": "<rama que auditará el auditor>",\n'
        f'  "findings": [\n{items}\n  ],\n'
        '  "out_of_scope_changes": [\n'
        '    {"path": "<ruta relativa>", "reason": "<motivo>"}\n'
        '  ]\n'
        "}"
    )
    conv_i, why_i = _conversation(profile, "integrator")
    conv_a, why_a = _conversation(profile, "auditor")
    nombre = "prompt-integrador-local.md.tmpl" if run.get("modo") == "local" else "prompt-integrador.md.tmpl"
    text = _template(nombre, root).substitute(
        round=run.get("round", 1), repo_url=_repo_url(run),
        ref=run["target"].get("ref", "main"), revision=run["target"]["revision"],
        verdict=verdict(run["findings"], profile), n_total=len(findings),
        n_blocking=sum(1 for f in findings if is_blocking(f, profile)),
        summary_table="\n".join(rows), closure_json=closure_json,
        conv_i=conv_i, why_i=why_i, conv_a=conv_a, why_a=why_a, **_detail_texts(run),
    )
    path = out_dir / "prompt-integrador.md"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


MERGE_COMMANDS_LOCAL = {
    "no-ff": ["git checkout {base}", 'git merge --no-ff {branch} -m "Integra {branch} (auditoría aprobada {run})"'],
    "squash": ["git checkout {base}", "git merge --squash {branch}",
               'git commit -m "Integra {branch} (auditoría aprobada {run})"'],
    "ff-only": ["git checkout {base}", "git merge --ff-only {branch}"],
}


def _repo_url(run: dict) -> str:
    """Modo remoto: la URL. Modo local: la ruta del repositorio del usuario (la conversación la necesita)."""
    if run.get("modo") == "local":
        return str(run["target"].get("path") or run["target"]["name"])
    return run["target"].get("url") or run["target"]["name"]


MERGE_COMMANDS = {
    "no-ff": ["git checkout {base}", "git pull --ff-only origin {base}",
              'git merge --no-ff origin/{branch} -m "Integra {branch} (auditoría aprobada {run})"'],
    "squash": ["git checkout {base}", "git pull --ff-only origin {base}", "git merge --squash origin/{branch}",
               'git commit -m "Integra {branch} (auditoría aprobada {run})"'],
    "ff-only": ["git checkout {base}", "git pull --ff-only origin {base}", "git merge --ff-only origin/{branch}"],
}


PLACEHOLDER_RE = re.compile(r"<[^>\n]*>")


def render_revision_prompt(baseline: dict, url: str, ref: str, root: Path = ROOT) -> str:
    """Prompt inmutable para una auditoría completa de `ref`, con la lista de hallazgos del baseline.

    El usuario lo copia y lo pega sin editarlo: no puede contener marcadores `<...>`. Si falta el
    repositorio o la rama, falla con ValueError en lugar de dejar un hueco para completar."""
    if not url or not ref:
        raise ValueError("Faltan la URL del repositorio o la rama. Indíquelas antes de generar el prompt.")
    rows = [f"- `{f['id']}` ({SEV_ES[f['severity']]}, {CONFIDENCE_LABEL[f['confidence']]}): {f['title']}"
            for f in _sorted_findings(baseline["findings"])]
    # H-14: la comprobación se hace sobre la plantilla, antes de sustituir; el contenido inyectado (títulos) es dato.
    plantilla = _template("prompt-revision.md.tmpl", root)
    if PLACEHOLDER_RE.search(plantilla.template):
        raise ValueError("La plantilla del prompt contiene marcadores sin rellenar; no se entrega.")
    return plantilla.substitute(
        url=url, ref=ref, run_id=baseline["run_id"], revision=baseline["target"]["revision"],
        findings_list="\n".join(rows) or "- (sin hallazgos en la ronda anterior)",
    )


RUN_ID_LITERAL = re.compile(r"\d{8}T\d{4,6}Z-[\w.-]+")


def render_merge_prompt(final_run: dict, branch: str, base: str, root: Path = ROOT) -> str | None:
    """Prompt para que el integrador integre la rama aprobada. None si no hay nada que integrar."""
    if branch == base:
        return None
    profile = load_profile(final_run["profile"]["name"], root)
    strategy = profile.get("merge", {}).get("strategy", "no-ff")
    fmt = {"base": base, "branch": branch, "run": final_run["run_id"]}
    indent = "   "
    local = final_run.get("modo") == "local"
    comandos = MERGE_COMMANDS_LOCAL if local else MERGE_COMMANDS
    if strategy not in comandos:
        raise ValueError(f"Estrategia de merge desconocida: {strategy}")
    merge_cmds = "\n".join(indent + c.format(**fmt) for c in comandos[strategy])
    # H-04 (Q6, P4): nombres literales tomados de la cadena de rondas del ciclo; sin marcadores que completar.
    cadena = [r for r in ((final_run.get("ciclo") or {}).get("cadena") or [final_run["run_id"]])
              if RUN_ID_LITERAL.fullmatch(str(r))]
    if final_run["run_id"] not in cadena:
        cadena.append(final_run["run_id"])
    if local:
        cleanup = [f"{indent}# (sin ramas audit/* ni worktrees en modo local)"]
    else:
        cleanup = [f"{indent}git fetch origin --prune", f"{indent}git worktree list",
                   f"{indent}# Si una ruta o una rama no existe en este equipo, git lo indica: se sigue con la siguiente."]
        for rid in cadena:
            cleanup += [f"{indent}git worktree remove --force ../audit-{rid.split('-')[0]}",
                        f"{indent}git branch -D audit/{rid}"]
        cleanup.append(f"{indent}git worktree prune")
    conv, why = _conversation(profile, "integrator")
    nombre = "prompt-merge-local.md.tmpl" if local else "prompt-merge.md.tmpl"
    return _template(nombre, root).substitute(
        conv=conv, why=why, repo_url=_repo_url(final_run),
        branch=branch, base=base, approved_sha=final_run["target"]["revision"],
        verdict=verdict(final_run["findings"], profile), final_run_id=final_run["run_id"],
        n_rounds=final_run.get("round", 1), strategy=strategy, merge_commands=merge_cmds,
        cleanup_commands="\n".join(cleanup),
        correction_branch_step=(f"No borres la rama `{branch}`. Si el usuario decide borrarla después del merge, lo hará "
                                "él o te lo pedirá expresamente en esta conversación."),
    )


def _delta(run: dict, baseline: dict, closure: dict | None = None) -> str:
    """Comparación entre rondas. Vínculo por regla y ubicación lógica; un `partial` del cierre es persistente."""
    m = match_findings(baseline["findings"], run["findings"])
    new = m["new"]
    persistent = [cur for _, cur in m["pairs"]]
    statuses = (closure or {}).get("statuses", {})
    resolved = []
    partial_open = []
    for old in m["resolved"]:
        if statuses.get(old["id"]) == "partial":
            partial_open.append(old)
        else:
            resolved.append(old)
    n_persistent = len(persistent) + len(partial_open)
    rows = [f"## Comparación con la auditoría anterior (`{baseline['run_id']}`)", "",
            "| Estado | Cantidad |", "|---|---|",
            f"| Nuevos | {len(new)} |", f"| Persistentes | {n_persistent} |", f"| Resueltos | {len(resolved)} |", ""]
    if baseline["target"]["revision"] == run["target"]["revision"]:
        rows += ["Aviso: ambas auditorías corresponden a la misma revisión; no hay cambios de código que comparar.", ""]
    for title, items in (("Nuevos", new), ("Resueltos", resolved)):
        if items:
            rows.append(f"**{title}:** " + ", ".join(f"`{f['id']}`" for f in _sorted_findings(items)))
            rows.append("")
    if partial_open:
        rows.append("**Persistentes por cierre parcial (declarados `partial`, no cuentan como resueltos):** "
                    + ", ".join(f"`{f['id']}`" for f in _sorted_findings(partial_open)))
        rows.append("")
    return "\n".join(rows) + "\n"


def compliance_matrix(run: dict, catalog: dict, requirements: dict) -> list[tuple[str, dict, list[str], str]]:
    """Estado por requisito oficial: CUMPLE, NO_CUMPLE, NO_APLICA o NO_VERIFICADO (criterio C10)."""
    status = {r["id"]: r["status"] for r in run["rules"]}
    with_findings = {f["rule_id"] for f in run["findings"]}
    linked: dict[str, list[str]] = {}
    for rid in status:
        for req in catalog.get(rid, {}).get("requirements", []):
            linked.setdefault(req, []).append(rid)
    rows = []
    for req in sorted(linked):
        info = requirements.get(req)
        if info is None:
            continue
        rules = sorted(linked[req])
        states = [status[r] for r in rules]
        if not info["verified"]:
            estado = "NO_VERIFICADO"
        elif any(r in with_findings for r in rules):
            estado = "NO_CUMPLE"
        elif "pending" in states:
            estado = "NO_VERIFICADO"
        elif all(s == "not_applicable" for s in states):
            estado = "NO_APLICA"
        else:
            estado = "CUMPLE"
        rows.append((req, info, rules, estado))
    return rows


def _compliance_section(run: dict, catalog: dict, root: Path) -> str:
    rows = compliance_matrix(run, catalog, load_requirements(root))
    if not rows:
        return ""
    lines = ["## Cumplimiento de requisitos oficiales", "",
             "| Requisito | Descripción | Reglas | Estado |", "|---|---|---|---|"]
    for req, info, rules, estado in rows:
        title = info["title"].replace("|", "\\|")
        lines.append(f"| {req} | {title} | {', '.join(rules)} | {estado} |")
    lines += ["", "`CUMPLE` significa que las reglas vinculadas se evaluaron sin hallazgos; no sustituye la verificación "
              "humana. `NO_VERIFICADO` indica una regla pendiente o un requisito que la documentación oficial no permitió "
              "comprobar. Las citas literales de cada requisito están en `docs/cumplimiento/` de dlc.audit.", ""]
    return "\n".join(lines) + "\n"


SOSPECHA_GRAVE = ("critical", "high")


def _grave_fp_section(run: dict, profile: dict, decisiones: list[dict] | None) -> str:
    """Hallazgos de approval.always_block que el usuario aprobó como falso positivo: se muestran al inicio del
    informe con regla, ruta, motivo, quién y cuándo (decisión 20261210-memoria-del-ciclo-y-aprobaciones)."""
    from .bloqueo import always_blocks, decision_para, decisiones_validas
    validas = decisiones_validas(decisiones or [], run.get("started_at"), run.get("run_id"))
    def cell(value: object) -> str:
        return str(value or "(sin registro)").replace("|", "\\|").replace("\n", " ")

    rows = []
    for f in _sorted_findings(run["findings"]):
        if motivo_de(f, profile) != "falso_positivo" or not always_blocks(f, profile):
            continue
        d = decision_para(f, validas) or {}
        ev = f["evidence"][0]
        loc = f"{ev['path']}:{ev['line_start']}" if ev.get("line_start") else ev["path"]
        rows.append(f"| `{f['id']}` | `{f['rule_id']}` | {SEV_ES[f['severity']]} | `{loc}` | {cell(d.get('motivo'))} | "
                    f"{cell(d.get('approved_by'))} | {cell(d.get('approved_at'))} |")
    if not rows:
        return ""
    head = ["## Hallazgos graves marcados como falso positivo por el usuario", "",
            "Hallazgos de `approval.always_block` que no bloquean porque el usuario los aprobó como falso positivo "
            "con confirmación explícita (`decide --confirmo-grave`). Revísalos antes de integrar.", "",
            "| Id | Regla | Severidad | Ubicación | Motivo | Aprobado por | Fecha (UTC) |", "|---|---|---|---|---|---|---|"]
    return "\n".join(head + rows) + "\n\n"


def _debt_section(findings: list[dict], profile: dict) -> str:
    """H-19 (Q2): critical y high heredados de la base. No bloquean la rama (decisión 20261210-heredado-antes-que-
    severidad), pero son deuda grave que debe verse, separada de las sospechas (decisión 20261214-deuda-heredada)."""
    items = [f for f in _sorted_findings(findings)
             if f["severity"] in SOSPECHA_GRAVE and motivo_de(f, profile) == "heredado"]
    if not items:
        return ""
    rows = ["## Deuda grave heredada de la base", "",
            "Hallazgos `critical` o `high` que ya estaban en la base. No bloquean esta rama, porque son deuda de la base "
            "y no de la rama. Se recomienda abrir un ciclo propio sobre la rama principal para corregirlos.", "",
            "| Id | Severidad | Título | Ubicación |", "|---|---|---|---|"]
    for f in items:
        ev = f["evidence"][0]
        loc = f"{ev['path']}:{ev['line_start']}" if ev.get("line_start") else ev["path"]
        rows.append(f"| `{f['id']}` | {SEV_ES[f['severity']]} | {f['title']} | `{loc}` |")
    return "\n".join(rows) + "\n\n"


def _confirmaciones_section(run: dict, decisiones: list[dict] | None) -> str:
    """H-06 (Q5): frases literales del usuario, junto a quién aprobó y cuándo. El código no puede verificar que las
    haya escrito el usuario (decisión 20261214-confirmacion-literal-del-usuario)."""
    def cell(value: object) -> str:
        return str(value or "-").replace("|", "\\|").replace("\n", " ")
    rows = [f"| `{cell(d.get('huella'))}` (decisión) | {cell(d.get('tipo'))} | {cell(d.get('approved_by'))} | "
            f"{cell(d.get('approved_at'))} | {cell(d.get('confirmacion'))} |"
            for d in decisiones or [] if d.get("confirmacion")]
    rows += [f"| {cell(c.get('accion'))} | - | usuario | {cell(c.get('fecha'))} | {cell(c.get('frase'))} |"
             for c in run.get("confirmaciones") or []]
    if not rows:
        return ""
    head = ["## Confirmaciones del usuario", "",
            "Frases literales con las que el usuario confirmó las acciones sensibles de este ciclo. El auditor las "
            "registra tal como las recibió; no puede verificar quién las escribió.", "",
            "| Acción o hallazgo | Tipo | Aprobado por | Fecha (UTC) | Frase literal |", "|---|---|---|---|---|"]
    return "\n".join(head + rows) + "\n\n"


def _suspicions_section(findings: list[dict]) -> str:
    """critical y high `unverified`: no bloquean (regla vigente), pero se destacan al inicio para que decida el
    usuario (decisión 20261210-bloqueo-calculado-y-dictamen)."""
    items = [f for f in _sorted_findings(findings)
             if f["severity"] in SOSPECHA_GRAVE and f["confidence"] == "unverified"]
    if not items:
        return ""
    rows = ["## Sospechas graves sin verificar: decide el usuario", "",
            "Hallazgos `critical` o `high` marcados **[No verificado]**. No bloquean el dictamen, pero el auditor no pudo "
            "confirmarlos ni descartarlos: el usuario decide si se corrigen, se verifican o se aprueban como falso "
            "positivo (`decide`).", "",
            "| Id | Severidad | Título | Ubicación |", "|---|---|---|---|"]
    for f in items:
        ev = f["evidence"][0]
        loc = f"{ev['path']}:{ev['line_start']}" if ev.get("line_start") else ev["path"]
        rows.append(f"| `{f['id']}` | {SEV_ES[f['severity']]} | {f['title']} | `{loc}` |")
    return "\n".join(rows) + "\n\n"


def _closure_section(check: dict) -> str:
    rows = ["## Verificación del cierre del integrador", "",
            "| Declarado | Cantidad |", "|---|---|"]
    rows += [f"| {k} | {v} |" for k, v in check.get("claims", {}).items()]
    rows.append("")
    if check.get("contradicted"):
        rows.append("**Correcciones declaradas como `fixed` que la nueva auditoría sigue detectando:** "
                    + ", ".join(f"`{i}`" for i in check["contradicted"]))
        rows.append("")
    if check.get("proposals"):
        rows.append("**Propuestas del integrador (requieren aprobación del usuario con `decide`):**")
        rows += [f"- `{p['id']}`: {p['tipo']}. Motivo declarado: {normalize(p['motivo'])}" for p in check["proposals"]]
        rows.append("")
    for title, key in (("Errores", "errors"), ("Advertencias (discrepancias y deriva)", "warnings")):
        if check.get(key):
            rows.append(f"**{title}:**")
            rows += [f"- {m}" for m in check[key]]
            rows.append("")
    return "\n".join(rows) + "\n"


def _grupos_md(grupos: dict[str, list[dict]], profile: dict) -> str:
    """Desglose del dictamen: bloqueantes y los cuatro grupos de observaciones (solo si hay hallazgos)."""
    if not any(grupos.values()):
        return ""
    rows = ["", "", "| Grupo | Hallazgos |", "|---|---|", f"| Bloqueantes | {len(grupos['bloqueantes'])} |"]
    rows += [f"| {titulo} | {len(grupos[k])} |" for k, titulo, _ in politica_observaciones(profile)["grupos"]]
    return "\n".join(rows)


def render_report(run: dict, out_dir: Path, index: list, baseline: dict | None = None, root: Path = ROOT,
                  closure: dict | None = None, has_integrator_prompt: bool = False,
                  decisiones: list[dict] | None = None) -> Path:
    out_dir = ensure_outside_repo(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    findings = run["findings"]
    profile = load_profile(run["profile"]["name"], root)
    dictamen = verdict(findings, profile)
    grupos = grupos_observacion(findings, profile)
    n_block, n_pend = len(grupos["bloqueantes"]), len(grupos["pendientes"])
    n_fuera = len(grupos["heredadas"]) + len(grupos["informativas"])
    detail = {
        "APROBADO": ("No hay observaciones pendientes. Los hallazgos heredados o informativos no bloquean y se "
                     "listan abajo." if n_fuera else "No hay hallazgos abiertos. No se requiere nueva ronda."),
        "APROBADO CON OBSERVACIONES": (f"Hay {n_pend} observación(es) pendiente(s), ninguna bloqueante. Corregirlas "
                                       "es opcional." if n_pend else
                                       "No hay observaciones pendientes: quedan solo hallazgos resueltos por decisión "
                                       "del usuario."),
        "NO APROBADO": f"Hay {n_block} hallazgo(s) bloqueante(s). Se requiere una nueva ronda tras corregirlos.",
    }[dictamen] + _grupos_md(grupos, profile)
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITIES}
    table = ["| Severidad | Hallazgos |", "|---|---|"] + [f"| {SEV_ES[s]} | {counts[s]} |" for s in SEVERITIES]
    table.append(f"| **Total** | **{len(findings)}** |")
    catalog = load_catalog(profile, root)

    def bloques(items: list[dict], h: int) -> list[str]:
        out = []
        for sev in SEVERITIES:
            group = [f for f in _sorted_findings(items) if f["severity"] == sev]
            if not group:
                continue
            out.append(f"{'#' * h} {SEV_ES[sev]}\n")
            for f in group:
                out.append(
                    f"{'#' * (h + 1)} {f['id']}: {f['title']}\n\n"
                    f"- Regla: `{f['rule_id']}` v{f['rule_version']}. Certeza: {CONFIDENCE_LABEL[f['confidence']]}. "
                    f"Esfuerzo: {EFFORT_ES[f['effort']]}. Detectado por: {f['detected_by']}. Grupo de cambio: `{f['change_group']}`.\n"
                    f"- Descripción: {f['description']}\n"
                    f"- Recomendación: {f['recommendation']}\n"
                    f"- Criterio de aceptación: {catalog.get(f['rule_id'], {}).get('acceptance', 'La evidencia citada ya no existe.')}\n"
                    f"- Bloquea: {_bloquea_txt(f, profile)}\n"
                    f"{_occurrences_md(f)}\n"
                    f"Evidencia:\n\n{_evidence_md(f)}\n"
                )
        return out

    blocks = []
    if any("origen" in f for f in findings):
        propios = corregibles(findings, profile)
        heredados = [f for f in findings if es_heredado(f)]
        blocks.append("### Hallazgos de la rama auditada\n")
        blocks += bloques(propios, 4) or ["Sin hallazgos propios de la rama.\n"]
        if heredados:
            blocks.append("### Heredados de la base (informativos: no bloquean la rama ni se corrigen en ella)\n")
            blocks += bloques(heredados, 4)
    else:
        blocks = bloques(findings, 3)
    if not blocks:
        blocks.append("Sin hallazgos.\n")
    checklist = [
        f"- [ ] `{f['id']}` · {SEV_ES[f['severity']]} · {f['title']} · `{f['evidence'][0]['path']}`"
        for f in _sorted_findings(corregibles(findings, profile))
    ]
    checklist_section = ("\n".join(checklist) + "\n\nEl integrador marca cada hallazgo como `fixed` en su cierre; "
                         "cualquier otro estado exige una observación (`note`).\n") if checklist \
        else "Sin hallazgos: no hay casillas que marcar.\n"

    evaluated = sum(1 for r in run["rules"] if r["status"] == "evaluated")
    na = [r for r in run["rules"] if r["status"] == "not_applicable"]
    na_detail = ""
    if na:
        na_detail = "Reglas no aplicables:\n\n" + "\n".join(f"- `{r['id']}`: {r['note']}" for r in na) + "\n"
    domains = ", ".join(f"{k} ({v})" for k, v in run["coverage"]["files_by_domain"].items()) or "ninguno detectado"
    lines = []
    if has_integrator_prompt:
        lines.append("- [prompt-integrador.md](prompt-integrador.md): prompt único para el integrador (incluye la plantilla de cierre).")
    lines += [f"- [prompts/{fname}](prompts/{fname}): {group}, {len(items)} hallazgo(s)"
              for fname, group, items in index]
    prompts_index = "\n".join(lines) or "No se generaron entregables: no hay hallazgos."

    text = _template("informe.md.tmpl", root).substitute(
        target_name=run["target"]["name"], run_id=run["run_id"], revision=run["target"]["revision"],
        dirty_note=" (con cambios sin commitear)" if run["target"].get("dirty") else "",
        profile=f"{run['profile']['name']} v{run['profile']['version']}",
        auditor_version=run["auditor"]["version"], auditor_revision=run["auditor"]["revision"][:12],
        round=run.get("round", 1),
        baseline_note=f" (baseline `{run['baseline_run_id']}`)" if run.get("baseline_run_id") else "",
        verdict=dictamen, verdict_detail=detail, suspicions_section=_grave_fp_section(run, profile, decisiones) + _debt_section(findings, profile)
                                 + _suspicions_section(findings) + _confirmaciones_section(run, decisiones),
        closure_section=_closure_section(closure) if closure else "",
        compliance_section=_compliance_section(run, catalog, root),
        started_at=run["started_at"], finished_at=run.get("finished_at") or "-",
        executive_summary=run["executive_summary"].strip() or "(pendiente)",
        severity_table="\n".join(table), delta_section=_delta(run, baseline, closure) if baseline else "",
        files_total=run["coverage"]["files_total"], domains=domains,
        rules_evaluated=evaluated, rules_na=len(na), rules_na_detail=na_detail,
        findings_section="\n".join(blocks), checklist_section=checklist_section,
        limitations="\n".join(f"- {normalize(l)}" for l in run["limitations"]) or "- Ninguna declarada.",
        prompts_index=prompts_index,
    )
    path = out_dir / "informe.md"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path
