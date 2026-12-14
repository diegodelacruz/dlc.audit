"""CLI: python -m dlc_audit {scan,validate,render} ..."""

from __future__ import annotations

import argparse
import json
import sys

from . import memoria
from .ciclo import (
    cmd_baseline,
    cmd_ciclo,
    cmd_ciclo_abandonar,
    cmd_cleanup,
    cmd_closure,
    cmd_decide,
    cmd_demo,
    cmd_fetch,
    cmd_guardia,
    cmd_merge_prompt,
    cmd_publish,
    cmd_purge,
    cmd_render,
    cmd_revision,
    cmd_scan,
    cmd_simulate,
    cmd_skills,
    cmd_validate,
    cmd_workdir,
)
from .common import PolicyError, comprobar_entorno
from .gitops import GitError


def main(argv: list[str] | None = None) -> int:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="dlc_audit", description="Auditor externo de repositorios: no modifica el código auditado.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("guardia", help="Comprueba que la evaluación de juicio no cambió el objetivo ni dlc.audit.")
    p.add_argument("action", choices=("antes", "despues"))
    p.add_argument("run", help="hallazgos.json del run.")
    p.add_argument("--repo", required=True, help="Clon del repositorio objetivo.")
    p.set_defaults(func=cmd_guardia)

    p = sub.add_parser("ciclo", help="Gestión de ciclos locales.")
    psub = p.add_subparsers(dest="accion", required=True)
    q = psub.add_parser("liberar", help="Libera un bloqueo huérfano con la frase literal del usuario.")
    q.add_argument("clave", help="Clave del ciclo (16 caracteres hexadecimales).")
    q.add_argument("--confirmacion", default=None, help="Frase literal del usuario que confirma la liberación.")
    q.set_defaults(func=cmd_ciclo)
    q = psub.add_parser("abandonar", help="Abandona un ciclo local abierto (no toca el repositorio del usuario).")
    q.add_argument("clave", help="Clave del ciclo (16 caracteres hexadecimales; la última parte de la carpeta del ciclo).")
    q.add_argument("--motivo", required=True, help="Motivo del abandono, en palabras del usuario.")
    q.add_argument("--confirmacion", default=None, help="Frase literal del usuario que autoriza el abandono.")
    q.set_defaults(func=cmd_ciclo_abandonar)

    p = sub.add_parser("scan", help="Inventario y reglas deterministas.")
    p.add_argument("target", help="Ruta del clon del repositorio objetivo (no se modifica).")
    p.add_argument("--out", help="Ruta de hallazgos.json (por defecto, el directorio de trabajo temporal; nunca dentro de dlc.audit).")
    p.add_argument("--profile", default="default")
    p.add_argument("--ref", help="Nombre de la rama auditada (por defecto, la rama actual del clon).")
    p.add_argument("--baseline", help="hallazgos.json de la ronda anterior (fija ronda y baseline).")
    p.add_argument("--base", help="Rama base contra la que se mide el atraso (por defecto, HEAD de origin).")
    p.add_argument("--allow-behind", action="store_true", help="Audita aunque la rama esté atrasada. Solo con confirmación del usuario.")
    p.add_argument("--confirmacion", help="Frase literal con la que el usuario confirma --allow-behind.")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("validate", help="Valida estructura, catálogo y evidencia.")
    p.add_argument("run")
    p.add_argument("--target", help="Sobrescribe la ruta del objetivo.")
    p.add_argument("--assign-ids", action="store_true", help="Calcula ids faltantes y guarda.")
    p.add_argument("--final", action="store_true", help="Exige run completo (sin reglas pendientes).")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("render", help="Genera informe.md y prompts/.")
    p.add_argument("run")
    p.add_argument("--out-dir", help="Por defecto, la carpeta del run.")
    p.add_argument("--target")
    p.add_argument("--baseline", help="hallazgos.json de una auditoría anterior.")
    p.add_argument("--closure", help="closure-check.json generado por el comando closure.")
    p.add_argument("--force", action="store_true", help="Renderiza aunque falle la validación (borradores).")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("fetch", help="Clona por enlace y deja el árbol en la rama o commit indicado.")
    p.add_argument("source", help="URL del repositorio (https/ssh) o ruta local.")
    p.add_argument("--ref", help="Rama, etiqueta o commit (por defecto, la rama por defecto del remoto).")
    p.add_argument("--dest", help="Carpeta de clones (por defecto, el directorio de trabajo temporal).")
    p.add_argument("--run-id", help="Reauditoría: run_id del cierre. Sus ramas audit/* son el ciclo en curso.")
    p.add_argument("--allow-open-cycle", action="store_true",
                   help="Continúa aunque otra rama tenga un ciclo abierto. Solo con confirmación explícita del usuario.")
    p.add_argument("--confirmacion", help="Frase literal con la que el usuario confirma esta acción (su texto, no uno inventado).")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("publish", help="Publica la rama audit/<run_id> en el repositorio auditado.")
    p.add_argument("run")
    p.add_argument("--push", action="store_true", help="Empuja la rama. Sin esto solo simula.")
    p.add_argument("--remote-url", help="Sobrescribe la URL del remoto (por defecto, origin del clon).")
    p.set_defaults(func=cmd_publish)

    p = sub.add_parser("simulate", help="Simula la integración de una rama en otra, sin escribir en el origen.")
    p.add_argument("source", help="Repositorio (ruta local o URL).")
    p.add_argument("--base", default="main", help="Rama destino (por defecto main).")
    p.add_argument("--branch", required=True, help="Rama que se quiere integrar.")
    p.add_argument("--scan", action="store_true",
                   help="Audita el árbol combinado y guarda el run de la rama en el directorio de trabajo.")
    p.add_argument("--profile", default="default", help="Perfil de reglas (por defecto default).")
    p.add_argument("--baseline", help="hallazgos.json de la ronda anterior: el run sale como ronda N+1.")
    p.add_argument("--allow-behind", action="store_true",
                   help="Permite simular aunque la rama esté atrasada; solo si el usuario lo pide explícitamente.")
    p.add_argument("--out", help="Ruta del JSON de salida (por defecto, en el directorio de trabajo).")
    p.add_argument("--confirmacion", help="Frase literal con la que el usuario confirma esta acción (su texto, no uno inventado).")
    p.set_defaults(func=cmd_simulate)

    p = sub.add_parser("closure", help="Verifica el cierre del integrador contra el repositorio.")
    p.add_argument("--baseline", required=True, help="hallazgos.json de la ronda auditada.")
    p.add_argument("--cierre", required=True, help="cierre.json entregado por el integrador.")
    p.add_argument("--repo", required=True, help="Clon del repositorio (con la rama del integrador ya traída).")
    p.add_argument("--remote", help="URL del remoto donde se comprueba la punta de la rama (por defecto, origin).")
    p.add_argument("--new-run", help="hallazgos.json de la re-auditoría, para detectar correcciones contradichas.")
    p.add_argument("--out")
    p.set_defaults(func=cmd_closure)

    p = sub.add_parser("cleanup", help="Elimina las ramas audit/* de un ciclo aprobado (no guarda registros).")
    p.add_argument("run", nargs="?", help="hallazgos.json de la ronda final (dictamen APROBADO). No con --abandoned.")
    p.add_argument("--repo", required=True, help="Clon del repositorio auditado.")
    p.add_argument("--delete", action="store_true", help="Elimina las ramas del remoto. Sin esto solo simula.")
    p.add_argument("--allow-observations", action="store_true", help="Acepta también APROBADO CON OBSERVACIONES.")
    p.add_argument("--abandoned", action="store_true",
                   help="Ramas audit/* de ciclos abandonados de la misma rama (--branch). Nunca otras ramas ni el ciclo en curso.")
    p.add_argument("--branch", help="Con --abandoned: rama del objetivo.")
    p.add_argument("--run-id", help="Con --abandoned: run_id del ciclo en curso (su cadena no se toca).")
    p.add_argument("--ramas", help="Con --abandoned --delete: lista exacta (separada por comas) que el usuario confirmó.")
    p.add_argument("--confirmacion", help="Frase literal con la que el usuario confirma esta acción (su texto, no uno inventado).")
    p.set_defaults(func=cmd_cleanup)

    p = sub.add_parser("merge-prompt", help="Genera el prompt para que el integrador integre la rama aprobada.")
    p.add_argument("run", help="hallazgos.json de la ronda final aprobada.")
    p.add_argument("--repo", required=True, help="Clon del repositorio auditado.")
    p.add_argument("--branch", help="Rama a integrar (por defecto, la auditada en la ronda final).")
    p.add_argument("--base", help="Rama principal (por defecto, la rama por defecto del remoto).")
    p.add_argument("--out")
    p.set_defaults(func=cmd_merge_prompt)

    p = sub.add_parser("revision", help="Genera el prompt inmutable para una auditoría completa, desde un baseline.")
    p.add_argument("run", help="hallazgos.json de la ronda anterior (baseline).")
    p.add_argument("--url", help="URL del repositorio (por defecto, la del baseline).")
    p.add_argument("--ref", help="Rama a auditar (por defecto, la del baseline).")
    p.add_argument("--out")
    p.set_defaults(func=cmd_revision)

    p = sub.add_parser("baseline", help="Trae el baseline y las decisiones del ciclo desde la rama audit/<run_id>.")
    p.add_argument("repo", help="Clon del repositorio auditado (ya traído con fetch).")
    p.add_argument("--run-id", required=True, help="run_id de la ronda anterior.")
    p.add_argument("--ref", default=None, help="Rama del ciclo local (modo local: el baseline sale de la carpeta del ciclo).")
    p.set_defaults(func=cmd_baseline)

    p = sub.add_parser("decide", help="Registra un falso positivo o una limitación aprobados por el usuario.")
    p.add_argument("baseline", help="hallazgos.json de la ronda anterior (baseline); con --extiende, el de la ronda actual.")
    p.add_argument("--finding", required=True, help="id (huella) del hallazgo.")
    p.add_argument("--tipo", choices=memoria.TIPOS, help="Obligatorio salvo con --extiende (hereda el tipo).")
    p.add_argument("--motivo", help="Obligatorio salvo con --extiende (hereda el motivo).")
    p.add_argument("--extiende", help="Huella de una decisión vigente que se extiende a este hallazgo de la ronda "
                                      "actual (misma regla y ruta). Vale en esta ronda; solo con aprobación del usuario.")
    p.add_argument("--confirmo-grave", action="store_true",
                   help="Falso positivo sobre un hallazgo de approval.always_block. Solo con la confirmación literal "
                        "del usuario en la conversación para ese hallazgo concreto.")
    p.add_argument("--aprobado-por", required=True, help="Quién aprobó (el usuario).")
    p.add_argument("--confirmacion", help="Frase literal con la que el usuario confirma esta acción (su texto, no uno inventado).")
    p.set_defaults(func=cmd_decide)

    p = sub.add_parser("skills", help="Valida, sincroniza o empaqueta las skills portables (skills/ es la fuente).")
    p.add_argument("action", choices=("check", "sync", "package"))
    p.add_argument("--out-dir", help="Solo package: carpeta de salida (por defecto, el directorio temporal; nunca dentro de dlc.audit).")
    p.set_defaults(func=cmd_skills)

    p = sub.add_parser("demo", help="Genera un repositorio ficticio con defectos conocidos para probar el ciclo completo.")
    p.add_argument("--out", help="Carpeta destino (por defecto, el directorio temporal; nunca dentro de dlc.audit).")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("workdir", help="Muestra el directorio de trabajo temporal (fuera del repositorio).")
    p.set_defaults(func=cmd_workdir)

    p = sub.add_parser("purge", help="Elimina los archivos de trabajo de un repositorio auditado. Último paso del ciclo.")
    p.add_argument("name", nargs="?", help="Nombre del repositorio auditado.")
    p.add_argument("--all", action="store_true", help="Elimina todo el directorio de trabajo.")
    p.add_argument("--ciclo", action="store_true", help="Elimina la memoria de los ciclos locales CERRADOS del repositorio.")
    p.add_argument("--confirmacion", default=None, help="Frase literal del usuario (con --ciclo).")
    p.set_defaults(func=cmd_purge)

    args = parser.parse_args(argv)
    errores = comprobar_entorno()
    if errores:
        for error in errores:
            print(f"ERROR: {error}")
        return 2
    try:
        return args.func(args)
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"ERROR: no se encontró {exc.filename or exc}.")
    except json.JSONDecodeError as exc:
        print(f"ERROR: JSON inválido ({exc}).")
    except (GitError, PolicyError) as exc:
        print(f"ERROR: {exc}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
