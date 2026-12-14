"""Utilidades compartidas: catálogo, perfil, huella de hallazgos, git."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = "1.0"

SEVERITIES = ("critical", "high", "medium", "low", "info")
CONFIDENCES = ("verified", "inferential", "unverified")
EFFORTS = ("S", "M", "L")
RULE_STATUSES = ("evaluated", "not_applicable", "pending")
METHODS = ("deterministic", "judgment")
DETECTORS = ("scan", "agent")
EVIDENCE_TYPES = ("file", "absence", "file_size")

CONFIDENCE_LABEL = {
    "verified": "Verificado",
    "inferential": "[Inferencial]",
    "unverified": "[No verificado]",
}


class PolicyError(Exception):
    """Se intentó una acción que la política de dlc.audit prohíbe."""


def ensure_outside_repo(path: Path) -> Path:
    """Barrera: en este repositorio no se guarda ningún informe de auditoría, ni en git ni en disco."""
    resolved = Path(path).expanduser().resolve()
    try:
        resolved.relative_to(ROOT)
    except ValueError:
        return resolved
    raise PolicyError(
        f"{resolved} está dentro del repositorio dlc.audit. Este repositorio no guarda informes de auditoría "
        "bajo ningún concepto; use una ruta fuera de él (por defecto, el directorio de trabajo temporal)."
    )


def purge_root_is_safe(base: Path) -> None:
    """Barrera para purge: el directorio de trabajo no puede ser la raíz, el directorio personal,
    un ancestro del home o del repositorio (borrarlo eliminaría archivos ajenos)."""
    resolved = Path(base).expanduser().resolve()
    home = Path.home().resolve()
    root = ROOT.resolve()
    unsafe = (
        resolved == Path(resolved.anchor)
        or resolved == home
        or resolved in home.parents
        or resolved in root.parents
        or resolved == root
    )
    if unsafe:
        raise PolicyError(
            f"{resolved} no es un directorio de trabajo válido: purge se niega a borrarlo. "
            "Fije DLC_AUDIT_WORKDIR en una carpeta dedicada."
        )


LIMITE_RUTA = 240


def base_dlc_audit(env=None, plataforma: str | None = None, home: Path | None = None) -> Path:
    """Carpeta persistente de dlc.audit (decisión 20261214-modo-local-d03). DLC_AUDIT_WORKDIR la fija."""
    env = os.environ if env is None else env
    if env.get("DLC_AUDIT_WORKDIR"):
        return Path(env["DLC_AUDIT_WORKDIR"])
    plataforma = plataforma or sys.platform
    home = Path(home) if home is not None else Path.home()
    if plataforma.startswith("win"):
        local = env.get("LOCALAPPDATA")
        return (Path(local) if local else home / "AppData" / "Local") / "dlc-audit"
    if plataforma == "darwin":
        return home / "Library" / "Application Support" / "dlc-audit"
    estado = env.get("XDG_STATE_HOME")
    return (Path(estado) if estado else home / ".local" / "state") / "dlc-audit"


def workdir() -> Path:
    """Trabajo purgable (clones, exportaciones, simulaciones, runs), fuera del repositorio."""
    return ensure_outside_repo(base_dlc_audit() / "trabajo")


def ciclos_dir() -> Path:
    """Memoria de los ciclos del modo local: persistente, no se purga hasta cerrar el ciclo."""
    return ensure_outside_repo(base_dlc_audit() / "ciclos")


def aviso_ruta_larga(ruta: Path) -> str | None:
    """Decisión d-rutas-largas: aviso (no error) por encima de 240 caracteres."""
    texto = str(ruta)
    if len(texto) > LIMITE_RUTA:
        return (f"la ruta tiene {len(texto)} caracteres (más de {LIMITE_RUTA}); en Windows puede fallar sin rutas "
                f"largas habilitadas: {texto[:80]}...")
    return None


def subcarpeta_trabajo(nombre: str) -> Path:
    """Subcarpeta de trabajo dentro de workdir() (H-12: nada de tempfile fuera del directorio de trabajo)."""
    if not re.fullmatch(r"[a-z]+", nombre):
        raise ValueError(f"nombre de subcarpeta no válido: {nombre!r}")
    path = ensure_outside_repo(workdir() / nombre)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _normalizada(path: Path) -> Path:
    """Ruta resuelta y en forma comparable: en Windows y macOS la comparación no distingue mayúsculas."""
    return Path(os.path.normcase(str(Path(path).resolve())))


def _es_union(path: Path) -> bool:
    """Unión de directorios de Windows (existe desde Python 3.12); en otros sistemas, siempre False."""
    check = getattr(os.path, "isjunction", None)
    return bool(check and check(str(path)))


def _quitar_solo_lectura(func, path, exc: BaseException) -> None:
    """Reintenta una vez quitando el bit de solo lectura (objetos de .git en Windows). Si falla, propaga."""
    if not isinstance(exc, OSError):
        raise exc
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        func(path)
    except OSError:
        raise exc


def borrar_arbol(ruta: Path, raices: Iterable[Path]) -> None:
    """Único punto de borrado recursivo de dlc.audit (decisión 20261214-modo-local-d07-proteccion-borrado).

    Solo borra si `ruta` está estrictamente dentro de una de las `raices` y no es ni un enlace, ni una
    unión de directorios, ni una raíz. Si no se cumple, lanza PolicyError y no borra nada.
    """
    ruta = Path(ruta)
    if ruta.is_symlink() or _es_union(ruta):
        raise PolicyError(f"{ruta} es un enlace o una unión de directorios: no se borra.")
    if not ruta.exists():
        return
    objetivo = _normalizada(ruta)
    permitida = False
    for raiz in raices:
        base = _normalizada(Path(raiz))
        if objetivo == base:
            raise PolicyError(f"{ruta} es una raíz protegida: no se borra.")
        if base in objetivo.parents:
            permitida = True
    if not permitida:
        raise PolicyError(f"{ruta} está fuera de las carpetas de trabajo permitidas: no se borra.")
    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(ruta, onexc=_quitar_solo_lectura)
        else:
            shutil.rmtree(ruta, onerror=lambda f, p, info: _quitar_solo_lectura(f, p, info[1]))
    except OSError as exc:
        raise PolicyError(f"No se pudo borrar {ruta}: {exc}") from exc


MIN_PYTHON = (3, 11)
MIN_GIT = (2, 25, 0)
AUTO = object()


def version_git() -> tuple[int, ...] | None:
    """Versión de git instalada (tupla), o None si no está o no responde."""
    try:
        out = subprocess.run(["git", "--version"], capture_output=True, encoding="utf-8", errors="replace",
                             timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", out.stdout) if out.returncode == 0 else None
    return tuple(int(x or 0) for x in m.groups()) if m else None


def _texto(version: tuple[int, ...]) -> str:
    return ".".join(str(x) for x in version)


def comprobar_entorno(py: tuple[int, ...] | None = None, git: object = AUTO) -> list[str]:
    """Versiones mínimas (decisión 20261214-modo-local-d08). Lista vacía si el entorno sirve."""
    py = tuple(py or sys.version_info[:3])
    if git is AUTO:
        git = version_git()
    errores = []
    if py[:2] < MIN_PYTHON:
        errores.append(f"dlc.audit: se requiere Python >= {_texto(MIN_PYTHON)} (encontrado: {_texto(py)}).")
    if git is None:
        errores.append(f"dlc.audit: git no está instalado o no responde; se requiere git >= {_texto(MIN_GIT)}.")
    elif tuple(git) < MIN_GIT:
        errores.append(f"dlc.audit: se requiere git >= {_texto(MIN_GIT)} (encontrado: {_texto(tuple(git))}).")
    return errores


def limpiar_carpeta(ruta: Path, raices: Iterable[Path], principal: BaseException | None) -> None:
    """Para `finally` (riesgo 4): si ya hay un error principal, un fallo de limpieza no lo oculta;
    se añade como nota al error original. Sin error principal, el fallo se propaga."""
    try:
        borrar_arbol(ruta, raices)
    except PolicyError as fallo:
        if principal is None:
            raise
        principal.add_note(f"Aviso: la limpieza de {ruta} también falló: {fallo}")


ORIGEN_FILE = "dlc-audit-origen.json"


def escribir_origen(clon: Path, modo: str, url: str) -> None:
    """Metadatos de origen en el .git del clon (decisión D-01 revisada): nunca en el repositorio del usuario."""
    directorio = Path(clon) / ".git"
    if not directorio.is_dir():
        raise ValueError(f"{clon} no es un clon con .git: no se escriben metadatos de origen.")
    (directorio / ORIGEN_FILE).write_text(json.dumps({"modo": modo, "url": url}, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8", newline="\n")


def leer_origen(clon: Path) -> dict | None:
    archivo = Path(clon) / ".git" / ORIGEN_FILE
    if not archivo.is_file():
        return None
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    return datos if isinstance(datos, dict) else None


def texto_utf8(raw: bytes) -> str:
    """Único punto de decodificación de texto del análisis, la exportación y validate (defecto D1): UTF-8 sin BOM
    (un BOM inicial EF BB BF se quita), finales de línea normalizados (\r\n y \r a \n). Así un archivo con y sin BOM
    dan el mismo texto, las mismas huellas y ningún extracto con U+FEFF."""
    return raw.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


# BOM que identifican UTF-16/UTF-32 (decisión 20261214-codificaciones-no-soportadas). UTF-32 va antes que UTF-16
# porque FF FE 00 00 empieza igual que el BOM de UTF-16 LE.
BOM_NO_SOPORTADOS = ((b"\xff\xfe\x00\x00", "UTF-32"), (b"\x00\x00\xfe\xff", "UTF-32"),
                     (b"\xff\xfe", "UTF-16"), (b"\xfe\xff", "UTF-16"))


def codificacion_no_soportada(raw: bytes) -> str | None:
    """"UTF-16" o "UTF-32" si el archivo empieza con su BOM; None en otro caso."""
    for bom, nombre in BOM_NO_SOPORTADOS:
        if raw.startswith(bom):
            return nombre
    return None


def texto_analizable(raw: bytes) -> str | None:
    """Mismo punto de decodificación que texto_utf8, con la comprobación de codificación antes. None si no se analiza."""
    if codificacion_no_soportada(raw):
        return None
    return texto_utf8(raw)


def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8-sig") as fh:
        return json.load(fh)


def save_json(path: Path, data: dict) -> None:
    path = ensure_outside_repo(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def load_profile(name: str = "default", root: Path = ROOT) -> dict:
    path = root / "profiles" / f"{name}.json"
    if not path.is_file():
        raise SystemExit(f"Perfil no encontrado: {path}")
    return load_json(path)


def round_warning(run: dict, max_rondas: int | None) -> str | None:
    """Aviso si la ronda del run supera el máximo del ciclo. Nunca bloquea el flujo."""
    if not max_rondas:
        return None
    n = run.get("round", 1)
    if n <= max_rondas:
        return None
    return (f"la ronda {n} supera el máximo de {max_rondas} por ciclo "
            "(docs/decisiones/20261201-maximo-de-rondas.md). Decide con el usuario: "
            "cerrar aceptando limitaciones o ampliar el límite con una decisión escrita.")


def max_rondas_of(run: dict, root: Path = ROOT) -> int | None:
    """Máximo de rondas del perfil con el que se generó el run."""
    return load_profile(run["profile"]["name"], root).get("max_rondas")


def load_catalog(profile: dict, root: Path = ROOT, as_of: dt.date | None = None) -> dict:
    """Devuelve {rule_id: rule} con reglas vigentes y habilitadas en el perfil."""
    # H-15: fecha UTC, como las excepciones (scan) y approved_at (memoria).
    as_of = as_of or dt.datetime.now(dt.timezone.utc).date()
    rules: dict[str, dict] = {}
    for name in profile["catalogs"]:
        path = root / "rules" / f"{name}.json"
        if not path.is_file():
            raise SystemExit(f"Catálogo no encontrado: {path}")
        for rule in load_json(path)["rules"]:
            if rule["id"] in profile.get("disabled_rules", []):
                continue
            if dt.date.fromisoformat(rule["valid_from"]) > as_of:
                continue
            if rule.get("valid_to") and dt.date.fromisoformat(rule["valid_to"]) < as_of:
                continue
            rule = dict(rule)
            rule["severity"] = profile.get("severity_overrides", {}).get(rule["id"], rule["severity"])
            rules[rule["id"]] = rule
    return rules


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def finding_id(rule_id: str, evidence: list[dict]) -> str:
    """Huella estable: regla + tipo + ruta + extracto normalizado (sin líneas)."""
    first = evidence[0]
    raw = "|".join([rule_id, first["type"], first["path"], normalize(first.get("excerpt", ""))])
    return f"{rule_id}-{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:10]}"


def finding_key(finding: dict) -> tuple[str, str, str]:
    """Clave lógica de un hallazgo: regla + tipo de evidencia + ruta (sin texto citado ni línea)."""
    first = finding["evidence"][0]
    return finding["rule_id"], first.get("type", ""), first.get("path", "")


def _line_order(finding: dict) -> tuple[int, str]:
    first = finding["evidence"][0]
    return first.get("line_start", 0), finding["id"]


def match_findings(baseline: list[dict], current: list[dict]) -> dict:
    """Vincula hallazgos de dos rondas: primero por id y luego por clave lógica.

    Devuelve {"pairs": [(anterior, actual)], "new": [...], "resolved": [...]}.
    """
    by_id = {f["id"]: f for f in current}
    pairs: list[tuple[dict, dict]] = []
    left_old: list[dict] = []
    used: set[str] = set()
    for old in baseline:
        cur = by_id.get(old["id"])
        if cur is not None and cur["id"] not in used:
            used.add(cur["id"])
            pairs.append((old, cur))
        else:
            left_old.append(old)
    left_new = [f for f in current if f["id"] not in used]
    groups: dict[tuple, list[dict]] = {}
    for f in left_new:
        groups.setdefault(finding_key(f), []).append(f)
    for g in groups.values():
        g.sort(key=_line_order)
    resolved: list[dict] = []
    for old in sorted(left_old, key=_line_order):
        candidates = groups.get(finding_key(old))
        if candidates:
            pairs.append((old, candidates.pop(0)))
        else:
            resolved.append(old)
    new = [f for g in groups.values() for f in g]
    return {"pairs": pairs, "new": new, "resolved": resolved}


def exigir_confirmacion(frase: object) -> str:
    """H-06 (Q5): la frase literal con la que el usuario confirma una acción sensible. Se normaliza y se guarda;
    el código no puede verificar que la haya escrito el usuario (decisión 20261214-confirmacion-literal-del-usuario)."""
    texto = " ".join(str(frase or "").split())
    if len(texto) < 8 or (texto.startswith("<") and texto.endswith(">")):
        raise ValueError("falta la frase literal de confirmación del usuario (--confirmacion), con al menos 8 "
                         "caracteres y sin marcadores <...>. Pregunte al usuario y use sus palabras.")
    return texto


def split_z(out: str) -> list[str]:
    """Rutas de git producidas con `-z`: separadas por NUL y sin entrecomillar (H-01)."""
    return [p for p in out.split("\0") if p]


def _git(path: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(path), *args],
            capture_output=True, encoding="utf-8", errors="replace", timeout=30, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def git_info(path: Path) -> dict:
    revision = _git(path, "rev-parse", "HEAD")
    status = _git(path, "status", "--porcelain")
    return {"revision": revision or "no-git", "dirty": bool(status)}


def remote_errors(path: Path) -> list[str]:
    """Regla 12: solo se audita lo commiteado y presente en el remoto. Lista vacía si se puede auditar.

    La presencia en el remoto se comprueba con las referencias remotas del clon (sin red): el commit
    debe estar contenido en alguna rama remota conocida. `fetch` deja esas referencias al día."""
    if _git(path, "rev-parse", "--is-inside-work-tree") != "true":
        return [f"{path} no es un repositorio git: el auditor solo audita lo que está en el remoto. "
                "Use `fetch <url>` y audite el clon."]
    errors = []
    if _git(path, "status", "--porcelain"):
        errors.append("Hay cambios sin commit. Haga commit y push al remoto; el auditor solo audita lo commiteado "
                      "y subido.")
    if not _git(path, "remote"):
        errors.append("El repositorio no tiene remoto. Súbalo (por ejemplo a GitHub) y audítelo con `fetch <url>`.")
    elif not _git(path, "branch", "-r", "--contains", "HEAD"):
        errors.append("El commit actual no está en ninguna rama remota conocida. Haga push y vuelva a ejecutar "
                      "`fetch <url>`.")
    return errors


def sanitize_url(url: str) -> str:
    """Quita credenciales incrustadas (https://usuario:token@host/...) antes de registrar una URL."""
    # H-10: sin ancla, para sanear también un mensaje de error de git que incluya la URL en mitad del texto.
    return re.sub(r"([a-z][a-z0-9+.-]*://)[^/@\s]+@", r"\1", url.strip(), flags=re.I)


def current_ref(path: Path) -> str:
    """Nombre de la rama actual; 'HEAD' si está desacoplado."""
    return _git(path, "rev-parse", "--abbrev-ref", "HEAD") or "no-git"


def line_key(line: str) -> str:
    """Huella de una línea (P7): sha1 del texto normalizado, truncado. Permite verificar una ocurrencia
    sin copiar su texto al informe."""
    return hashlib.sha1(normalize(line).encode("utf-8")).hexdigest()[:10]


def es_heredado(finding: dict) -> bool:
    """Hallazgo en un archivo que la rama no toca (viene de la base). Es informativo para la rama."""
    motivo = (finding.get("bloqueo") or {}).get("motivo")
    return motivo == "heredado" or (motivo is None and finding.get("origen") == "base")


# Motivos de no bloqueo que no se piden al integrador: no son de su rama, no son reales o ya se aceptaron.
# H-03 (Q1): fuera_del_diff y regla_cambiada son informativos: no se piden al integrador ni se exigen en el cierre.
# H-21: la política vive en profiles/*.json (clave `observaciones`); estos valores son solo el respaldo por defecto.
NO_CORREGIBLES_DEFECTO = ("heredado", "falso_positivo", "limitacion_aceptada", "fuera_del_diff", "regla_cambiada")


def motivo_de(finding: dict, profile: dict | None = None) -> str | None:
    """Motivo de no bloqueo del hallazgo (P18): el del campo calculado o, si falta, el clasificado al vuelo."""
    if "bloqueo" in finding:
        return finding["bloqueo"].get("motivo")
    from .bloqueo import clasificar
    return clasificar(finding, profile or {})["motivo"]


def politica_observaciones(profile: dict | None = None) -> dict:
    """H-21: motivos no corregibles y grupos del informe, desde el perfil o, si faltan, por defecto."""
    obs = (profile or {}).get("observaciones") or {}
    no_corregibles = tuple(obs.get("no_corregibles", NO_CORREGIBLES_DEFECTO))
    grupos = (tuple((g["clave"], g["titulo"], tuple(g["motivos"])) for g in obs["grupos"]) if obs.get("grupos")
              else GRUPOS_OBSERVACION_DEFECTO)
    return {"no_corregibles": no_corregibles, "grupos": grupos}


def corregibles(findings: list[dict], profile: dict | None = None) -> list[dict]:
    """Hallazgos que el integrador debe atender en la rama: se excluyen los heredados de la base, los falsos
    positivos aprobados, las limitaciones aceptadas y los informativos (H-03)."""
    no_corregibles = politica_observaciones(profile)["no_corregibles"]
    return [f for f in findings if not es_heredado(f) and motivo_de(f) not in no_corregibles]


# Grupos de observaciones (no bloqueantes) del informe, por motivo de `bloqueo`. Valores por defecto (H-21).
GRUPOS_OBSERVACION_DEFECTO = (
    ("pendientes", "Observaciones pendientes (no bloquean, pero siguen abiertas)", ("severidad", "no_verificado", "max_rondas")),
    ("decididas", "Resueltas por decisión del usuario (falso positivo aprobado, limitación aceptada)",
     ("falso_positivo", "limitacion_aceptada")),
    ("heredadas", "Heredadas de la base", ("heredado",)),
    ("informativas", "Informativas (fuera del diff, regla cambiada en el ciclo)", ("fuera_del_diff", "regla_cambiada")),
)


def grupos_observacion(findings: list[dict], profile: dict) -> dict[str, list[dict]]:
    """Separa los hallazgos en `bloqueantes` y en los cuatro grupos de observaciones. Solo `pendientes` cuenta
    como "observación" en el texto del dictamen."""
    grupos = politica_observaciones(profile)["grupos"]
    out: dict[str, list[dict]] = {"bloqueantes": []}
    out.update({k: [] for k, _, _ in grupos})
    for f in findings:
        if is_blocking(f, profile):
            out["bloqueantes"].append(f)
            continue
        motivo = motivo_de(f, profile)
        key = next((k for k, _, motivos in grupos if motivo in motivos), "pendientes")
        out[key].append(f)
    return out


def is_blocking(finding: dict, profile: dict) -> bool:
    """Lee el campo calculado `bloqueo` (P18). Un hallazgo sin el campo se clasifica al vuelo sin contexto
    de ciclo (runs antiguos o construidos a mano)."""
    if "bloqueo" in finding:
        return bool(finding["bloqueo"]["bloquea"])
    from .bloqueo import clasificar
    return clasificar(finding, profile)["bloquea"]


# Motivos que no cuentan como observación pendiente del dictamen (Q3 y P2): falso positivo aprobado, heredado de la
# base e informativos (fuera del diff, regla cambiada). Siguen listados en el informe, en su grupo.
SIN_OBSERVACION = ("falso_positivo", "heredado", "fuera_del_diff", "regla_cambiada")


def verdict(findings: list[dict], profile: dict) -> str:
    """Dictamen a partir del campo `bloqueo`. Heredados, informativos y falsos positivos aprobados no cuentan."""
    reales = [f for f in findings if motivo_de(f, profile) not in SIN_OBSERVACION]
    if not reales:
        return "APROBADO"
    if any(is_blocking(f, profile) for f in reales):
        return "NO APROBADO"
    return "APROBADO CON OBSERVACIONES"


def utc_now_us() -> str:
    """Instante UTC con microsegundos (decisión 20261214-resolucion-temporal-microsegundos): aprobaciones e inicios de ronda."""
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
