"""Inventario y detectores deterministas. Solo lee el repositorio objetivo."""
from __future__ import annotations

import ast
import fnmatch
import json
import os
import re
from pathlib import Path

from . import __version__
from .common import (
    SCHEMA_VERSION, ROOT, _git, current_ref, finding_id, git_info, load_catalog, load_profile,
    sanitize_url, utc_now,
)

MAX_TEXT_BYTES = 1_000_000
SQL_EXT = {".sql", ".pks", ".pkb", ".pls", ".plb", ".prc", ".fnc", ".trg", ".vw", ".pck"}
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz", ".tar", ".whl", ".exe",
              ".dll", ".so", ".xlsx", ".xls", ".docx", ".pptx", ".ico", ".woff", ".woff2", ".pyc"}
MAX_EVIDENCE = 3
JS_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue"}
# Dependencias de package.json que activan un dominio de framework.
FRAMEWORK_DEPS = {
    "react": "react", "vue": "vue", "@angular/core": "angular", "next": "nextjs",
    "express": "node", "@nestjs/core": "node", "fastify": "node", "koa": "node",
}
LOCKFILES = ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml")


# ---------------------------------------------------------------- contexto

class Ctx:
    def __init__(self, target: Path, files: list[str], sizes: dict[str, int]):
        self.target = target
        self.files = files
        self.sizes = sizes
        self._cache: dict[str, str | None] = {}
        self.limitations: list[str] = []

    def read(self, rel: str) -> str | None:
        if rel not in self._cache:
            path = self.target / rel
            if Path(rel).suffix.lower() in BINARY_EXT or self.sizes.get(rel, 0) > MAX_TEXT_BYTES:
                self._cache[rel] = None
            else:
                try:
                    self._cache[rel] = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    self._cache[rel] = None
        return self._cache[rel]

    def has(self, rel: str) -> bool:
        return rel in self.files

    def root_files(self) -> list[str]:
        return [f for f in self.files if "/" not in f]


def is_skill_file(rel: str) -> bool:
    return Path(rel).name == "SKILL.md"


def is_agent_file(rel: str) -> bool:
    return bool(re.search(r"(^|/)(\.claude/)?agents/[^/]+\.md$", rel))


def domains_of(rel: str) -> set[str]:
    domains: set[str] = set()
    suffix = Path(rel).suffix.lower()
    if (is_skill_file(rel) or is_agent_file(rel) or any(d in f"/{rel}" for d in ("/.claude/", "/.claude-plugin/", "/.agents/"))):
        domains.add("skills-agentes")
    if suffix in SQL_EXT:
        domains.add("sql-plsql")
    if suffix == ".py":
        domains.add("python")
    if suffix in JS_EXT:
        domains.add("javascript")
    if suffix == ".vue":
        domains.add("vue")
    return domains


def package_domains(ctx: Ctx) -> dict[str, set[str]]:
    """{ruta del package.json: dominios de framework} según sus dependencias."""
    out: dict[str, set[str]] = {}
    for rel in ctx.files:
        if Path(rel).name != "package.json":
            continue
        try:
            data = json.loads(ctx.read(rel) or "{}")
        except json.JSONDecodeError:
            ctx.limitations.append(f"{rel} no es JSON válido; sus dependencias no se analizan.")
            continue
        if not isinstance(data, dict):
            continue
        doms: set[str] = set()
        for section in ("dependencies", "devDependencies"):
            deps = data.get(section)
            if isinstance(deps, dict):
                doms |= {FRAMEWORK_DEPS[n] for n in deps if n in FRAMEWORK_DEPS}
        if doms:
            out[rel] = doms
    return out


def walk(target: Path, exclude_globs: list[str]) -> tuple[list[str], dict[str, int], list[str]]:
    files: list[str] = []
    sizes: dict[str, int] = {}
    excluded: list[str] = []
    for dirpath, dirnames, filenames in os.walk(target):
        rel_dir = Path(dirpath).relative_to(target).as_posix()
        kept = []
        for d in sorted(dirnames):
            rel = d if rel_dir == "." else f"{rel_dir}/{d}"
            if any(fnmatch.fnmatch(rel + "/x", g) or fnmatch.fnmatch(rel, g.rstrip("/*")) for g in exclude_globs):
                excluded.append(rel + "/")
            else:
                kept.append(d)
        dirnames[:] = kept
        for name in sorted(filenames):
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            if any(fnmatch.fnmatch(rel, g) for g in exclude_globs):
                excluded.append(rel)
                continue
            full = Path(dirpath) / name
            if full.is_symlink():
                continue
            files.append(rel)
            sizes[rel] = full.stat().st_size
    return files, sizes, excluded


# ---------------------------------------------------------------- helpers de hallazgos

def file_ev(path: str, start: int, end: int, excerpt: str, redacted: bool = False) -> dict:
    ev = {"type": "file", "path": path, "line_start": start, "line_end": end,
          "excerpt": excerpt[:300]}
    if redacted:
        ev["redacted"] = True
    return ev


def absence_ev(path: str, note: str) -> dict:
    return {"type": "absence", "path": path, "note": note}


def file_size_ev(path: str, size_bytes: int, note: str = "") -> dict:
    ev = {"type": "file_size", "path": path, "size_bytes": size_bytes}
    if note:
        ev["note"] = note
    return ev


def make_finding(rule: dict, evidence: list[dict], description: str | None = None,
                 confidence: str = "verified", group: str | None = None) -> dict:
    return {
        "rule_id": rule["id"], "rule_version": rule["version"], "severity": rule["severity"],
        "confidence": confidence, "title": rule["title"],
        "description": description or rule["description"],
        "evidence": evidence, "recommendation": rule["remediation"], "effort": rule["effort"],
        "change_group": group or rule["id"], "detected_by": "scan", "status": "open",
    }


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def span_evidence(path: str, text: str, start: int, end: int) -> dict:
    lines = text.splitlines()
    ls, le = line_of(text, start), line_of(text, max(start, end - 1))
    le = min(le, ls + 4)
    return file_ev(path, ls, le, "\n".join(lines[ls - 1:le]))


def mask_sql(text: str) -> str:
    """Reemplaza comentarios por espacios y el contenido de cadenas por guiones bajos (conservando sus comillas y los saltos de línea).

    Las cadenas no se vacían con espacios: una cadena al inicio o al final de línea parecería sangría con espacios
    o una coma final y produciría falsos positivos en los detectores de formato."""
    pattern = re.compile(r"--[^\n]*|/\*.*?\*/|'(?:''|[^'])*'", re.S)

    def fill(m: re.Match) -> str:
        lit = m.group(0)
        if lit.startswith("'"):
            # Se conservan las comillas como delimitador: así una cadena pegada a una palabra
            # ("immediate'...'") no funde ambos tokens y los detectores con \b siguen coincidiendo.
            return "'" + re.sub(r"[^\n]", "_", lit[1:-1]) + "'"
        return re.sub(r"[^\n]", " ", lit)

    return pattern.sub(fill, text)


def parse_frontmatter(text: str) -> dict | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    data: dict[str, str] = {}
    key = None
    for line in lines[1:]:
        if line.strip() == "---":
            return data
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            val = m.group(2).strip()
            data[key] = "" if val in (">", "|", ">-", "|-") else val.strip("\"'")
        elif key and line.startswith((" ", "\t")):
            data[key] = (data[key] + " " + line.strip()).strip()
    return None


# ---------------------------------------------------------------- detectores transversales

SECRET_PATTERNS = [
    ("clave de acceso AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("token de GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("clave privada", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("credencial asignada", re.compile(
        r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\b"
        r"\s*[:=]\s*['\"]([^'\"\s]{8,})['\"]")),
]
PLACEHOLDER = re.compile(r"(?i)^(x+|\*+|changeme|change_me|your[_-].*|example.*|<.*>|\$\{.*\}|\{\{.*\}\}|none|null|dummy.*|test.*)$")


def _redact_line(line: str, spans: list[tuple[int, int]]) -> str:
    """Sustituye por [REDACTED] cada tramo secreto (se fusionan los solapados)."""
    merged: list[list[int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    for start, end in reversed(merged):
        line = line[:start] + "[REDACTED]" + line[end:]
    return line


def d_secrets(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel in ctx.files:
        text = ctx.read(rel)
        if not text:
            continue
        lines = text.splitlines()
        by_line: dict[int, list[tuple[int, int]]] = {}
        labels: set[str] = set()
        total = 0
        for label, pat in SECRET_PATTERNS:
            for m in pat.finditer(text):
                if m.groups() and PLACEHOLDER.match(m.group(1)):
                    continue
                g = 1 if m.groups() else 0
                ln = line_of(text, m.start(g))
                line_start = text.rfind("\n", 0, m.start(g)) + 1
                by_line.setdefault(ln, []).append((m.start(g) - line_start, m.end(g) - line_start))
                labels.add(label)
                total += 1
        if not by_line:
            continue
        # Una evidencia por línea, con TODAS las credenciales de esa línea redactadas.
        evidence = [file_ev(rel, ln, ln, _redact_line(lines[ln - 1], spans).strip(), redacted=True)
                    for ln, spans in sorted(by_line.items())[:MAX_EVIDENCE]]
        out.append(make_finding(rule, evidence,
                                f"Se detectaron {total} posibles credenciales ({', '.join(sorted(labels))}). "
                                "El valor se omite en el informe.", group="secretos"))
    return out


def d_readme(ctx: Ctx, rule: dict) -> list[dict]:
    readmes = [f for f in ctx.root_files() if f.lower().startswith("readme")]
    if not readmes:
        return [make_finding(rule, [absence_ev("README.md", "No existe README en la raíz.")], group="documentacion")]
    text = ctx.read(readmes[0]) or ""
    if len(text.strip()) < 200:
        return [make_finding(rule, [file_ev(readmes[0], 1, max(1, len(text.splitlines())), text.strip()[:300])],
                             "El README tiene menos de 200 caracteres.", confidence="inferential",
                             group="documentacion")]
    return []


def d_changelog(ctx: Ctx, rule: dict) -> list[dict]:
    if any(f.lower().startswith("changelog") for f in ctx.root_files()):
        return []
    return [make_finding(rule, [absence_ev("CHANGELOG.md", "No existe CHANGELOG en la raíz.")], group="documentacion")]


def d_gitignore(ctx: Ctx, rule: dict) -> list[dict]:
    if ctx.has(".gitignore"):
        return []
    return [make_finding(rule, [absence_ev(".gitignore", "No existe .gitignore en la raíz.")], group="higiene")]


def d_tests_ci(ctx: Ctx, rule: dict) -> list[dict]:
    has_tests = any(re.search(r"(^|/)(tests?|spec|__tests__)/|(^|/)test_[^/]+\.py$|_test\.py$|\.(test|spec)\.[cm]?[jt]sx?$|(^|/)utplsql", f, re.I)
                    for f in ctx.files)
    has_ci = any(f.startswith(".github/workflows/") or f in (".gitlab-ci.yml", "Jenkinsfile", "azure-pipelines.yml")
                 for f in ctx.files)
    if has_tests or has_ci:
        return []
    return [make_finding(rule, [absence_ev("tests/", "No se encontraron pruebas ni pipeline de CI.")],
                         confidence="inferential", group="calidad")]


def d_large_files(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel in ctx.files:
        if ctx.sizes[rel] > MAX_TEXT_BYTES:
            mb = ctx.sizes[rel] / 1_000_000
            out.append(make_finding(rule, [file_size_ev(rel, ctx.sizes[rel], f"Tamaño {mb:.1f} MB; excede 1 MB.")],
                                    f"El archivo pesa {mb:.1f} MB.", group="higiene"))
            ctx.limitations.append(f"No se analizó el contenido de {rel} (más de 1 MB).")
    return out


# ---------------------------------------------------------------- detectores skills y agentes

def _skill_like(ctx: Ctx):
    for rel in ctx.files:
        if is_skill_file(rel) or is_agent_file(rel):
            text = ctx.read(rel)
            if text is not None:
                yield rel, text, parse_frontmatter(text)


def d_skl_frontmatter(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, fm in _skill_like(ctx):
        missing = [k for k in ("name", "description") if not (fm or {}).get(k)]
        if fm is None or missing:
            what = "no tiene frontmatter" if fm is None else f"faltan: {', '.join(missing)}"
            first = text.splitlines()[0] if text.strip() else ""
            out.append(make_finding(rule, [file_ev(rel, 1, 1, first)], f"{rel}: {what}.", group="frontmatter"))
    return out


def d_skl_name(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, fm in _skill_like(ctx):
        name = (fm or {}).get("name")
        if not name:
            continue
        problems = []
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
            problems.append("formato inválido (usa minúsculas, números y guiones; máximo 64)")
        if is_skill_file(rel) and Path(rel).parent.name not in ("", ".") and Path(rel).parent.name != name:
            problems.append(f"no coincide con la carpeta '{Path(rel).parent.name}'")
        if problems:
            ln = next((i for i, l in enumerate(text.splitlines(), 1) if l.startswith("name:")), 1)
            out.append(make_finding(rule, [file_ev(rel, ln, ln, text.splitlines()[ln - 1])],
                                    f"name '{name}': {'; '.join(problems)}.", group="frontmatter"))
    return out


def d_skl_desc_length(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, fm in _skill_like(ctx):
        desc = (fm or {}).get("description", "")
        if len(desc) > 1024:
            ln = next((i for i, l in enumerate(text.splitlines(), 1) if l.startswith("description:")), 1)
            out.append(make_finding(rule, [file_ev(rel, ln, ln, text.splitlines()[ln - 1])],
                                    f"La descripción tiene {len(desc)} caracteres (límite 1024).", group="frontmatter"))
    return out


def d_skl_agent_tools(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, fm in _skill_like(ctx):
        if is_agent_file(rel) and fm is not None and "tools" not in fm:
            out.append(make_finding(rule, [file_ev(rel, 1, 1, text.splitlines()[0])],
                                    f"{rel} no declara tools: hereda todas las herramientas.", group="permisos"))
    return out


def _settings_json(ctx: Ctx):
    """(ruta, texto, dict) de los ajustes de Claude Code versionados."""
    for rel in ctx.files:
        if not re.search(r"(^|/)\.claude/settings[^/]*\.json$", rel):
            continue
        text = ctx.read(rel)
        if not text:
            continue
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            ctx.limitations.append(f"{rel} no es JSON válido; no se evaluaron SKL-008 ni SKL-016.")
            continue
        yield rel, text, data if isinstance(data, dict) else {}


def _line_with(text: str, needle: str) -> tuple[int, str] | None:
    for i, line in enumerate(text.splitlines(), 1):
        if needle in line:
            return i, line
    return None


def d_skl_permissions(ctx: Ctx, rule: dict) -> list[dict]:
    """Permiso Bash sin restricción (A-17): `Bash` y `Bash(*)` son equivalentes."""
    out = []
    for rel, text, data in _settings_json(ctx):
        bad = [v for v in data.get("permissions", {}).get("allow", []) if v in ("Bash", "Bash(*)")]
        ev = []
        for token in bad[:MAX_EVIDENCE]:
            hit = _line_with(text, f'"{token}"')
            if hit:
                ev.append(file_ev(rel, hit[0], hit[0], hit[1]))
        if ev:
            out.append(make_finding(rule, ev, f"{rel}: permiso sin restricción ({', '.join(bad)}).", group="permisos"))
    return out


def d_skl_bypass(ctx: Ctx, rule: dict) -> list[dict]:
    """defaultMode bypassPermissions en ajustes de proyecto o locales (sin efecto, A-20)."""
    out = []
    for rel, text, data in _settings_json(ctx):
        if data.get("permissions", {}).get("defaultMode") == "bypassPermissions":
            hit = _line_with(text, "bypassPermissions")
            if hit:
                out.append(make_finding(rule, [file_ev(rel, hit[0], hit[0], hit[1])],
                                        f"{rel} declara defaultMode bypassPermissions.", group="permisos"))
    return out


RESERVED_WORDS = ("claude", "anthropic")
RESERVED_NAMES = ("synced", "anthropic-skills")
XML_LIKE = re.compile(r"<[^>]*>")
SPEC_FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}


def _skills_only(ctx: Ctx):
    for rel, text, fm in _skill_like(ctx):
        if is_skill_file(rel) and fm is not None:
            yield rel, text, fm


def _fm_line(text: str, pattern: str) -> tuple[int, str] | None:
    """Primera línea del frontmatter que cumple el patrón."""
    lines = text.splitlines()
    for i, line in enumerate(lines[1:], 2):
        if line.strip() == "---":
            break
        if re.search(pattern, line):
            return i, line
    return None


def d_skl_reserved_names(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, fm in _skills_only(ctx):
        name = fm.get("name", "")
        problems = []
        if any(w in name.lower() for w in RESERVED_WORDS):
            problems.append("contiene una palabra reservada (claude o anthropic)")
        if name in RESERVED_NAMES:
            problems.append("es un nombre reservado")
        if "<" in name or ">" in name:
            problems.append("contiene < o >")
        hit = _fm_line(text, r"^name:") if problems else None
        if hit:
            out.append(make_finding(rule, [file_ev(rel, hit[0], hit[0], hit[1])],
                                    f"name '{name}' {'; '.join(problems)}.", group="frontmatter"))
    return out


def d_skl_xml_tags(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, fm in _skills_only(ctx):
        if XML_LIKE.search(fm.get("name", "")) or XML_LIKE.search(fm.get("description", "")):
            hit = _fm_line(text, r"<[^>]*>")
            if hit:
                out.append(make_finding(rule, [file_ev(rel, hit[0], hit[0], hit[1])],
                                        f"{rel}: name o description contienen etiquetas tipo XML.", group="frontmatter"))
    return out


def d_skl_unknown_fields(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, fm in _skills_only(ctx):
        extra = sorted(set(fm) - SPEC_FIELDS)
        if extra:
            hit = _fm_line(text, rf"^{re.escape(extra[0])}:")
            if hit:
                out.append(make_finding(rule, [file_ev(rel, hit[0], hit[0], hit[1])],
                                        f"{rel}: campos fuera de la especificación abierta: {', '.join(extra)}.",
                                        group="frontmatter"))
    return out


def d_skl_length(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, _ in _skill_like(ctx):
        n = len(text.splitlines())
        if is_skill_file(rel) and n > 500:
            out.append(make_finding(rule, [file_ev(rel, 500, 501, "\n".join(text.splitlines()[499:501]))],
                                    f"{rel} tiene {n} líneas (límite recomendado 500).", group="estructura"))
    return out


def d_skl_links(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    link = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")
    for rel, text, _ in _skill_like(ctx):
        broken = []
        in_fence = False
        for i, line in enumerate(text.splitlines(), 1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for m in link.finditer(line):
                ref = m.group(1)
                if re.match(r"^[a-z][a-z0-9+.-]*:", ref) or ref.startswith(("/", "$")):
                    continue
                dest = os.path.normpath(os.path.join(os.path.dirname(rel), ref)).replace(os.sep, "/")
                if dest not in ctx.files and not any(f.startswith(dest + "/") for f in ctx.files):
                    broken.append((i, line, ref))
        if broken:
            ev = [file_ev(rel, i, i, line) for i, line, _ in broken[:MAX_EVIDENCE]]
            out.append(make_finding(rule, ev, f"{rel}: {len(broken)} enlace(s) rotos ({', '.join(r for *_, r in broken[:MAX_EVIDENCE])}).",
                                    group="referencias"))
    return out


# ---------------------------------------------------------------- detectores SQL/PL-SQL

def _sql_files(ctx: Ctx):
    for rel in ctx.files:
        if Path(rel).suffix.lower() in SQL_EXT:
            text = ctx.read(rel)
            if text is not None:
                yield rel, text, mask_sql(text)


def _per_file(ctx: Ctx, rule: dict, line_pred, desc: str, confidence: str, group: str) -> list[dict]:
    out = []
    for rel, text, masked in _sql_files(ctx):
        raw_lines = text.splitlines()
        hits = [i for i, ml in enumerate(masked.splitlines(), 1) if line_pred(ml)]
        if hits:
            ev = [file_ev(rel, i, i, raw_lines[i - 1]) for i in hits[:MAX_EVIDENCE]]
            out.append(make_finding(rule, ev, f"{rel}: {len(hits)} línea(s). {desc}", confidence=confidence, group=group))
    return out


def d_sql_indent(ctx: Ctx, rule: dict) -> list[dict]:
    return _per_file(ctx, rule, lambda l: bool(re.match(r"^\t* +\S", l)),
                     "Indentación con espacios.", "verified", "formato-sql")


KEYWORDS = ("SELECT FROM WHERE AND OR INSERT INTO UPDATE DELETE CREATE REPLACE PROCEDURE FUNCTION PACKAGE "
            "BEGIN END IS AS EXCEPTION WHEN THEN ELSE ELSIF IF LOOP DECLARE CURSOR RETURN VALUES SET JOIN "
            "LEFT RIGHT INNER OUTER ON GROUP ORDER HAVING UNION COMMIT ROLLBACK").split()
KW_RE = re.compile(r"\b(?:" + "|".join(KEYWORDS) + r")\b")


def d_sql_case(ctx: Ctx, rule: dict) -> list[dict]:
    return _per_file(ctx, rule, lambda l: bool(KW_RE.search(l)),
                     "Palabras reservadas en mayúsculas.", "inferential", "formato-sql")


def d_sql_commas(ctx: Ctx, rule: dict) -> list[dict]:
    return _per_file(ctx, rule, lambda l: bool(re.search(r",\s*$", l)),
                     "Comas al final de línea.", "inferential", "formato-sql")


def _regex_per_file(ctx: Ctx, rule: dict, pattern: re.Pattern, desc: str, confidence: str, group: str) -> list[dict]:
    out = []
    for rel, text, masked in _sql_files(ctx):
        matches = list(pattern.finditer(masked))
        if matches:
            ev = [span_evidence(rel, text, m.start(), m.end()) for m in matches[:MAX_EVIDENCE]]
            out.append(make_finding(rule, ev, f"{rel}: {len(matches)} ocurrencia(s). {desc}",
                                    confidence=confidence, group=group))
    return out


def d_sql_where(ctx: Ctx, rule: dict) -> list[dict]:
    return _regex_per_file(ctx, rule, re.compile(r"\bwhere\s+(?!1\s*=\s*1\b)", re.I),
                           "WHERE sin 1 = 1.", "inferential", "formato-sql")


def d_sql_dynamic(ctx: Ctx, rule: dict) -> list[dict]:
    return _regex_per_file(ctx, rule, re.compile(r"\bexecute\s+immediate\b[^;]*\|\|", re.I),
                           "execute immediate con concatenación.", "inferential", "seguridad-sql")


def d_sql_when_others(ctx: Ctx, rule: dict) -> list[dict]:
    return _regex_per_file(ctx, rule, re.compile(r"\bwhen\s+others\s+then\s+null\s*;", re.I),
                           "Excepción silenciada.", "verified", "excepciones-sql")


def d_sql_select_star(ctx: Ctx, rule: dict) -> list[dict]:
    return _regex_per_file(ctx, rule, re.compile(r"\bselect\s+\*", re.I),
                           "select *.", "inferential", "calidad-sql")


# ---------------------------------------------------------------- detectores Python

def _py_trees(ctx: Ctx):
    for rel in ctx.files:
        if rel.endswith(".py"):
            text = ctx.read(rel)
            if text is None:
                continue
            try:
                yield rel, text, ast.parse(text)
            except SyntaxError:
                ctx.limitations.append(f"{rel} no se pudo analizar (error de sintaxis); sin chequeos PYT.")


def _py_ev(rel: str, text: str, node: ast.AST) -> dict:
    lines = text.splitlines()
    start = node.lineno
    end = min(getattr(node, "end_lineno", start) or start, start + 4)
    return file_ev(rel, start, end, "\n".join(lines[start - 1:end]))


def d_py_requirements(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel in ctx.files:
        if not re.search(r"(^|/)requirements[^/]*\.txt$", rel):
            continue
        text = ctx.read(rel) or ""
        bad = []
        for i, line in enumerate(text.splitlines(), 1):
            s = line.strip()
            if not s or s.startswith(("#", "-", "git+")) or "==" in s or " @ " in s:
                continue
            bad.append((i, line))
        if bad:
            out.append(make_finding(rule, [file_ev(rel, i, i, l) for i, l in bad[:MAX_EVIDENCE]],
                                    f"{rel}: {len(bad)} dependencia(s) sin versión exacta.", group="dependencias"))
    return out


def d_py_except(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, tree in _py_trees(ctx):
        hits = [n for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler)
                and (n.type is None or all(isinstance(b, ast.Pass) for b in n.body))]
        if hits:
            out.append(make_finding(rule, [_py_ev(rel, text, n) for n in hits[:MAX_EVIDENCE]],
                                    f"{rel}: {len(hits)} manejador(es) genérico(s) o vacío(s).", group="excepciones-py"))
    return out


def d_py_sql_interpolation(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, tree in _py_trees(ctx):
        hits = []
        for n in ast.walk(tree):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and n.func.attr in ("execute", "executemany", "read_sql", "read_sql_query") and n.args):
                a = n.args[0]
                if (isinstance(a, ast.JoinedStr) or (isinstance(a, ast.BinOp) and isinstance(a.op, (ast.Add, ast.Mod)))
                        or (isinstance(a, ast.Call) and isinstance(a.func, ast.Attribute) and a.func.attr == "format")):
                    hits.append(n)
        if hits:
            out.append(make_finding(rule, [_py_ev(rel, text, n) for n in hits[:MAX_EVIDENCE]],
                                    f"{rel}: {len(hits)} consulta(s) con texto interpolado.",
                                    confidence="inferential", group="seguridad-py"))
    return out


def d_py_s3_hardcode(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    pat = re.compile(r"""["']s3a?://[A-Za-z0-9._-]+""")
    for rel in ctx.files:
        if not rel.endswith(".py"):
            continue
        text = ctx.read(rel) or ""
        hits = [(i, l) for i, l in enumerate(text.splitlines(), 1)
                if pat.search(l) and not l.lstrip().startswith("#")]
        if hits:
            out.append(make_finding(rule, [file_ev(rel, i, i, l) for i, l in hits[:MAX_EVIDENCE]],
                                    f"{rel}: {len(hits)} ruta(s) S3 fija(s).", confidence="inferential",
                                    group="parametrizacion-py"))
    return out


def d_py_dangerous_calls(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text, tree in _py_trees(ctx):
        hits = []
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            if isinstance(f, ast.Name) and f.id in ("eval", "exec"):
                hits.append(n)
            elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
                if f.value.id == "os" and f.attr == "system":
                    hits.append(n)
                elif f.value.id == "subprocess" and any(
                        k.arg == "shell" and isinstance(k.value, ast.Constant) and k.value.value is True
                        for k in n.keywords):
                    hits.append(n)
        if hits:
            out.append(make_finding(rule, [_py_ev(rel, text, n) for n in hits[:MAX_EVIDENCE]],
                                    f"{rel}: {len(hits)} llamada(s) peligrosa(s).", group="seguridad-py"))
    return out


def _js_files(ctx: Ctx, exts: set[str] = JS_EXT):
    for rel in ctx.files:
        if Path(rel).suffix.lower() in exts:
            text = ctx.read(rel)
            if text is not None:
                yield rel, text


def _js_code_lines(text: str):
    """(número, línea) de las líneas que no son solo comentario."""
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s and not s.startswith(("//", "/*", "*")):
            yield i, line


def _js_finding(rule: dict, rel: str, hits: list[tuple[int, str]], desc: str,
                confidence: str = "inferential", group: str | None = None) -> dict:
    return make_finding(rule, [file_ev(rel, i, i, l.strip()) for i, l in hits[:MAX_EVIDENCE]],
                        f"{rel}: {len(hits)} línea(s). {desc}", confidence=confidence, group=group)


JS_DYNAMIC = re.compile(r"""\beval\s*\(|\bnew\s+Function\s*\(|\bset(?:Timeout|Interval)\s*\(\s*['"`]""")
JS_EXEC = re.compile(r"""\bexec(?:Sync)?\s*\(\s*(?:`|[A-Za-z_$][\w$.]*\s*[,)]|['"][^'"]*['"]\s*\+)|\bshell\s*:\s*true\b""")
LOOSE_SPEC = re.compile(r"^\s*(\^|~|\*|latest|[<>]|x\b)")
RANDOM_CALL = re.compile(r"Math\.random\s*\(")
SECURITY_WORD = re.compile(r"(?i)token|secret|passw|session|nonce|\botp\b|salt|api.?key|clave|csrf")
PUBLIC_SECRET = re.compile(r"\b(?:NEXT_PUBLIC_|VITE_|REACT_APP_|VUE_APP_|NG_APP_)[A-Z0-9_]*"
                           r"(?:SECRET|PASSWORD|PRIVATE_KEY|API_KEY|TOKEN)[A-Z0-9_]*\b")
CORS_WILDCARD = re.compile(r"""origin\s*:\s*(?:['"]\*['"]|true\b)""")
CORS_CREDENTIALS = re.compile(r"credentials\s*:\s*true\b")
SANITIZER = re.compile(r"DOMPurify|sanitize|\bxss\(", re.I)
VUE_HTML = re.compile(r"v-html\s*=")
BYPASS = re.compile(r"\bbypassSecurityTrust(?:Html|Script|Style|Url|ResourceUrl)\s*\(")


def d_js_dynamic_exec(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text in _js_files(ctx):
        hits = [(i, l) for i, l in _js_code_lines(text) if JS_DYNAMIC.search(l)]
        if hits:
            out.append(_js_finding(rule, rel, hits, "Ejecución dinámica de código con cadenas.", group="seguridad-js"))
    return out


def d_js_shell_injection(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text in _js_files(ctx):
        if "child_process" not in text:
            continue
        hits = [(i, l) for i, l in _js_code_lines(text) if JS_EXEC.search(l)]
        if hits:
            out.append(_js_finding(rule, rel, hits, "Comando del sistema con entrada variable o con shell activo.",
                                   group="seguridad-js"))
    return out


def d_js_deps(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel in ctx.files:
        if Path(rel).name != "package.json":
            continue
        text = ctx.read(rel) or ""
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        lines = text.splitlines()
        loose: list[dict] = []
        for section in ("dependencies", "devDependencies"):
            deps = data.get(section)
            if not isinstance(deps, dict):
                continue
            for name, spec in deps.items():
                if isinstance(spec, str) and LOOSE_SPEC.match(spec):
                    idx = next((i for i, l in enumerate(lines, 1) if f'"{name}"' in l), None)
                    if idx:
                        loose.append(file_ev(rel, idx, idx, lines[idx - 1].strip()))
        folder = Path(rel).parent.as_posix()
        locks = [f"{folder}/{lf}" if folder != "." else lf for lf in LOCKFILES]
        missing = not any(lock in ctx.files for lock in locks)
        if not loose and not missing:
            continue
        # La ausencia se verifica contra el archivo de bloqueo esperado; los alternativos se listan en la nota.
        ev = ([absence_ev(locks[0], f"No hay archivo de bloqueo junto a {rel} (alternativas: "
                                    f"{', '.join(LOCKFILES[1:])}).")]
              if missing else []) + loose
        note = " Sin archivo de bloqueo." if missing else ""
        out.append(make_finding(rule, ev[:MAX_EVIDENCE],
                                f"{rel}: {len(loose)} dependencia(s) con rango de versión.{note}",
                                group="dependencias-js"))
    return out


def d_js_weak_random(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text in _js_files(ctx):
        hits = [(i, l) for i, l in _js_code_lines(text) if RANDOM_CALL.search(l) and SECURITY_WORD.search(l)]
        if hits:
            out.append(_js_finding(rule, rel, hits, "Math.random junto a un valor de seguridad.",
                                   group="criptografia-js"))
    return out


def d_js_public_env_secret(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel in ctx.files:
        suffix = Path(rel).suffix.lower()
        if not (Path(rel).name.startswith(".env") or suffix in JS_EXT or suffix in {".html", ".json"}):
            continue
        text = ctx.read(rel)
        if text is None:
            continue
        hits = []
        for i, line in enumerate(text.splitlines(), 1):
            m = PUBLIC_SECRET.search(line)
            if m:
                # El valor nunca se copia al informe: solo el nombre de la variable.
                hits.append((i, f"{m.group(0)}=[REDACTED]" if "=" in line else m.group(0)))
        if hits:
            ev = [file_ev(rel, i, i, excerpt, redacted=True) for i, excerpt in hits[:MAX_EVIDENCE]]
            out.append(make_finding(rule, ev, f"{rel}: {len(hits)} variable(s) de secreto con prefijo público.",
                                    confidence="inferential", group="secretos-publicos"))
    return out


def d_node_cors(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text in _js_files(ctx):
        if not CORS_CREDENTIALS.search(text):
            continue
        hits = [(i, l) for i, l in _js_code_lines(text) if CORS_WILDCARD.search(l)]
        if hits:
            out.append(_js_finding(rule, rel, hits, "Origen comodín o reflejado con credenciales habilitadas.",
                                   group="cors-node"))
    return out


def d_react_dangerous_html(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text in _js_files(ctx, {".jsx", ".tsx", ".js", ".ts"}):
        if "dangerouslySetInnerHTML" not in text or SANITIZER.search(text):
            continue
        hits = [(i, l) for i, l in _js_code_lines(text) if "dangerouslySetInnerHTML" in l]
        if hits:
            out.append(_js_finding(rule, rel, hits, "dangerouslySetInnerHTML sin saneamiento visible en el archivo.",
                                   group="seguridad-react"))
    return out


def d_vue_v_html(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text in _js_files(ctx, {".vue", ".html"}):
        if SANITIZER.search(text):
            continue
        hits = [(i, l) for i, l in enumerate(text.splitlines(), 1) if VUE_HTML.search(l)]
        if hits:
            out.append(_js_finding(rule, rel, hits, "v-html sin saneamiento visible en el archivo.",
                                   group="seguridad-vue"))
    return out


def d_angular_bypass(ctx: Ctx, rule: dict) -> list[dict]:
    out = []
    for rel, text in _js_files(ctx):
        hits = [(i, l) for i, l in _js_code_lines(text) if BYPASS.search(l)]
        if hits:
            out.append(_js_finding(rule, rel, hits, "Valor marcado como confiable con DomSanitizer.",
                                   group="seguridad-angular"))
    return out


DETECTORS = {
    "secrets": d_secrets, "readme": d_readme, "changelog": d_changelog, "gitignore": d_gitignore,
    "tests_ci": d_tests_ci, "large_files": d_large_files,
    "skl_frontmatter": d_skl_frontmatter, "skl_name": d_skl_name, "skl_desc_length": d_skl_desc_length,
    "skl_agent_tools": d_skl_agent_tools, "skl_permissions": d_skl_permissions, "skl_bypass": d_skl_bypass,
    "skl_reserved_names": d_skl_reserved_names, "skl_xml_tags": d_skl_xml_tags, "skl_unknown_fields": d_skl_unknown_fields,
    "skl_length": d_skl_length, "skl_links": d_skl_links,
    "sql_indent": d_sql_indent, "sql_case": d_sql_case, "sql_commas": d_sql_commas,
    "sql_where": d_sql_where, "sql_dynamic": d_sql_dynamic, "sql_when_others": d_sql_when_others,
    "sql_select_star": d_sql_select_star,
    "py_requirements": d_py_requirements, "py_except": d_py_except,
    "py_sql_interpolation": d_py_sql_interpolation, "py_s3_hardcode": d_py_s3_hardcode,
    "py_dangerous_calls": d_py_dangerous_calls,
    "js_dynamic_exec": d_js_dynamic_exec, "js_shell_injection": d_js_shell_injection, "js_deps": d_js_deps,
    "js_weak_random": d_js_weak_random, "js_public_env_secret": d_js_public_env_secret,
    "node_cors": d_node_cors, "react_dangerous_html": d_react_dangerous_html,
    "vue_v_html": d_vue_v_html, "angular_bypass": d_angular_bypass,
}


# ---------------------------------------------------------------- excepciones aceptadas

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
            if all(any(fnmatch.fnmatch(ev["path"], g) for g in exc["paths"]) for ev in f["evidence"]):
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

def run_scan(target: Path, profile_name: str = "default", root: Path = ROOT,
             ref: str | None = None, baseline: dict | None = None) -> dict:
    target = target.resolve()
    if not target.is_dir():
        raise SystemExit(f"El objetivo no es un directorio: {target}")
    profile = load_profile(profile_name, root)
    catalog = load_catalog(profile, root)
    started = utc_now()
    files, sizes, excluded = walk(target, profile.get("exclude_globs", []))
    ctx = Ctx(target, files, sizes)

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

    info = git_info(target)
    limitations = sorted(set(ctx.limitations))
    for exc in exceptions_used:
        limitations.append(
            f"Excepción aceptada {exc['id']} ({exc['rule_id']}, aprobada por {exc['approved_by']}): "
            f"{len(exc['paths'])} hallazgo(s) no se informan. Motivo: {exc['reason']}")
    if info["dirty"]:
        limitations.append("El repositorio objetivo tiene cambios sin commitear; la auditoría no es reproducible por revisión.")
    if info["revision"] == "no-git":
        limitations.append("El objetivo no es un repositorio git (o git no está disponible); no hay revisión registrada.")
    limitations.append("Los hallazgos con confidence=inferential provienen de detección heurística y pueden ser falsos positivos.")

    name = target.name
    stamp = started.replace("-", "").replace(":", "")[:15] + "Z"
    round_no = (baseline.get("round", 1) + 1) if baseline else 1
    run_id = f"{stamp}-{name}" if round_no == 1 else f"{stamp}-r{round_no}-{name}"
    return {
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
                     "excluded": excluded, "accepted_exceptions": exceptions_used},
        "rules": rules_status,
        "executive_summary": "",
        "limitations": limitations,
        "findings": findings,
    }
