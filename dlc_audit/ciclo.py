"""Orquestación del ciclo de auditoría (comandos de la CLI). Separado de __main__.py (H-21)."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from . import guardia, memoria
from .bloqueo import asignar_bloqueo, cambios_auditor, contexto_ciclo, decisiones_no_aplicadas
from .closure import check_closure, cross_check
from .common import (
    aviso_ruta_larga,
    ciclos_dir,
    base_dlc_audit,
    ROOT,
    PolicyError,
    borrar_arbol,
    ensure_outside_repo,
    purge_root_is_safe,
    load_json,
    load_profile,
    max_rondas_of,
    current_ref,
    remote_errors,
    round_warning,
    save_json,
    utc_now,
    workdir,
)
from .demo import build_demo
from .escaneo import run_scan
from .gitops import (
    GitError,
    _run,
    cleanup,
    commits_atras,
    default_branch,
    fetch,
    publish,
    rama_base_por_defecto,
    simulate_integration,
)
from .render import render_integrator_prompt, render_merge_prompt, render_prompts, render_report, render_revision_prompt
from .skills import check_portability, check_sync, package_zip, sync as sync_skills
from .validate import limitacion_heredados, validate_run


def auditor_errors(root: Path = ROOT, exigir_remoto: bool = True) -> list[str]:
    """P13 (remoto): árbol limpio y commit en una rama remota. Modo local (L5): solo árbol limpio."""
    from .common import _git
    root = Path(root)
    if _git(root, "rev-parse", "--is-inside-work-tree") != "true":
        return [f"dlc.audit: {root} no es un repositorio git; el resultado no sería reproducible."]
    errors = []
    if _git(root, "status", "--porcelain"):
        errors.append("dlc.audit: hay cambios sin commit en el auditor (reglas, perfil, skills o código). "
                      "Haga commit y push de dlc.audit antes de auditar.")
    if exigir_remoto:
        if not _git(root, "remote"):
            errors.append("dlc.audit: el clon del auditor no tiene remoto; su revisión no se puede reproducir.")
        elif not _git(root, "branch", "-r", "--contains", "HEAD"):
            errors.append("dlc.audit: el commit del auditor no está en ninguna rama remota. Haga push de dlc.audit "
                          "antes de auditar.")
    return errors


def _preparar(run: dict, run_path: Path) -> dict:
    """Asigna el campo `bloqueo` (P18) con las decisiones guardadas junto al run (P4)."""
    asignar_bloqueo(run, load_profile(run["profile"]["name"]), memoria.cargar(run_path.parent))
    return run


def _avisos_ciclo(run: dict) -> None:
    """P14: avisa si el auditor, el perfil o alguna regla cambiaron desde el inicio del ciclo."""
    for aviso in cambios_auditor(run):
        print(f"AVISO: {aviso}")
        run["limitations"].append(f"Cambio del auditor en el ciclo: {aviso}")


def cmd_guardia(args: argparse.Namespace) -> int:
    """H-11 (P5): instantánea antes de la evaluación de juicio y comparación después."""
    run_dir = Path(args.run).parent
    try:
        if args.action == "antes":
            print(f"Guardia antes registrada: {guardia.antes(run_dir, Path(args.repo))}")
            return 0
        cambios = guardia.despues(run_dir, Path(args.repo))
    except (RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 1
    if cambios:
        for c in cambios:
            print(f"CAMBIO: {c}")
        print("ERROR: la evaluación de juicio cambió el objetivo o dlc.audit. No se acepta la ronda.")
        return 1
    print("Guardia correcta: sin cambios en el objetivo ni en dlc.audit.")
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    """El modo lo deriva la carpeta (D-01 revisada): scan nunca declara el modo. Local: bloqueo del ciclo."""
    from . import modo_local
    from .memoria import Bloqueo, BloqueoError
    own = auditor_errors(exigir_remoto=False)
    if own:
        for p in own:
            print(f"ERROR: {p}")
        print("No se generaron hallazgos.")
        return 1
    try:
        modo, datos = modo_local.derivar_modo(Path(args.target), args.ref)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        print("No se generaron hallazgos.")
        return 1
    if modo != "local":
        return _scan_cuerpo(args, modo, datos)
    try:
        with Bloqueo(Path(datos["carpeta"])):
            return _scan_cuerpo(args, modo, datos)
    except BloqueoError as exc:
        print(f"ERROR: {exc}")
        print("No se generaron hallazgos.")
        return 1


def _scan_cuerpo(args: argparse.Namespace, modo: str, datos: dict) -> int:
    from . import modo_local
    local = modo == "local"
    own = auditor_errors(exigir_remoto=not local)
    if own:
        for p in own:
            print(f"ERROR: {p}")
        print("No se generaron hallazgos.")
        return 1
    target = Path(args.target)
    baseline = load_json(Path(args.baseline)) if args.baseline else None
    frase = None
    if local:
        try:
            prep = modo_local.preparar_scan_local(target, args.ref, args.base)
        except GitError as exc:
            print(f"ERROR: {exc}")
            print("No se generaron hallazgos.")
            return 1
        if prep["errores"]:
            for e in prep["errores"]:
                print(f"ERROR: {e}")
            print("No se generaron hallazgos.")
            return 1
        for aviso in prep["avisos"]:
            print(f"AVISO: {aviso}")
        rama, base, behind, commit = prep["rama"], prep["base"], prep["behind"], prep["commit"]
        identidad = prep["identidad"]
        if behind and not args.allow_behind:
            print(f"ERROR: la rama '{rama}' está atrasada {behind} commit(s) respecto a '{base}'. Integre '{base}' o "
                  "use --allow-behind con la confirmación del usuario (--confirmacion).")
            print("No se generaron hallazgos.")
            return 1
        if behind:
            try:
                frase = _frase_obligatoria(args.confirmacion, "--allow-behind")
            except ValueError as exc:
                print(f"ERROR: {exc}")
                return 1
        run = run_scan(target, args.profile, ref=rama, baseline=baseline, commit=commit)
        run["modo"] = "local"
        run["origen"] = {"tipo": "local", "nombre": target.name, "identidad": identidad}
        run["confirmaciones"] = modo_local.consumir_confirmaciones_ciclo(modo_local.carpeta_de(identidad, rama)) + (
            [memoria.confirmacion_entry("scan --allow-behind", frase)] if frase else [])
    else:
        problems = remote_errors(target)
        if problems:
            for p in problems:
                print(f"ERROR: {p}")
            print("No se generaron hallazgos.")
            return 1
        rama = args.ref or current_ref(target)
        base = args.base or rama_base_por_defecto(target)
        if base is None:
            print("ERROR: no se puede determinar la rama base (el clon no tiene HEAD de origin).")
            print(f"Ejecute: python -m dlc_audit scan {args.target} --ref {rama} --base <rama-base>  "
                  "(sustituya <rama-base> por la rama contra la que se integra; no se asume main ni master).")
            print("No se generaron hallazgos.")
            return 1
        behind = 0
        if rama != base:
            # H-05 (Q7): una rama atrasada respecto a su base no se audita sin permiso explícito.
            behind = commits_atras(target, rama, base)
            if behind:
                if not args.allow_behind:
                    print(f"ERROR: la rama '{rama}' está atrasada {behind} commit(s) respecto a '{base}'. Integre '{base}' o "
                          "use --allow-behind con la confirmación del usuario (--confirmacion).")
                    print("No se generaron hallazgos.")
                    return 1
                try:
                    frase = _frase_obligatoria(args.confirmacion, "--allow-behind")
                except ValueError as exc:
                    print(f"ERROR: {exc}")
                    return 1
        run = run_scan(target, args.profile, ref=args.ref, baseline=baseline)
        run["modo"] = "remoto"
        run["origen"] = {"tipo": "remoto", "url": datos.get("url", "")}
        run["confirmaciones"] = memoria.consumir_pendientes(target) + (
            [memoria.confirmacion_entry("scan --allow-behind", frase)] if frase else [])
        identidad = None
    run["scan_base"] = {"base": base, "behind": behind, "branch": rama}
    _avisos_ciclo(run)
    if args.out:
        out = Path(args.out)
    elif local:
        out = modo_local.ruta_ronda(identidad, rama, run["run_id"])
    else:
        out = workdir() / "runs" / run["target"]["name"] / run["run_id"] / "hallazgos.json"
    save_json(out, run)
    if args.baseline:
        memoria.heredar(Path(args.baseline), out.parent)
    pending = [r["id"] for r in run["rules"] if r["status"] == "pending"]
    print(f"Run: {run['run_id']}")
    print(f"Modo: {run['modo']}")
    print(f"Archivo: {out}")
    print(f"Archivos: {run['coverage']['files_total']} | hallazgos deterministas: {len(run['findings'])}")
    print(f"Reglas pendientes de juicio ({len(pending)}): {', '.join(pending) or 'ninguna'}")
    if run.get("exportacion"):
        print(f"AVISO: Exportación del commit: {run['exportacion']['archivos']} archivo(s), "
              f"{run['exportacion']['bytes']} bytes, en {run['exportacion']['carpeta']}.")
    aviso = aviso_ruta_larga(out)
    if aviso:
        print(f"AVISO: {aviso}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    path = Path(args.run)
    run = load_json(path)
    if args.final and not run.get("finished_at"):
        run["finished_at"] = utc_now()
    errors, warnings = validate_run(run, Path(args.target) if args.target else None,
                                    final=args.final, assign_ids=args.assign_ids)
    # H-11 (P5): si hubo guardia, sus errores bloquean la ronda (la evaluación de juicio no debe haber cambiado nada).
    errors = list(errors) + guardia.errores(path.parent)
    if args.assign_ids or args.final:
        _preparar(run, path)
        # Caso e, punto 3: coincide con una decisión solo por regla y ruta: se pregunta al usuario, no se silencia.
        for n in decisiones_no_aplicadas(run, memoria.cargar(path.parent)):
            warnings.append(
                f"posible decisión no aplicada: {n['id']} coincide en regla y ruta con {n['huella']} ({n['tipo']}), "
                "pero cita una línea no aprobada. Pregunte al usuario si la extiende: python -m dlc_audit decide "
                f"{path} --finding {n['id']} --extiende {n['huella']} --aprobado-por <usuario>")
    for w in warnings:
        print(f"AVISO: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    if args.assign_ids or args.final:
        save_json(path, run)
    print(f"Resultado: {len(errors)} error(es), {len(warnings)} aviso(s).")
    return 1 if errors else 0


def cmd_render(args: argparse.Namespace) -> int:
    run = load_json(Path(args.run))
    errors, _ = validate_run(run, Path(args.target) if args.target else None, final=True)
    if errors and not args.force:
        for e in errors:
            print(f"ERROR: {e}")
        print("No se renderiza un run que no pasa 'validate --final' (use --force solo para borradores).")
        return 1
    out_dir = Path(args.out_dir) if args.out_dir else Path(args.run).parent
    _preparar(run, Path(args.run))
    baseline = load_json(Path(args.baseline)) if args.baseline else None
    closure = load_json(Path(args.closure)) if args.closure else None
    index = render_prompts(run, out_dir)
    integrator = render_integrator_prompt(run, out_dir)
    report = render_report(run, out_dir, index, baseline, closure=closure, has_integrator_prompt=integrator is not None,
                           decisiones=memoria.cargar(Path(args.run).parent))
    print(f"Informe: {report}")
    print(f"Prompts: {len(index)} en {out_dir / 'prompts'}")
    print(f"Prompt del integrador: {integrator or 'no aplica (sin hallazgos)'}")
    aviso = round_warning(run, max_rondas_of(run))
    if aviso:
        print(f"AVISO: {aviso}")
    return 0


def _frase_obligatoria(frase, flag=None) -> str:
    """H-06 (Q5): exige la frase literal del usuario (decisión 20261214-confirmacion-literal-del-usuario)."""
    from .common import exigir_confirmacion
    try:
        return exigir_confirmacion(frase)
    except ValueError as exc:
        raise ValueError((flag + ": " if flag else "") + str(exc)) from None


def cmd_fetch(args: argparse.Namespace) -> int:
    from .gitops import clasificar_origen
    if args.allow_open_cycle:
        try:
            _frase_obligatoria(args.confirmacion, "--allow-open-cycle")
        except ValueError as exc:
            print(f"ERROR: {exc}")
            return 1
    try:
        modo = clasificar_origen(args.source)[0]
    except GitError as exc:
        print(f"ERROR: {exc}")
        return 1
    if modo == "local":
        return _fetch_local(args)
    try:
        info = fetch(args.source, Path(args.dest) if args.dest else workdir() / "clones", args.ref)
    except GitError as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Ruta: {info['path']}\nRama: {info['ref']}\nRevisión: {info['revision']}\nURL: {info['url']}")
    if args.allow_open_cycle:
        # Q5 (ajuste 2026-12-14): la frase no queda solo impresa; el siguiente run la incorpora con fecha UTC.
        memoria.guardar_pendiente(Path(info["path"]), "fetch --allow-open-cycle", _frase_obligatoria(args.confirmacion))
    # P12: una sola rama en ciclo de auditoría a la vez (bloqueo duro; decisión 20261210-conversacion-nueva-y-una-rama-en-ciclo).
    from .gitops import classify_cycles, open_cycles
    grupos = classify_cycles(open_cycles(Path(info["path"])), info["ref"], args.run_id)
    for c in grupos["abandonadas"]:
        extra = " (hallazgos.json ilegible: no se puede confirmar su rama)" if c.get("ilegible") else ""
        print(f"AVISO: {c['branch']} es de un ciclo abandonado{extra}: no pertenece al ciclo en curso. Informe al usuario; "
              "con su confirmación explícita se puede limpiar con cleanup --abandoned.")
    if grupos["otras"]:
        for c in grupos["otras"]:
            nivel = "AVISO" if args.allow_open_cycle else "ERROR"
            print(f"{nivel}: ciclo abierto de la rama '{c['ref']}' ({c['branch']} sin limpiar). Solo una rama en ciclo "
                  "de auditoría a la vez.")
        if not args.allow_open_cycle:
            print("Detenido: cierre primero ese ciclo. Solo con la confirmación explícita del usuario se repite con "
                  "--allow-open-cycle.")
            return 1
    return 0


def _fetch_local(args: argparse.Namespace) -> int:
    """Modo local (decisión d01/d05): abre el ciclo de la rama sin clonar. Las confirmaciones van al ciclo."""
    from . import modo_local
    from .memoria import BloqueoError
    try:
        info = modo_local.fetch_local(args.source, args.ref)
    except (GitError, BloqueoError) as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Modo: local\nRuta: {info['ruta']}\nRama: {info['rama']}\nRevisión: {info['revision']}\n"
          f"Carpeta del ciclo: {info['carpeta']}\nClave del ciclo: {Path(info['carpeta']).name}")
    if args.allow_open_cycle:
        modo_local.anotar_confirmacion_ciclo(Path(info["carpeta"]), "fetch --allow-open-cycle",
                                             _frase_obligatoria(args.confirmacion))
    if info["otros_ciclos"]:
        for c in info["otros_ciclos"]:
            nivel = "AVISO" if args.allow_open_cycle else "ERROR"
            print(f"{nivel}: ciclo abierto de la rama '{c['rama']}' ({c['carpeta']}). Solo una rama en ciclo de "
                  "auditoría a la vez.")
        if not args.allow_open_cycle:
            print("Detenido: cierre primero ese ciclo. Solo con la confirmación explícita del usuario se repite con "
                  "--allow-open-cycle.")
            return 1
    return 0


def _es_run_local(ruta: Path) -> bool:
    try:
        return load_json(ruta).get("modo") == "local"
    except (OSError, ValueError):
        return False


def cmd_publish(args: argparse.Namespace) -> int:
    if _es_run_local(Path(args.run)):
        print("ERROR: modo local: no se publica ninguna rama; el informe y la memoria están en la carpeta del ciclo "
              "(ciclos/<clave>/rondas/<run_id>).")
        return 2
    try:
        res = publish(Path(args.run), push=args.push, remote_url=args.remote_url)
    except GitError as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Rama: {res['branch']} (base {res['base_revision'][:12]})")
    print(f"Archivos ({len(res['files'])}): " + ", ".join(res["files"][:5]) + (" ..." if len(res["files"]) > 5 else ""))
    print("Publicada." if res["pushed"] else "Simulación: no se empujó nada (use --push).")
    return 0


def _carpeta_local_de(ruta_run: str) -> Path | None:
    """Carpeta del ciclo local de un run (None si el run es remoto). Se usa para el bloqueo (decisión A)."""
    from .memoria import carpeta_ciclo
    datos = load_json(Path(ruta_run))
    if datos.get("modo") != "local":
        return None
    return carpeta_ciclo(datos["origen"]["identidad"], datos["scan_base"]["branch"])


def _con_bloqueo_si_local(ruta_run: str, cuerpo) -> int:
    """Ejecuta `cuerpo()` con el ciclo bloqueado si el run es local. Dos cierres de la misma ronda no pasan a la vez."""
    from .memoria import Bloqueo, BloqueoError
    try:
        carpeta = _carpeta_local_de(ruta_run)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}")
        return 1
    if carpeta is None:
        return cuerpo()
    try:
        with Bloqueo(carpeta):
            return cuerpo()
    except BloqueoError as exc:
        print(f"ERROR: {exc}")
        return 1


def cmd_closure(args: argparse.Namespace) -> int:
    return _con_bloqueo_si_local(args.baseline, lambda: _closure_cuerpo(args))


def _closure_cuerpo(args: argparse.Namespace) -> int:
    baseline = load_json(Path(args.baseline))
    cierre = load_json(Path(args.cierre))
    remote = args.remote or _git_output(Path(args.repo), "remote", "get-url", "origin") or None
    check = check_closure(baseline, cierre, Path(args.repo), remote=remote)
    if args.new_run:
        new_run = load_json(Path(args.new_run))
        cross_check(check, cierre, new_run, baseline)
        aviso = round_warning(new_run, max_rondas_of(new_run))
        if aviso:
            check["warnings"].append(aviso)
    out = Path(args.out) if args.out else Path(args.cierre).with_name("closure-check.json")
    save_json(out, check)
    for e in check["errors"]:
        print(f"ERROR: {e}")
    for w in check["warnings"]:
        print(f"AVISO: {w}")
    if check.get("contradicted"):
        print("CONTRADICHAS: " + ", ".join(check["contradicted"]))
    for prop in check.get("proposals", []):
        print(f"PROPUESTA del integrador: {prop['id']} como {prop['tipo']} (dato no confiable; motivo: "
              f"{prop['motivo'][:200]}). Solo el usuario la aprueba; si lo hace, regístrela con decide antes del scan.")
    print(f"Declarado: {check['claims']} | archivos cambiados: {len(check['changed_files'])} | salida: {out}")
    return 1 if check["errors"] else 0


def _git_output(repo: Path, *args: str) -> str:
    try:
        return _run(list(args), cwd=repo, check=False).stdout.strip()
    except Exception:
        return ""


def _integration_run(run: dict, res: dict, source: str, base: str, branch: str,
                     baseline: dict | None = None) -> dict:
    """Convierte el run del árbol combinado en el run de la rama: la revisión registrada es la de la rama,
    que es la que se corrige y se publica; el árbol auditado queda declarado en `integration`."""
    target = run["target"]
    local = Path(source).is_dir()
    if res.get("tree"):
        # P17: el árbol combinado se conserva y es exactamente lo auditado.
        path = res["tree"]
    else:
        path = str(Path(source).resolve()) if local else "(local)"
    target.update(path=path, revision=res["branch_revision"], dirty=False, ref=branch)
    run["integration"] = {"base": base, "branch": branch, "base_revision": res["base_revision"],
                          "branch_revision": res["branch_revision"], "merged": res["merged"],
                          "behind": res["behind"], "simulated": True,
                          "branch_files": sorted(res.get("branch_files", []))}
    if baseline is not None and res.get("tree"):
        # P1: el diff de la ronda se mide en la rama (baseline..punta de la rama), no en el árbol combinado.
        contexto_ciclo(run, baseline, Path(res["tree"]), res["branch_revision"])
    if res["merged"] != res["branch_revision"]:
        run["limitations"].append(
            f"Auditoría del árbol combinado {res['merged'][:12]} ({base} + {branch}); la revisión registrada es "
            f"'{branch}' ({res['branch_revision'][:12]}), la que se corrige y se publica.")
    ramas = set(res.get("branch_files", []))
    for f in run["findings"]:
        f["origen"] = "rama" if any(e["path"] in ramas for e in f["evidence"]) else "base"
    limitacion_heredados(run)  # se recalcula en validate --assign-ids, con los hallazgos de juicio
    if res["behind"]:
        run["limitations"].append(
            f"'{branch}' está atrasada {res['behind']} commit(s) respecto a '{base}': resultado informativo. "
            "No es apto para integrar ni se publica hasta actualizar la rama y reauditarla.")
    return run


def _simulation_out(args: argparse.Namespace) -> Path:
    """Salida por defecto de simulate, por repositorio, para que `purge <repo>` la elimine."""
    from .gitops import repo_name
    return workdir() / "simulations" / repo_name(args.source) / f"{args.branch}-sobre-{args.base}.json"


def _con_modo(run: dict, modo: str, fuente: str) -> dict:
    """La simulación registra el modo de su entrada (D-01)."""
    run["modo"] = modo
    run["origen"] = {"tipo": modo, "nombre": Path(fuente).name if modo == "local" else "", "url": "" if modo == "local" else fuente}
    return run


def _modo_de(fuente: str) -> str:
    """Modo de una entrada (D-01): la entrada decide, no el usuario."""
    from .gitops import clasificar_origen
    return clasificar_origen(fuente)[0]


def cmd_simulate(args: argparse.Namespace) -> int:
    if args.allow_behind:
        try:
            _frase_obligatoria(args.confirmacion, "--allow-behind")
        except ValueError as exc:
            print(f"ERROR: {exc}")
            return 1
    if args.scan:
        own = auditor_errors()
        if own:
            for p in own:
                print(f"ERROR: {p}")
            print("No se generaron hallazgos.")
            return 1
    baseline = load_json(Path(args.baseline)) if args.baseline else None
    modo_entrada = _modo_de(args.source)
    on_merged = (lambda path: _con_modo(run_scan(path, args.profile, ref=f"{args.base}+{args.branch}", baseline=baseline),
                                        modo_entrada, args.source)) if args.scan else None
    keep_dir = None
    if args.scan:
        from .gitops import repo_name
        import tempfile
        parent = workdir() / "integracion" / repo_name(args.source)
        parent.mkdir(parents=True, exist_ok=True)
        keep_dir = Path(tempfile.mkdtemp(prefix=utc_now().replace("-", "").replace(":", "") + "-", dir=parent))
    try:
        res = simulate_integration(args.source, args.base, args.branch, allow_behind=args.allow_behind,
                                   modo=_modo_de(args.source),
                                   on_merged=on_merged, keep_dir=keep_dir)
    except GitError as exc:
        print(f"ERROR: {exc}")
        return 1
    run = res.pop("run", None)
    if res.get("requires_confirmation"):
        print(f"ATENCIÓN: {res['reason']}")
        print("Informe al usuario y pida confirmación. Si confirma, repita el comando con --allow-behind; "
              "el resultado será informativo y no se publicará.")
        out = Path(args.out) if args.out else _simulation_out(args)
        save_json(out, res)
        return 2
    print(f"{args.branch} + {args.base}: {res['reason']}")
    if res["conflicts"]:
        print("Conflictos: " + ", ".join(res["conflicts"][:10]))
    if res["ok"]:
        print(f"Commit simulado: {res['merged']} | archivos: {len(res['files'])}")
    out = Path(args.out) if args.out else _simulation_out(args)
    save_json(out, res)
    print(f"Salida: {out}")
    if run is not None:
        run = _integration_run(run, res, args.source, args.base, args.branch, baseline)
        pendientes = memoria.consumir_pendientes(Path(args.source)) if Path(args.source).is_dir() else []
        run["confirmaciones"] = pendientes + (
            [memoria.confirmacion_entry("simulate --allow-behind", _frase_obligatoria(args.confirmacion))]
            if args.allow_behind else [])
        _avisos_ciclo(run)
        run_out = workdir() / "runs" / run["target"]["name"] / run["run_id"] / "hallazgos.json"
        save_json(run_out, run)
        if args.baseline:
            memoria.heredar(Path(args.baseline), run_out.parent)
        pending = [r["id"] for r in run["rules"] if r["status"] == "pending"]
        print(f"Run de integración: {run['run_id']} | ronda {run['round']} | hallazgos: {len(run['findings'])} | "
              f"archivo: {run_out}")
        print(f"Árbol combinado (lo auditado; se elimina con purge): {res.get('tree')}")
        if pending:
            print(f"Reglas pendientes de juicio ({len(pending)}): {', '.join(pending)}")
        if res["behind"]:
            print("AVISO: rama atrasada; el resultado es informativo y no se puede publicar.")
    return 0 if res["ok"] and not res["behind"] else 1


def _cerrar_ciclo_local(args: argparse.Namespace) -> int:
    """Modo local (D-12 y L4): cerrar el ciclo no borra ramas (no hay ramas de auditoría). Marca el ciclo cerrado."""
    from .common import load_profile, utc_now, verdict
    from .memoria import Bloqueo, BloqueoError, carpeta_ciclo
    run = load_json(Path(args.run))
    dictamen = verdict(run["findings"], load_profile(run["profile"]["name"]))
    if dictamen != "APROBADO":
        print(f"Dictamen: {dictamen}. El ciclo no está cerrado: no se cambia nada.")
        return 1
    carpeta = carpeta_ciclo(run["origen"]["identidad"], run["scan_base"]["branch"])
    try:
        with Bloqueo(carpeta):
            archivo = carpeta / "ciclo.json"
            datos = load_json(archivo)
            datos.update({"estado": "cerrado", "cerrado_utc": utc_now()})
            save_json(archivo, datos)
    except BloqueoError as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Dictamen: {dictamen}")
    print(f"Ciclo local cerrado: {carpeta}. No se borra ninguna rama del repositorio; la memoria se conserva hasta "
          "purge --ciclo.")
    return 0


def cmd_cleanup(args: argparse.Namespace) -> int:
    if args.abandoned:
        return _cleanup_abandoned(args)
    if args.run and _es_run_local(Path(args.run)):
        return _cerrar_ciclo_local(args)
    if not args.run:
        print("ERROR: indique el hallazgos.json de la ronda final (o --abandoned con --branch).")
        return 2
    final = load_json(Path(args.run))
    try:
        rep = cleanup(Path(args.repo), final, delete=args.delete, allow_observations=args.allow_observations,
                      confirmacion=args.confirmacion)
    except GitError as exc:
        print(f"ERROR: {exc}")
        return 1
    if args.delete and rep["deleted"]:
        memoria.anotar_confirmacion(Path(args.run).parent, "cleanup --delete", _frase_obligatoria(args.confirmacion))
    print(f"Dictamen: {rep['verdict']}")
    for b in rep["deleted"]:
        print(f"ELIMINADA: {b}")
    for b in rep["kept"]:
        print(f"SE ELIMINARÍA (simulación, use --delete): {b}")
    manuales = [r["branch"] for r in rep["refused"] if r["reason"].startswith("borrado rechazado")]
    manuales += [b for b in rep["kept"] if b not in manuales]
    for r in rep["refused"]:
        if not r["reason"].startswith("borrado rechazado"):
            print(f"RECHAZADA: {r['branch']}: {r['reason']}")
    for b in rep["not_in_cycle"]:
        print(f"NO TOCADA (no pertenece a este ciclo): {b}")
    for n in rep["notes"]:
        print(f"AVISO: {n}")
    if manuales:
        # L7 (D-12): el borrado manual es el camino normal cuando el proxy no permite borrar; no bloquea el cierre.
        url = _git_output(Path(args.repo), "remote", "get-url", "origin")
        enlace = enlace_ramas(url)
        print("BORRADO MANUAL (no bloquea el cierre): borre estas ramas a mano"
              + (f" en {enlace}" if enlace else " en su servidor git") + ":")
        for b in manuales:
            print(f"  - {b}")
    return 1 if any(not r["reason"].startswith("borrado rechazado") for r in rep["refused"]) else 0


def enlace_ramas(url: str) -> str | None:
    """Enlace de ramas de GitHub a partir de la URL del remoto (sin credenciales). None si no es GitHub."""
    m = re.match(r"^(?:https?://(?:[^@/]+@)?github\.com/|ssh://git@github\.com/|git@github\.com:)([^/]+)/([^/]+?)(?:\.git)?/?$",
                 url.strip())
    return f"https://github.com/{m.group(1)}/{m.group(2)}/branches" if m else None


def _cleanup_abandoned(args: argparse.Namespace) -> int:
    """Ramas audit/* de ciclos abandonados de la misma rama (decisión 20261210-limpieza-de-ciclos-abandonados)."""
    from .gitops import cleanup_abandoned
    if not args.branch:
        print("ERROR: --abandoned exige --branch (la rama del objetivo).")
        return 2
    if args.delete and not args.ramas:
        print("ERROR: --delete exige --ramas con la lista exacta de la simulación, confirmada por el usuario.")
        return 2
    confirmed = [b.strip() for b in (args.ramas or "").split(",") if b.strip()]
    try:
        rep = cleanup_abandoned(Path(args.repo), args.branch, args.run_id, delete=args.delete, confirmed=confirmed,
                                confirmacion=args.confirmacion)
    except GitError as exc:
        print(f"ERROR: {exc}")
        return 1
    for b in rep["deleted"]:
        print(f"ELIMINADA: {b}")
    for b in rep["kept"]:
        print(f"SE ELIMINARÍA (simulación; con la confirmación del usuario use --delete --ramas): {b}")
    for r in rep["refused"]:
        print(f"RECHAZADA: {r['branch']}: {r['reason']}")
    for b in rep["not_touched"]:
        print(f"NO TOCADA (otra rama o ciclo en curso): {b}")
    if not (rep["deleted"] or rep["kept"] or rep["refused"]):
        print("No hay ramas de ciclos abandonados de esta rama.")
    return 1 if rep["refused"] else 0


def cmd_merge_prompt(args: argparse.Namespace) -> int:
    final = load_json(Path(args.run))
    base = args.base or default_branch(Path(args.repo))
    branch = args.branch or final["target"].get("ref")
    text = render_merge_prompt(final, branch, base)
    if text is None:
        print(f"No hay merge pendiente: la rama auditada ({branch}) ya es la rama principal ({base}).")
        return 0
    out = ensure_outside_repo(Path(args.out) if args.out else Path(args.run).with_name("prompt-merge.md"))
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"Prompt de merge: {out} (rama {branch} -> {base})")
    return 0


def cmd_revision(args: argparse.Namespace) -> int:
    baseline = load_json(Path(args.run))
    url = args.url or baseline["target"].get("url")
    ref = args.ref or baseline["target"].get("ref")
    try:
        text = render_revision_prompt(baseline, url or "", ref or "")
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1
    out = ensure_outside_repo(Path(args.out) if args.out else Path(args.run).with_name("prompt-revision.md"))
    out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    print(f"\n(Copia también en: {out})", file=sys.stderr)
    return 0


def destino_baseline(repo: str, run_id: str) -> Path:
    """Carpeta del baseline: dentro de workdir()/runs/<nombre del repo> (C2: el nombre sale de repo_name)."""
    from .gitops import repo_name
    return workdir() / "runs" / repo_name(str(repo)) / f"baseline-{run_id}"


def cmd_baseline(args: argparse.Namespace) -> int:
    """P4: trae el baseline y las decisiones de la ronda anterior. Remoto: rama audit/<run_id>. Local (con --ref):
    la carpeta persistente del ciclo de esa rama (decisión d04)."""
    from .memoria import MemoriaCarpetaCiclo
    from .objetos import ObjetosError, identidad_repo
    from .memoria import carpeta_ciclo
    repo = Path(args.repo)
    dest_dir = destino_baseline(str(repo), args.run_id)
    try:
        if args.ref:
            path = MemoriaCarpetaCiclo(carpeta_ciclo(identidad_repo(repo), args.ref)).descargar(args.run_id, dest_dir)
        else:
            path = memoria.MemoriaRamaAuditoria(repo).descargar(args.run_id, dest_dir)
    except (ValueError, ObjetosError) as exc:
        print(f"ERROR: {exc}")
        return 1
    n = len(memoria.cargar(dest_dir))
    print(f"Baseline: {path}")
    print(f"Decisiones del ciclo: {n} (en {dest_dir / memoria.FILE})")
    return 0


def cmd_decide(args: argparse.Namespace) -> int:
    """P8: registra una decisión que el usuario aprobó en esta conversación, antes de la nueva ronda."""
    return _con_bloqueo_si_local(args.baseline, lambda: _decide_cuerpo(args))


def _decide_cuerpo(args: argparse.Namespace) -> int:
    try:
        if args.extiende:
            entry = memoria.extender(Path(args.baseline), args.finding, args.extiende, args.aprobado_por, args.motivo,
                                     confirmo_grave=args.confirmo_grave, confirmacion=args.confirmacion)
        elif not args.tipo or not args.motivo:
            raise ValueError("indique --tipo y --motivo (o --extiende con la huella de una decisión vigente).")
        else:
            entry = memoria.registrar(Path(args.baseline), args.finding, args.tipo, args.motivo, args.aprobado_por,
                                      confirmo_grave=args.confirmo_grave, confirmacion=args.confirmacion)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Decisión registrada: {entry['huella']} -> {entry['tipo']} (aprobada por {entry['approved_by']}, "
          f"{entry['approved_at']}).")
    print(f"Archivo: {Path(args.baseline).parent / memoria.FILE}")
    return 0


def cmd_skills(args: argparse.Namespace) -> int:
    if args.action == "check":
        problems = [f"portabilidad: {e}" for e in check_portability()] + [f"sincronía: {e}" for e in check_sync()]
        for e in problems:
            print(f"ERROR: {e}")
        if problems:
            print("Corrija la fuente en skills/ y ejecute: python -m dlc_audit skills sync")
            return 1
        print("Skills portables y copias sincronizadas.")
        return 0
    if args.action == "sync":
        try:
            actions = sync_skills()
        except ValueError as exc:
            print(f"ERROR: {exc}")
            return 1
        print("\n".join(actions) if actions else "Sin cambios: las copias ya coincidían con skills/.")
        return 0
    try:
        path = package_zip(out_dir=Path(args.out_dir) if args.out_dir else None)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Paquete: {path}")
    print("AVISO [No verificado]: ChatGPT no documenta el formato de subida; este es el empaquetado habitual del estándar Agent Skills.")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    try:
        info = build_demo(Path(args.out) if args.out else None)
    except FileExistsError as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Repositorio de demostración: {info['path']}")
    print(f"Commit: {info['revision']} (rama main)")
    print("El auditor debe detectar como mínimo: " + ", ".join(info["expected"]))
    print("Súbelo a un repositorio privado y vacío tuyo para probar el ciclo (ver docs/prueba-extremo-a-extremo.md).")
    return 0


def cmd_workdir(args: argparse.Namespace) -> int:
    print(workdir())
    return 0


WORKDIR_SUBDIRS = ("runs", "clones", "demo", "simulations", "packages", "integracion", "exportaciones", "publish", "hooks")


def _purgar_ciclos_cerrados(args: argparse.Namespace) -> int:
    """`purge <repo> --ciclo --confirmacion "<frase>"`: borra la memoria de los ciclos locales CERRADOS o ABANDONADOS."""
    from .common import exigir_confirmacion, ciclos_dir, borrar_arbol, PolicyError
    try:
        exigir_confirmacion(args.confirmacion)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1
    if not args.name:
        print("ERROR: indique el nombre del repositorio auditado.")
        return 2
    eliminados = 0
    for archivo in sorted(ciclos_dir().glob("*/ciclo.json")):
        datos = load_json(archivo)
        if Path(datos.get("ruta", "")).name != args.name:
            continue
        if datos.get("estado") not in ("cerrado", "abandonado"):
            print(f"NO ELIMINADO (ciclo abierto): {archivo.parent}. Ciérrelo con cleanup o abandónelo con ciclo abandonar.")
            continue
        from .memoria import Bloqueo, BloqueoError
        try:
            with Bloqueo(archivo.parent):
                borrar_arbol(archivo.parent, [ciclos_dir()])
        except (BloqueoError, PolicyError) as exc:
            print(f"ERROR: {exc}")
            return 1
        print(f"ELIMINADO: {archivo.parent}")
        eliminados += 1
    print(f"Purga de ciclos terminada: {eliminados} ciclo(s) eliminado(s).")
    return 0


def cmd_purge(args: argparse.Namespace) -> int:
    """Elimina los archivos de trabajo (informes, prompts y clones). Último paso de cada ciclo."""
    if args.ciclo:
        return _purgar_ciclos_cerrados(args)
    base = workdir()
    try:
        purge_root_is_safe(base_dlc_audit())
        purge_root_is_safe(base)
    except PolicyError as exc:
        print(f"ERROR: {exc}")
        return 2
    if args.all:
        # Solo las subcarpetas que crea la herramienta; nunca la raíz del directorio de trabajo.
        targets = [base / d for d in WORKDIR_SUBDIRS]
    else:
        if not args.name or not re.fullmatch(r"[\w.-]+", args.name) or args.name in (".", ".."):
            print("ERROR: indique el nombre del repositorio auditado (o --all).")
            return 2
        targets = [base / "runs" / args.name, base / "clones" / args.name, base / "demo" / args.name,
                   base / "integracion" / args.name, base / "simulations" / args.name, base / "exportaciones" / args.name]
    removed = 0
    for t in targets:
        if t.exists():
            try:
                borrar_arbol(t, [base])
            except PolicyError as exc:
                print(f"ERROR: {exc}")
                return 1
            print(f"ELIMINADO: {t}")
            removed += 1
    print(f"Purga terminada: {removed} carpeta(s) eliminada(s). No queda ningún registro local.")
    return 0


def cmd_ciclo_abandonar(args: argparse.Namespace) -> int:
    """`ciclo abandonar <clave> --motivo "<texto>" --confirmacion "<frase literal>"`: abandona un ciclo LOCAL abierto.
    No toca el repositorio del usuario. Un ciclo abandonado no bloquea otras ramas y `purge --ciclo` puede borrarlo.
    Decisión 20261214-modo-local-abandono-de-ciclos.md."""
    from .common import exigir_confirmacion, load_json, save_json, utc_now
    from .memoria import Bloqueo, BloqueoError
    if not re.fullmatch(r"[0-9a-f]{16}", args.clave or ""):
        print("ERROR: la clave del ciclo tiene 16 caracteres hexadecimales.")
        return 1
    archivo = ciclos_dir() / args.clave / "ciclo.json"
    if not archivo.is_file():
        print(f"ERROR: no existe el ciclo {args.clave}.")
        return 1
    try:
        frase = exigir_confirmacion(args.confirmacion)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1
    motivo = " ".join(str(args.motivo or "").split())
    if not motivo:
        print("ERROR: indique el motivo del abandono (--motivo).")
        return 1
    try:
        with Bloqueo(archivo.parent):
            datos = load_json(archivo)
            if datos.get("modo") != "local":
                print("ERROR: ciclo abandonar solo aplica a ciclos locales. Los remotos usan cleanup --abandoned.")
                return 1
            if datos.get("estado") != "abierto":
                print(f"ERROR: el ciclo está '{datos.get('estado')}'; solo se abandona un ciclo abierto.")
                return 1
            datos.update({"estado": "abandonado", "abandonado_utc": utc_now(), "motivo_abandono": motivo,
                          "frase_abandono": frase})
            save_json(archivo, datos)
    except BloqueoError as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Ciclo local abandonado: {archivo.parent}. No se modificó el repositorio del usuario.")
    print("Para reauditar la rama, purge --ciclo borra antes esta memoria (con la frase literal del usuario).")
    return 0


def cmd_ciclo(args: argparse.Namespace) -> int:
    """`ciclo liberar <clave> --confirmacion "<frase literal>"`: libera un bloqueo huérfano. Nunca automático."""
    from .memoria import Bloqueo
    if not re.fullmatch(r"[0-9a-f]{16}", args.clave or ""):
        print("ERROR: la clave del ciclo tiene 16 caracteres hexadecimales.")
        return 1
    carpeta = ciclos_dir() / args.clave
    if not carpeta.is_dir():
        print(f"ERROR: no existe el ciclo {args.clave}.")
        return 1
    try:
        Bloqueo(carpeta).liberar(args.confirmacion or "")
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Bloqueo liberado en {carpeta} (si había uno).")
    return 0
