"""C3 (decisión 20261214-modo-local-d02): el análisis lee el commit desde los objetos de git, no el disco."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import ast
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from dlc_audit import objetos
from dlc_audit.escaneo import run_scan

PKG = Path(__file__).resolve().parent.parent / "dlc_audit"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]


def git(cwd, *args, extra=()):
    return subprocess.run([*GIT[:1], *extra, *GIT[1:], *args], cwd=cwd, capture_output=True, encoding="utf-8",
                          errors="replace", check=True).stdout.strip()


def repo(path: Path, archivos: dict[str, bytes]) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q")
    git(path, "symbolic-ref", "HEAD", "refs/heads/main")
    for rel, data in archivos.items():
        f = path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "base")
    return path


class LecturaDelCommitTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_el_resultado_no_depende_del_disco(self):
        # Mismo commit con código inseguro. En uno el disco se sustituye por código limpio sin commit.
        codigo = b"def run(x):\n    return eval(x)\n"
        sucio = repo(self.tmp / "sucio", {"app.py": codigo})
        (sucio / "app.py").write_bytes(b"def run(x):\n    return x\n")
        limpio = repo(self.tmp / "limpio", {"app.py": codigo})
        a = run_scan(sucio, "default", ref="main")
        b = run_scan(limpio, "default", ref="main")
        self.assertEqual(sorted(f["id"] for f in a["findings"]), sorted(f["id"] for f in b["findings"]))
        self.assertTrue(b["findings"], "el commit con eval debe producir hallazgos")

    def test_autocrlf_no_cambia_huellas_ni_tamanos(self):
        # 19.700 líneas de 50 bytes = 985.000 bytes en LF (<1 MB); con CRLF serían 1.004.700 bytes (>1 MB).
        contenido = (b"x" * 49 + b"\n") * 19700
        src = repo(self.tmp / "src", {"grande.txt": contenido, "README.md": b"# Demo\n"})
        lf = self.tmp / "lf"
        crlf = self.tmp / "crlf"
        git(self.tmp, "clone", "-q", "-c", "core.autocrlf=false", str(src), str(lf))
        git(self.tmp, "clone", "-q", "-c", "core.autocrlf=true", str(src), str(crlf))
        self.assertGreater((crlf / "grande.txt").stat().st_size, 1_000_000, "la prueba necesita un disco con CRLF")
        a = run_scan(lf, "default", ref="main")
        b = run_scan(crlf, "default", ref="main")
        self.assertEqual(sorted(f["id"] for f in a["findings"]), sorted(f["id"] for f in b["findings"]))
        self.assertFalse([f for f in b["findings"] if f["rule_id"] and any(e["type"] == "file_size" for e in f["evidence"])])

    def test_simbolico_se_registra_con_su_destino(self):
        r = repo(self.tmp / "r", {"README.md": b"# Demo\n", "docs/notas.md": b"texto\n"})
        os.symlink("docs/notas.md", r / "enlace.md")
        git(r, "add", "enlace.md")
        git(r, "commit", "-q", "-m", "enlace")
        files, sizes = objetos.recorrer_commit(r, "HEAD", [])[:2]
        self.assertIn("enlace.md", files)
        self.assertEqual(sizes["enlace.md"], len(b"docs/notas.md"))

    def test_orden_igual_que_os_walk(self):
        r = repo(self.tmp / "r", {"a/x.py": b"x\n", "a-b/y.py": b"y\n", "z.md": b"z\n", "a.txt": b"a\n"})
        files = objetos.recorrer_commit(r, "HEAD", [])[0]
        self.assertEqual(files, ["a.txt", "z.md", "a/x.py", "a-b/y.py"])

    def test_submodulo_no_se_analiza_y_se_declara(self):
        r = repo(self.tmp / "r", {"README.md": b"# Demo\n"})
        git(r, "update-index", "--add", "--cacheinfo", "160000,1111111111111111111111111111111111111111,sub")
        git(r, "commit", "-q", "-m", "submodulo")
        run = run_scan(r, "default", ref="main")
        self.assertTrue(any("ubmódulo" in x and "sub" in x for x in run["limitations"]), run["limitations"])


class SinFnmatchSinMayusculasTests(unittest.TestCase):
    def test_las_exclusiones_de_rutas_no_usan_fnmatch_sin_distinguir_mayusculas(self):
        malas = []
        for nombre in ("scan.py", "escaneo.py", "objetos.py"):
            p = PKG / nombre
            if not p.exists():
                continue
            for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Attribute) and node.attr == "fnmatch" and \
                        isinstance(node.value, ast.Name) and node.value.id == "fnmatch":
                    malas.append(f"{nombre}:{node.lineno}")
        self.assertEqual(malas, [], "usar fnmatch.fnmatchcase para rutas POSIX")


class TextoDeLimitacionTests(unittest.TestCase):
    """Texto de la limitación de cambios sin commit (decisión d02 y punto 2 del responsable)."""

    def test_cambios_sin_commit_se_listan_como_no_auditados(self):
        r = repo(Path(tempfile.mkdtemp()) / "r", {"app.py": b"def run(x):\n    return eval(x)\n", "otro.md": b"# Otro\n"})
        (r / "app.py").write_bytes(b"def run(x):\n    return x\n")
        (r / "nuevo.py").write_bytes(b"x = 1\n")
        run = run_scan(r, "default", ref="main")
        rev = git(r, "rev-parse", "HEAD")
        texto = [x for x in run["limitations"] if "NO se auditaron" in x]
        self.assertEqual(len(texto), 1, run["limitations"])
        self.assertIn(rev, texto[0])
        self.assertIn("app.py", texto[0])
        self.assertIn("nuevo.py", texto[0])
        self.assertNotIn("otro.md", texto[0])
        self.assertIn("sin seguimiento", texto[0])


if __name__ == "__main__":
    unittest.main()
