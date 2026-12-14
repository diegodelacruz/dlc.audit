"""Operaciones git del auditor: clonar por enlace y publicar la rama de auditoría.

Reglas de seguridad:
- El código del objetivo nunca se ejecuta; los hooks de git se desactivan en el clon.
- La única escritura remota es una rama nueva `audit/<run_id>` con archivos bajo `.audit/<run_id>/`.
- Nunca se hace force push ni se escribe en la rama auditada.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

from .common import escribir_origen, ensure_outside_repo, limpiar_carpeta, load_json, sanitize_url, split_z, subcarpeta_trabajo, workdir

def no_hooks() -> list[str]:
    """Desactiva los hooks con una carpeta vacía dentro del workdir (portable; decisión d09)."""
    return ["-c", f"core.hooksPath={subcarpeta_trabajo('hooks')}"]


AUDIT_IDENTITY = ["-c", "user.name=dlc.audit", "-c", "user.email=dlc-audit@users.noreply.github.com"]


class GitError(RuntimeError):
    pass


def _run(args: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", env=env,
                          timeout=600)
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args[:3])} falló: {sanitize_url(proc.stderr.strip() or proc.stdout.strip())}")
    return proc


MSG_MODO_LOCAL = ("La fuente es una ruta local: el modo local todavía no está disponible en esta versión. "
                  "Use una URL https, ssh o git@ (decisión 20261214-modo-local-d01-modo-por-entrada).")


def clasificar_origen(texto: str) -> tuple[str, str]:
    """D-01: ("remoto", url) para https, http, ssh y git@; ("local", ruta) para cualquier otra entrada, incluidas
    las rutas de Windows, las UNC, las relativas y file://. No toca el disco."""
    if not isinstance(texto, str) or not texto.strip() or texto.startswith("-") or "\n" in texto or "\r" in texto:
        raise GitError("Fuente no válida: use una URL https, ssh o git@, o una ruta local.")
    if re.match(r"^(https?://|ssh://|git@[\w.-]+:)", texto, re.I):
        return "remoto", texto
    if re.match(r"^file://", texto, re.I):
        partes = urllib.parse.urlsplit(texto)
        if partes.netloc not in ("", "localhost"):
            raise GitError("file:// con host remoto no está soportado; use la ruta del recurso en el equipo.")
        return "local", urllib.request.url2pathname(urllib.parse.unquote(partes.path))
    return "local", texto


def safe_source(source: str) -> bool:
    """True solo para URLs remotas (D-01). Las opciones disfrazadas se rechazan antes de clasificar."""
    if not isinstance(source, str) or source.startswith("-") or "\n" in source:
        return False
    try:
        return clasificar_origen(source)[0] == "remoto"
    except GitError:
        return False


SAFE_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/@+-]*$")
RUN_ID_RE = re.compile(r"^\d{8}T\d{4,6}Z-[\w.-]+$")


def _same_repo(a: str, b: str) -> bool:
    """Compara dos orígenes (URL o ruta) ignorando credenciales, barra final y sufijo .git."""
    def norm(x: str) -> str:
        x = sanitize_url(x).rstrip("/")
        p = Path(x)
        if p.is_dir():
            x = str(p.resolve())
        return re.sub(r"\.git$", "", x)
    return norm(a) == norm(b)


def repo_name(source: str) -> str:
    """Nombre final del repositorio: nunca una ruta, ni con letra de unidad, ni UNC (C1, C2)."""
    tail = re.split(r"[/\\:]", source.rstrip("/\\"))[-1]
    tail = re.sub(r"\.git$", "", tail)
    return tail if tail not in ("", ".", "..") else "repo"


def resolve_ref(repo: Path, ref: str) -> str:
    if not SAFE_REF.match(ref) or ".." in ref:
        raise GitError(f"Referencia no válida: {ref!r}.")
    for candidate in (f"origin/{ref}", ref):
        out = _run(["rev-parse", "--verify", "-q", f"{candidate}^{{commit}}"], cwd=repo, check=False)
        if out.returncode == 0:
            return out.stdout.strip()
    raise GitError(f"No se encontró la referencia '{ref}' en el repositorio.")


def fetch(source: str, dest_root: Path, ref: str | None = None) -> dict:
    """Clona (o actualiza) `source` en dest_root/<nombre> y deja el árbol en `ref` desacoplado."""
    if clasificar_origen(source)[0] != "remoto":
        raise GitError(MSG_MODO_LOCAL)
    dest_root = ensure_outside_repo(dest_root)
    dest = dest_root / repo_name(source)
    dest_root.mkdir(parents=True, exist_ok=True)
    if (dest / ".git").is_dir():
        origin = _run(["remote", "get-url", "origin"], cwd=dest, check=False).stdout.strip()
        if not _same_repo(origin, source):
            raise GitError(f"{dest} ya contiene otro repositorio ({sanitize_url(origin)}); use otra carpeta con --dest.")
        _run([*no_hooks(), "fetch", "--all", "--prune", "--tags", "-q"], cwd=dest)
    else:
        _run([*no_hooks(), "clone", "-q", "--", source, str(dest)])
    if ref is None:
        head = _run(["symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD"], cwd=dest, check=False).stdout.strip()
        ref = head.removeprefix("origin/") or "HEAD"
    sha = resolve_ref(dest, ref) if ref != "HEAD" else _run(["rev-parse", "HEAD"], cwd=dest).stdout.strip()
    _run([*no_hooks(), "checkout", "-q", "--detach", sha], cwd=dest)
    escribir_origen(dest, "remoto", sanitize_url(source))
    return {"path": str(dest), "ref": ref, "revision": sha, "url": sanitize_url(source)}


def read_remote_file(repo: Path, ref: str, path: str) -> str:
    """Lee un archivo de una rama remota sin cambiar el árbol de trabajo."""
    return _run(["show", f"origin/{ref}:{path}"], cwd=repo).stdout


def publish(run_path: Path, push: bool = False, remote_url: str | None = None) -> dict:
    """Crea (y opcionalmente empuja) la rama audit/<run_id> con los entregables del run."""
    from .validate import validate_run  # evitar import circular

    run = load_json(run_path)
    rid = run.get("run_id")
    if not isinstance(rid, str) or not RUN_ID_RE.match(rid):
        raise GitError(f"run_id no válido ({str(rid)[:60]!r}): no se publica una ruta con ese identificador.")
    if (run.get("integration") or {}).get("behind"):
        raise GitError("La rama está atrasada respecto a la base: no se publica. Actualícela y reaudítela.")
    errors, _ = validate_run(run, final=True)
    if errors:
        raise GitError("El run no pasa validate --final: " + "; ".join(errors[:3]))
    run_dir = run_path.parent
    for needed in ("informe.md", "hallazgos.json"):
        if not (run_dir / needed).is_file():
            raise GitError(f"Falta {needed}; ejecute render antes de publicar.")

    target = Path(run["target"]["path"])
    revision = run["target"]["revision"]
    if not (target / ".git").exists() or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise GitError("El objetivo no es un clon git con revisión conocida; no se puede publicar.")
    url = remote_url or _run(["remote", "get-url", "origin"], cwd=target).stdout.strip()
    if not safe_source(url):
        raise GitError("URL remota no válida.")
    branch = f"audit/{run['run_id']}"
    prefix = f".audit/{run['run_id']}/"

    if _run(["ls-remote", "--heads", url, branch], check=False).stdout.strip():
        raise GitError(f"La rama {branch} ya existe en el remoto; cada run publica una rama nueva.")

    # Solo los entregables conocidos: nunca archivos sueltos que haya en la carpeta del run.
    files = [p for p in run_dir.rglob("*") if p.is_file() and (
        p.relative_to(run_dir).as_posix() in ("hallazgos.json", "informe.md", "prompt-integrador.md", "decisiones.json")
        or (p.parent == run_dir / "prompts" and p.suffix == ".md"))]
    work = Path(tempfile.mkdtemp(prefix="dlc-audit-publish-", dir=subcarpeta_trabajo("publish")))
    principal = None
    try:
        clone = work / "clone"
        _run([*no_hooks(), "clone", "-q", "--no-checkout", "--", str(target), str(clone)])
        # La revisión auditada puede estar solo en refs/remotes/* o desacoplada del clon de trabajo.
        _run([*no_hooks(), "fetch", "-q", str(target), "+refs/*:refs/dlc-src/*", "HEAD:refs/dlc-src/head"], cwd=clone)
        _run([*no_hooks(), "checkout", "-q", "-b", branch, revision], cwd=clone)
        for f in files:
            dest = clone / prefix / f.relative_to(run_dir).as_posix()
            dest.parent.mkdir(parents=True, exist_ok=True)
            if f == run_path:
                # La ruta local del clon no debe salir del equipo del auditor.
                public = load_json(f)
                public["target"]["path"] = "(local)"
                if isinstance(public.get("exportacion"), dict):
                    public["exportacion"]["carpeta"] = "(local)"
                dest.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
            else:
                shutil.copyfile(f, dest)
        _run(["add", "--", ".audit"], cwd=clone)
        n = len(run["findings"])
        _run([*no_hooks(), *AUDIT_IDENTITY, "commit", "-q", "-m",
              f"Auditoría {run['run_id']}: {n} hallazgo(s), ronda {run.get('round', 1)}"], cwd=clone)

        changed = split_z(_run(["diff", "--name-only", "-z", revision, "HEAD"], cwd=clone).stdout)
        outside = [c for c in changed if not c.startswith(prefix)]
        if outside or not changed:
            raise GitError(f"Guardián: la rama toca rutas fuera de {prefix}: {outside[:3]}")

        result = {"branch": branch, "base_revision": revision, "files": changed, "pushed": False, "url": sanitize_url(url)}
        if push:
            # P15: en modo remoto la rama audit/<run_id> es obligatoria (lleva el baseline y la memoria del ciclo).
            # Sin permiso de escritura se detiene: no hay flujo sin rama publicada.
            try:
                _run([*no_hooks(), "push", "-q", url, f"{branch}:refs/heads/{branch}"], cwd=clone)
            except GitError as exc:
                raise GitError(
                    f"No se pudo publicar {branch}: {str(exc)[:300]}. La rama de auditoría es obligatoria en modo "
                    "remoto: pida al usuario permiso de escritura en el repositorio auditado y repita publish --push "
                    "(decisión 20261210-rama-de-auditoria-obligatoria).") from exc
            result["pushed"] = True
        return result
    except BaseException as exc:
        principal = exc
        raise
    finally:
        limpiar_carpeta(work, [workdir()], principal)


# ---------------------------------------------------------------- ciclos abiertos (P12)

def open_cycles(repo: Path) -> list[dict]:
    """Ramas audit/* presentes en el remoto y la rama que auditaron (P12: una sola rama en ciclo a la vez).

    Lee `.audit/<run_id>/hallazgos.json` de cada rama sin cambiar el árbol. La rama auditada es
    `integration.branch` o, si no hay simulación, `target.ref`."""
    refs = _run(["for-each-ref", "--format=%(refname:strip=3)", "refs/remotes/origin/audit/"], cwd=repo,
                check=False).stdout.split()
    out = []
    for branch in sorted(refs):
        rid = branch.removeprefix("audit/")
        if not RUN_ID_RE.match(rid):
            continue
        proc = _run(["show", f"origin/{branch}:.audit/{rid}/hallazgos.json"], cwd=repo, check=False)
        try:
            data = json.loads(proc.stdout) if proc.returncode == 0 else {}
        except json.JSONDecodeError:
            data = {}
        ref = (data.get("integration") or {}).get("branch") or (data.get("target") or {}).get("ref") or "?"
        # H-08 (P1): una rama cuyo hallazgos.json no es legible es "ilegible": cuenta como abandonada, con aviso.
        out.append({"branch": branch, "ref": ref, "run_id": rid, "baseline_run_id": data.get("baseline_run_id"),
                    "ilegible": not data})
    return out


def classify_cycles(cycles: list[dict], ref: str, run_id: str | None = None) -> dict[str, list[dict]]:
    """P12: separa las ramas audit/* del remoto respecto a la rama `ref` que se va a auditar.

    - `otras`: ciclo abierto de otra rama (o de rama ilegible, por prudencia). Bloquea.
    - `abandonadas`: de la misma rama, pero fuera del ciclo en curso. Sin `run_id` (ronda 1) son todas;
      con `run_id` (reauditoría), las que no están en su cadena de `baseline_run_id`. Solo avisan.
    - `en_curso`: la cadena del ciclo en curso."""
    by_id = {c["run_id"]: c for c in cycles}
    chain: set[str] = set()
    rid = run_id
    while rid and rid in by_id and rid not in chain:
        chain.add(rid)
        rid = by_id[rid].get("baseline_run_id")
    out: dict[str, list[dict]] = {"otras": [], "abandonadas": [], "en_curso": []}
    for c in cycles:
        if c.get("ilegible") and c["run_id"] not in chain:
            out["abandonadas"].append(c)  # H-08: no bloquea; solo se limpia por nombre confirmado (P1)
        elif c["ref"] != ref:
            out["otras"].append(c)
        elif c["run_id"] in chain:
            out["en_curso"].append(c)
        else:
            out["abandonadas"].append(c)
    return out


# ---------------------------------------------------------------- cierre del ciclo

BRANCH_RE = re.compile(r"^audit/\d{8}T\d{4,6}Z-[\w.-]+$")


def default_branch(repo: Path) -> str:
    head = _run(["symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD"], cwd=repo, check=False).stdout.strip()
    return head.removeprefix("origin/") or "main"


def rama_base_por_defecto(repo: Path) -> str | None:
    """H-05 (P3): rama por defecto del remoto (HEAD de origin). None si no se puede determinar."""
    head = _run(["symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD"], cwd=repo, check=False).stdout.strip()
    return head.removeprefix("origin/") or None


def commits_atras(repo: Path, ref: str, base: str) -> int:
    """Commits de `base` que no están en `ref`: cuánto le falta a la rama para estar al día."""
    rb, rr = resolve_ref(repo, base), resolve_ref(repo, ref)
    return int(_run(["rev-list", "--count", f"{rr}..{rb}"], cwd=repo).stdout.strip())


def _remote_branch_exists(repo: Path, branch: str) -> bool:
    return _run(["rev-parse", "--verify", "-q", f"refs/remotes/origin/{branch}"], cwd=repo, check=False).returncode == 0


def cycle_branches(repo: Path, final_run: dict) -> tuple[list[dict], list[str]]:
    """Ramas audit/* del ciclo: se siguen los baseline_run_id desde el run final, leyendo cada rama del remoto."""
    found: list[dict] = []
    notes: list[str] = []
    ids: list[str] = []
    if _remote_branch_exists(repo, f"audit/{final_run['run_id']}"):
        ids.append(final_run["run_id"])
    rid, seen = final_run.get("baseline_run_id"), set(ids)
    while rid and rid not in seen:
        if not isinstance(rid, str) or not RUN_ID_RE.match(rid):
            notes.append(f"baseline_run_id inválido en la cadena ({str(rid)[:40]!r}); se detiene aquí.")
            break
        seen.add(rid)
        ids.append(rid)
        branch = f"audit/{rid}"
        if not _remote_branch_exists(repo, branch):
            notes.append(f"La rama {branch} ya no existe en el remoto; la cadena se corta aquí.")
            ids.pop()
            break
        data = json.loads(read_remote_file(repo, branch, f".audit/{rid}/hallazgos.json"))
        rid = data.get("baseline_run_id")
    for rid in ids:
        branch = f"audit/{rid}"
        data = json.loads(read_remote_file(repo, branch, f".audit/{rid}/hallazgos.json"))
        found.append({"run_id": rid, "branch": branch, "base_revision": data["target"]["revision"]})
    return found, notes


def _branch_refusal(repo: Path, branch: str, rid: str, base_revision: str) -> str | None:
    """Motivo por el que una rama audit/* no se puede borrar; None si contiene solo `.audit/<run_id>/`."""
    if not BRANCH_RE.match(branch):
        return "nombre fuera del patrón audit/<run_id>"
    tip = _run(["rev-parse", f"origin/{branch}"], cwd=repo).stdout.strip()
    # publish crea exactamente un commit cuyo padre es la revisión auditada.
    parents = _run(["rev-list", "--parents", "-n", "1", tip], cwd=repo).stdout.split()[1:]
    changed = split_z(_run(["diff", "--name-only", "-z", base_revision, tip], cwd=repo, check=False).stdout)
    outside = [c for c in changed if not c.startswith(f".audit/{rid}/")][:3]
    why = []
    if parents != [base_revision]:
        why.append("no es un único commit sobre la revisión auditada (hay commits adicionales o historia distinta)")
    if outside:
        why.append(f"cambios fuera de .audit/{rid}/: {outside}")
    if not changed:
        why.append("sin cambios")
    return "; ".join(why) or None


def _confirmar(confirmacion: str | None) -> str:
    """H-06 (Q5): frase literal obligatoria para borrar ramas. Se comprueba antes de cualquier operación git."""
    from .common import exigir_confirmacion
    try:
        return exigir_confirmacion(confirmacion)
    except ValueError as exc:
        raise GitError(str(exc)) from None


def _primer_padre(repo: Path, branch: str) -> str | None:
    return _run(["rev-parse", "-q", "--verify", f"origin/{branch}^"], cwd=repo, check=False).stdout.strip() or None


def cleanup_abandoned(repo: Path, ref: str, run_id: str | None = None, delete: bool = False,
                      confirmed: list[str] | None = None, confirmacion: str | None = None) -> dict:
    """Borra (con delete=True) las ramas audit/* de ciclos abandonados de la MISMA rama `ref`.

    Nunca toca ciclos de otras ramas ni el ciclo en curso (la cadena de `run_id`). Con delete=True exige la lista
    `confirmed`, idéntica a la que lista la simulación y que el usuario confirmó de forma explícita
    (decisión 20261210-limpieza-de-ciclos-abandonados). No guarda ningún registro."""
    if delete:
        _confirmar(confirmacion)
    _run([*no_hooks(), "fetch", "--all", "--prune", "-q"], cwd=repo)
    url = _run(["remote", "get-url", "origin"], cwd=repo).stdout.strip()
    grupos = classify_cycles(open_cycles(repo), ref, run_id)
    report = {"deleted": [], "refused": [], "kept": [], "dry_run": not delete,
              "not_touched": sorted(c["branch"] for c in grupos["otras"] + grupos["en_curso"])}
    candidatas = []
    for c in grupos["abandonadas"]:
        try:
            data = json.loads(read_remote_file(repo, c["branch"], f".audit/{c['run_id']}/hallazgos.json"))
            base = data["target"]["revision"]
        except (GitError, ValueError, KeyError, TypeError):
            # H-08 (P1): sin hallazgos.json legible, la base es el padre del commit de publicación.
            base = _primer_padre(repo, c["branch"]) if c.get("ilegible") else None
            if base is None:
                report["refused"].append({"branch": c["branch"], "reason": "sin hallazgos.json legible"})
                continue
        why = _branch_refusal(repo, c["branch"], c["run_id"], base)
        if why:
            report["refused"].append({"branch": c["branch"], "reason": why})
        else:
            candidatas.append(c["branch"])
    if delete:
        if sorted(confirmed or []) != sorted(candidatas):
            raise GitError("La lista confirmada no coincide con la simulación ("
                           f"simulación: {', '.join(sorted(candidatas)) or 'ninguna'}). Repita la simulación y "
                           "confirme con el usuario la lista exacta. No se borró nada.")
        for b in candidatas:
            try:
                _run([*no_hooks(), "push", "-q", url, "--delete", b], cwd=repo)
            except GitError as exc:
                # H-07: un fallo por rama no pierde lo ya borrado; se acumula y el resto sigue.
                report["refused"].append({"branch": b, "reason": f"borrado rechazado: {exc}"})
                continue
            report["deleted"].append(b)
        _run([*no_hooks(), "fetch", "--prune", "-q"], cwd=repo, check=False)
    else:
        report["kept"] = candidatas
    return report


def cleanup(repo: Path, final_run: dict, delete: bool = False, allow_observations: bool = False,
            confirmacion: str | None = None) -> dict:
    """Borra del remoto (con delete=True) las ramas audit/* del ciclo aprobado. No guarda ningún registro."""
    from .common import load_profile, verdict
    if delete:
        _confirmar(confirmacion)
    from .validate import validate_run

    errors, _ = validate_run(final_run, repo, final=True)
    if errors:
        raise GitError("El run final no pasa validate --final: " + "; ".join(errors[:3]))
    dictamen = verdict(final_run["findings"], load_profile(final_run["profile"]["name"]))
    allowed = ("APROBADO", "APROBADO CON OBSERVACIONES") if allow_observations else ("APROBADO",)
    if dictamen not in allowed:
        raise GitError(f"El dictamen es {dictamen}: el ciclo no está cerrado; no se borra nada.")

    _run([*no_hooks(), "fetch", "--all", "--prune", "-q"], cwd=repo)
    url = _run(["remote", "get-url", "origin"], cwd=repo).stdout.strip()
    entries, notes = cycle_branches(repo, final_run)
    report = {"verdict": dictamen, "deleted": [], "refused": [], "kept": [], "notes": notes,
              "dry_run": not delete}
    for e in entries:
        branch, rid = e["branch"], e["run_id"]
        why = _branch_refusal(repo, branch, rid, e["base_revision"])
        if why:
            report["refused"].append({"branch": branch, "reason": why})
            continue
        if delete:
            try:
                _run([*no_hooks(), "push", "-q", url, "--delete", branch], cwd=repo)
            except GitError as exc:
                report["refused"].append({"branch": branch, "reason": f"borrado rechazado: {exc}"})
                continue
            report["deleted"].append(branch)
        else:
            report["kept"].append(branch)
    if delete:
        _run([*no_hooks(), "fetch", "--prune", "-q"], cwd=repo, check=False)
    others = _run(["for-each-ref", "--format=%(refname:strip=3)", "refs/remotes/origin/audit/"], cwd=repo).stdout.split()
    mine = {e["branch"] for e in entries}
    report["not_in_cycle"] = sorted(b for b in others if b not in mine)
    return report


# ---------------------------------------------------------------- simulación de integración

def _resolve_branch(clone: Path, name: str) -> str:
    """Resuelve una rama del clon de simulación (P16), en este orden: la rama de seguimiento remoto del
    origen (`upstream/<name>`, lo subido al remoto), la rama del origen (`origin/<name>`) y la local."""
    for candidate in (f"upstream/{name}", f"origin/{name}", name):
        if _run(["rev-parse", "--verify", "-q", f"{candidate}^{{commit}}"], cwd=clone, check=False).returncode == 0:
            return candidate
    raise GitError(f"La rama '{name}' no existe en el repositorio.")


def _sha_local(repo: str, name: str) -> str:
    """SHA de una rama local del repositorio (lectura). Modo local (D-06)."""
    out = _run(["-C", str(repo), "rev-parse", "--verify", "-q", f"refs/heads/{name}^{{commit}}"], check=False)
    if out.returncode != 0:
        raise GitError(f"La rama local '{name}' no existe en el repositorio.")
    return out.stdout.strip()


def _real_remote(source: str) -> str:
    """URL del repositorio real: el `origin` del origen si es un clon local; si no, el propio origen."""
    if Path(source).is_dir():
        url = _run(["remote", "get-url", "origin"], cwd=Path(source), check=False).stdout.strip()
        if url and safe_source(url):
            return url
        return str(Path(source).resolve())
    return source


def simulate_integration(source: str, base: str, branch: str, allow_behind: bool = False,
                         on_merged=None, keep_dir: Path | None = None, modo: str = "remoto") -> dict:
    """Simula `base` + `branch` en un directorio temporal, sin escribir en el origen.

    Devuelve un dict con `ok`, `reason`, los commits implicados y, si hay merge, el commit
    resultante (`merged`) y los archivos que cambia la integración. Nunca hace push.
    Bloquea de forma inmediata si `branch` no contiene todo `base` (rama atrasada), salvo
    que `allow_behind` sea True (el usuario lo ha pedido explícitamente).

    Con `keep_dir` (P17), el árbol combinado se conserva en `keep_dir/<repo>` (`result["tree"]`) para que el
    evaluador de juicio y `validate` lean exactamente lo auditado; su `origin` apunta al repositorio real.
    """
    if modo == "remoto" and clasificar_origen(source)[0] != "remoto":
        raise GitError(MSG_MODO_LOCAL)
    for name in (base, branch):
        if not SAFE_REF.match(name) or name.startswith("-"):
            raise GitError(f"Nombre de rama no válido: {name!r}")
    if keep_dir is not None:
        keep_dir = ensure_outside_repo(keep_dir)
        keep_dir.mkdir(parents=True, exist_ok=True)
    work = keep_dir if keep_dir is not None else Path(tempfile.mkdtemp(prefix="dlc-audit-sim-", dir=subcarpeta_trabajo("simulations")))
    # Solo se borra el clon que crea esta llamada (C1): nunca una ruta recalculada.
    clone = work / repo_name(source)
    creado, keep = False, False
    principal = None
    try:
        if clone.exists():
            # Nunca se reutiliza ni se borra una carpeta ajena: la comprobación es la misma que en fetch (_same_repo).
            origen_existente = _run(["remote", "get-url", "origin"], cwd=clone, check=False).stdout.strip() \
                if (clone / ".git").is_dir() else ""
            if origen_existente and not _same_repo(origen_existente, source):
                raise GitError(f"{clone} ya contiene otro repositorio ({sanitize_url(origen_existente)}); no se usa ni se borra.")
            raise GitError(f"{clone} ya existe; cada simulación usa una carpeta nueva. No se borra.")
        creado = True
        if modo == "local":
            # D-06: ramas locales del repositorio del usuario, resueltas a SHA (solo lectura); clon sin checkout.
            base_ref = _sha_local(source, base)
            branch_ref = _sha_local(source, branch)
            _run([*no_hooks(), "clone", "-q", "--no-checkout", "--no-hardlinks", "--", source, str(clone)])
        else:
            _run([*no_hooks(), "clone", "-q", "--", source, str(clone)])
            escribir_origen(clone, "remoto", sanitize_url(source))
            # P16: las ramas que el origen solo conoce como remotas (clon de fetch) también se resuelven.
            _run([*no_hooks(), "fetch", "-q", source, "+refs/remotes/origin/*:refs/remotes/upstream/*"],
                 cwd=clone, check=False)
            _run(["remote", "set-url", "origin", _real_remote(source)], cwd=clone)
            base_ref = _resolve_branch(clone, base)
            branch_ref = _resolve_branch(clone, branch)
        base_sha = _run(["rev-parse", base_ref], cwd=clone).stdout.strip()
        branch_sha = _run(["rev-parse", branch_ref], cwd=clone).stdout.strip()
        behind = int(_run(["rev-list", "--count", f"{branch_sha}..{base_sha}"], cwd=clone).stdout.strip())
        result = {"ok": False, "reason": "", "base": base, "branch": branch,
                  "base_revision": base_sha, "branch_revision": branch_sha,
                  "behind": behind, "conflicts": [], "merged": None, "files": []}
        if behind and not allow_behind:
            result["requires_confirmation"] = True
            result["reason"] = (f"'{branch}' está atrasada: {behind} commit(s) de '{base}' no están en '{branch}'. "
                                "Hay que informar al usuario y pedir su confirmación antes de auditar.")
            return result
        _run([*no_hooks(), "checkout", "-q", "--detach", branch_sha], cwd=clone)
        merge = _run([*no_hooks(), *AUDIT_IDENTITY, "merge", "-q", "--no-ff", "--no-edit", "-m",
                      f"Simulación: {base} + {branch}", base_sha], cwd=clone, check=False)
        if merge.returncode != 0:
            conflicts = split_z(_run(["diff", "--name-only", "-z", "--diff-filter=U"], cwd=clone, check=False).stdout)
            _run(["merge", "--abort"], cwd=clone, check=False)
            result["conflicts"] = conflicts
            result["reason"] = (f"La integración de '{branch}' en '{base}' tiene conflictos "
                                f"en {len(conflicts)} archivo(s).")
            return result
        merged = _run(["rev-parse", "HEAD"], cwd=clone).stdout.strip()
        result.update(ok=True, reason="Integración limpia." if merged == branch_sha else "Integración con cambios de base.",
                      merged=merged,
                      files=split_z(_run(["diff", "--name-only", "-z", base_sha, merged], cwd=clone).stdout))
        # Archivos que aporta la rama: sirven para separar hallazgos de la rama y heredados de la base.
        result["branch_files"] = split_z(_run(["diff", "--name-only", "-z", f"{base_sha}...{branch_sha}"], cwd=clone).stdout)
        if keep_dir is not None:
            result["tree"] = str(clone)
            keep = True
        if on_merged is not None:
            # El análisis se hace dentro del árbol combinado (conservado con keep_dir o temporal).
            result["run"] = on_merged(clone)
        return result
    except BaseException as exc:
        principal = exc
        raise
    finally:
        if keep_dir is None:
            limpiar_carpeta(work, [workdir()], principal)
        elif creado and not keep:
            limpiar_carpeta(clone, [keep_dir], principal)
