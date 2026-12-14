"""Modo local (decisiones 20261214-modo-local-*): fetch, scan, simulate y closure sobre un repositorio local.
La carpeta del usuario no debe cambiar: estado de git y puntas de ramas antes y después."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import dlc_audit.ciclo as ciclo
import dlc_audit.closure as closure
from dlc_audit.__main__ import main

GIT = ["git", "-c", "user.name=usuario", "-c", "user.email=usuario@example.invalid"]
README = "# Demo\n\nRepositorio de prueba inventado para el modo local.\n\n## Uso\n\nEjecute el script para ver el resultado.\n"


def git(cwd, *args) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


def estado_de_la_carpeta(repo: Path) -> dict:
    """Estado observable del repositorio del usuario: HEAD, ramas, árbol y estado de git."""
    return {"head": git(repo, "rev-parse", "HEAD"),
            "ramas": git(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads/"),
            "estado": git(repo, "status", "--porcelain", "--untracked-files=all"),
            "archivos": sorted(str(p.relative_to(repo)) for p in repo.rglob("*") if ".git" not in p.parts)}


class ModoLocalTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.base = self.tmp / "base"
        self.repo = self.tmp / "usuario" / "repo"
        self.repo.mkdir(parents=True)
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "README.md").write_text(README, encoding="utf-8")
        (self.repo / "app.py").write_text("def run(x):\n    return x\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "checkout", "-q", "-b", "A")
        (self.repo / "app.py").write_text("def run(x):\n    return eval(x)\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "rama A: introduce eval")
        git(self.repo, "checkout", "-q", "main")  # la carpeta del usuario queda en main
        self.env = mock.patch.dict(os.environ, {"DLC_AUDIT_WORKDIR": str(self.base)})
        self.env.start()
        # Este arnés de prueba no prueba la comprobación de dlc.audit (ver tests de estado del auditor).
        self.aud = mock.patch.object(ciclo, "auditor_errors", return_value=[])
        self.aud.start()

    def tearDown(self):
        self.aud.stop()
        self.env.stop()
        self._tmp.cleanup()

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(list(args))
        return rc, buf.getvalue()

    def test_fetch_local_no_clona_y_abre_el_ciclo(self):
        antes = estado_de_la_carpeta(self.repo)
        rc, out = self.cli("fetch", str(self.repo), "--ref", "A")
        self.assertEqual(rc, 0, out)
        self.assertIn("Modo: local", out)
        self.assertFalse((self.base / "trabajo" / "clones").exists(), "fetch local no clona")
        ciclos = list((self.base / "ciclos").glob("*/ciclo.json"))
        self.assertEqual(len(ciclos), 1)
        datos = json.loads(ciclos[0].read_text(encoding="utf-8"))
        self.assertEqual((datos["modo"], datos["rama"], datos["estado"]), ("local", "A", "abierto"))
        self.assertEqual(estado_de_la_carpeta(self.repo), antes)

    def test_fetch_local_con_cabeza_desacoplada_sin_rama_falla(self):
        git(self.repo, "checkout", "-q", "--detach")
        rc, out = self.cli("fetch", str(self.repo))
        self.assertEqual(rc, 1)
        self.assertIn("--ref", out)

    def test_scan_local_audita_la_rama_y_no_el_checkout(self):
        out_path = self.tmp / "hallazgos.json"
        self.cli("fetch", str(self.repo), "--ref", "A")
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main",
                           "--out", str(out_path))
        self.assertEqual(rc, 0, out)
        run = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertEqual(run["modo"], "local")
        self.assertIn("eval", json.dumps(run["findings"]))  # la rama A tiene eval; el checkout (main) no
        self.assertEqual(run["target"]["revision"], git(self.repo, "rev-parse", "refs/heads/A"))

    def test_scan_local_cambio_trackeado_en_la_rama_auditada_detiene(self):
        git(self.repo, "checkout", "-q", "A")
        (self.repo / "app.py").write_text("sin commit\n", encoding="utf-8")
        self.cli("fetch", str(self.repo), "--ref", "A")
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main",
                           "--out", str(self.tmp / "h.json"))
        self.assertEqual(rc, 1)
        self.assertIn("Cambios sin commit", out)

    def test_scan_local_nuevos_sin_seguimiento_solo_avisan(self):
        # La rama auditada (A) es la del checkout: el archivo nuevo es parte de lo que se audita como "no auditado".
        git(self.repo, "checkout", "-q", "A")
        (self.repo / "nuevo.txt").write_text("sin seguimiento\n", encoding="utf-8")
        self.cli("fetch", str(self.repo), "--ref", "A")
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main",
                           "--out", str(self.tmp / "h.json"))
        self.assertEqual(rc, 0, out)
        run = json.loads((self.tmp / "h.json").read_text(encoding="utf-8"))
        self.assertTrue(any("nuevo.txt" in x and "NO se auditaron" in x for x in run["limitations"]))

    def test_simulate_local_no_toca_la_carpeta_del_usuario(self):
        antes = estado_de_la_carpeta(self.repo)
        rc, out = self.cli("simulate", str(self.repo), "--base", "main", "--branch", "A", "--scan")
        self.assertEqual(rc, 0, out)
        self.assertEqual(estado_de_la_carpeta(self.repo), antes)

    def test_closure_local_compara_la_punta_con_la_rama_local(self):
        sha_main = git(self.repo, "rev-parse", "refs/heads/main")
        base_dict = {"run_id": "20261214T060000Z-repo", "round": 1, "findings": [], "target": {"revision": sha_main},
                     "modo": "local"}
        cierre_tal = {"run_id": base_dict["run_id"], "base_revision": sha_main,
                      "head_revision": git(self.repo, "rev-parse", "refs/heads/A"), "branch": "A",
                      "findings": [], "claims": []}
        cierre_mal = dict(cierre_tal, head_revision=git(self.repo, "rev-parse", "refs/heads/main"))
        ok = closure.check_closure(base_dict, cierre_tal, self.repo, modo="local")
        mal = closure.check_closure(base_dict, cierre_mal, self.repo, modo="local")
        self.assertFalse(any("exclusión mutua" in e for e in ok["errors"]), ok["errors"])
        self.assertTrue(any("exclusión mutua" in e for e in mal["errors"]), mal["errors"])


if __name__ == "__main__":
    unittest.main()
