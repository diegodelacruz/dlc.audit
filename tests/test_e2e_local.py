"""E2E del ciclo local (punto 6): ronda 1 local, cierre REAL del integrador (corrección con commit en la rama A y
falso positivo propuesto), aprobación con decide, ronda 2 en "conversación nueva" (solo la carpeta persistente),
exclusión mutua en vivo (la rama A de un repositorio de PRUEBA se mueve después de declarar el cierre), cierre
local y purga del ciclo sin rastro. Todo por la CLI."""
from __future__ import annotations

import contextlib
import glob
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import aislamiento
aislamiento.comprobar()

import dlc_audit.ciclo as ciclo  # noqa: E402
from dlc_audit.__main__ import main  # noqa: E402

GIT = ["git", "-c", "user.name=integrador", "-c", "user.email=integrador@example.invalid"]
FRASE = "confirmo la aprobación de este falso positivo y el cierre"
README_VIEJO = "# Demo\n\nRepositorio de prueba inventado para el ciclo local de extremo a extremo.\n\n## Uso\n\nEjecute el script para ver el resultado.\n"
README_NUEVO = """# Demo

Repositorio de prueba inventado (Python y SQL) para el ciclo local de extremo a extremo.

## Propósito

Demostrar la auditoría local de un repositorio con una rama de trabajo, una corrección y una segunda ronda.

## Requisitos

Python 3.11 o superior. Sin dependencias externas.

## Instalación

No requiere instalación: clone el repositorio y ejecute el script.

## Uso

Ejecute `python app.py` para ver el resultado de la función `run`.

## Estructura

- `app.py`: lógica de la demostración.
- `consulta.sql`: consulta de ejemplo.
- `tests/`: pruebas unitarias.
"""
CHANGELOG = "# Changelog\n\n## [Sin publicar]\n\n### Corregido\n- Se quita la llamada a eval en app.py.\n"
GITIGNORE = "__pycache__/\n*.pyc\n"
PRUEBA = ("import unittest\n\nfrom app import run\n\n\nclass RunTests(unittest.TestCase):\n"
          "    def test_devuelve_el_argumento(self):\n        self.assertEqual(run(3), 3)\n")


def git(cwd, *args) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


class CicloLocalE2ETests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.base = self.tmp / "base"
        self.repo = self.tmp / "usuario" / "repo"
        self.repo.mkdir(parents=True)
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "README.md").write_text(README_VIEJO, encoding="utf-8")
        (self.repo / "app.py").write_text("def run(x):\n    return x\n", encoding="utf-8")
        (self.repo / "consulta.sql").write_text("SELECT nombre FROM clientes\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "checkout", "-q", "-b", "A")
        (self.repo / "app.py").write_text("def run(x):\n    return eval(x)\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "A: introduce eval")
        git(self.repo, "checkout", "-q", "main")
        self.patches = [mock.patch.dict(os.environ, {"DLC_AUDIT_WORKDIR": str(self.base)}),
                        mock.patch.object(ciclo, "auditor_errors", return_value=[])]
        for p in self.patches:
            p.start()
        self.addCleanup(aislamiento.restaurar_workdir)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self._tmp.cleanup()

    def cli(self, *args) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(list(args))
        return rc, buf.getvalue()

    def ciclo_dir(self) -> Path:
        return next((self.base / "ciclos").glob("*/ciclo.json")).parent

    def ultima_ronda(self) -> Path:
        """Ronda más reciente del ciclo: lo único que la 'conversación nueva' sabe (la carpeta persistente)."""
        return max(self.ciclo_dir().glob("rondas/*/hallazgos.json"),
                   key=lambda p: json.loads(p.read_text(encoding="utf-8"))["round"])

    def ronda(self, numero: int) -> Path:
        """Ronda `numero` leída de la carpeta persistente (no de una variable de la prueba)."""
        return next(p for p in self.ciclo_dir().glob("rondas/*/hallazgos.json")
                    if json.loads(p.read_text(encoding="utf-8"))["round"] == numero)

    def completar_juicio(self, ruta: Path) -> None:
        """Lo que deja el agente de juicio: las reglas de juicio pasan a evaluadas (not_applicable con nota)."""
        run = json.loads(ruta.read_text(encoding="utf-8"))
        for r in run["rules"]:
            if r["status"] == "pending":
                r["status"], r["note"] = "not_applicable", "Evaluada por el agente de juicio en el E2E."
        run["executive_summary"] = "Resumen del E2E local."
        run["finished_at"] = "2026-12-14T17:00:00Z"
        ruta.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_ciclo_local_completo_en_dos_rondas(self):
        # --- Ronda 1 ------------------------------------------------------------------------------
        rc, out = self.cli("fetch", str(self.repo), "--ref", "A")
        self.assertEqual(rc, 0, out)
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main")
        self.assertEqual(rc, 0, out)
        r1 = self.ultima_ronda()
        self.completar_juicio(r1)
        run1 = json.loads(r1.read_text(encoding="utf-8"))
        rc, out = self.cli("validate", str(r1), "--final")
        self.assertEqual(rc, 0, out)
        eval_id = next(f["id"] for f in run1["findings"] if f["rule_id"] == "PYT-007")
        fp_id = next(f["id"] for f in run1["findings"] if f["rule_id"] == "SQL-002")

        # --- Integrador: corrige en la rama A con commit; propone falso positivo ---------------------
        git(self.repo, "checkout", "-q", "A")
        (self.repo / "app.py").write_text("def run(x):\n    return x\n", encoding="utf-8")
        (self.repo / "README.md").write_text(README_NUEVO, encoding="utf-8")
        (self.repo / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
        (self.repo / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_app.py").write_text(PRUEBA, encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "A: corrige eval, documenta, añade pruebas y registro de cambios")
        x = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "checkout", "-q", "main")
        # --- Cierre REAL: todos los hallazgos de la ronda 1 declarados ------------------------------
        cierre = []
        arreglos = {"PYT-007": ["app.py"], "TRN-002": ["README.md"], "TRN-003": ["CHANGELOG.md"],
                    "TRN-004": [".gitignore"], "TRN-006": ["tests/test_app.py"]}
        for f in run1["findings"]:
            if f["rule_id"] in arreglos and f["id"] != fp_id:
                cierre.append({"id": f["id"], "status": "fixed", "commits": [x], "files": arreglos[f["rule_id"]],
                               "verification": ["revisión del diff de la rama A"]})
            elif f["id"] == fp_id:
                cierre.append({"id": f["id"], "status": "not_applicable",
                               "note": "Falso positivo propuesto: la consulta no usa SELECT *.",
                               "proposal": {"tipo": "falso_positivo",
                                            "motivo": "La regla SQL-002 no distingue esta consulta."}})
            else:
                cierre.append({"id": f["id"], "status": "not_fixed",
                               "note": "Pendiente: se corrige en la siguiente ronda si el usuario lo pide."})
        cierre_path = self.tmp / "cierre.json"
        cierre_path.write_text(json.dumps({"run_id": run1["run_id"], "base_revision": run1["target"]["revision"],
                                           "head_revision": x, "branch": "A", "findings": cierre, "claims": []}),
                               encoding="utf-8")

        # --- Exclusión mutua en vivo (repositorio de PRUEBA): la rama A cambia después de declarar el cierre ----
        rc, out = self.cli("closure", "--baseline", str(r1), "--cierre", str(cierre_path), "--repo", str(self.repo))
        self.assertEqual(rc, 0, out)
        git(self.repo, "checkout", "-q", "A")
        (self.repo / "app.py").write_text("def run(x):\n    return x + 2\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "A: cambio posterior a la declaración")
        y = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "checkout", "-q", "main")
        rc, out = self.cli("closure", "--baseline", str(r1), "--cierre", str(cierre_path), "--repo", str(self.repo))
        self.assertEqual(rc, 1, out)
        self.assertIn("exclusión mutua", out)
        git(self.repo, "update-ref", "refs/heads/A", x)  # la rama vuelve a la punta declarada
        self.assertNotEqual(y, x)
        rc, out = self.cli("closure", "--baseline", str(r1), "--cierre", str(cierre_path), "--repo", str(self.repo))
        self.assertEqual(rc, 0, out)

        # --- Decisión del usuario: aprueba el falso positivo (antes de la ronda 2) ----------------------
        rc, out = self.cli("decide", str(r1), "--finding", fp_id, "--tipo", "falso_positivo",
                           "--motivo", "La consulta no usa SELECT *.", "--aprobado-por", "Diego",
                           "--confirmacion", FRASE)
        self.assertEqual(rc, 0, out)
        # Las decisiones valen solo en rondas que empiezan DESPUÉS de su aprobación (P8), con resolución de microsegundos.

        # --- Ronda 2: "conversación nueva": el baseline se trae con el comando, desde la carpeta persistente ----
        rc, out = self.cli("baseline", str(self.repo), "--run-id", run1["run_id"], "--ref", "A")
        self.assertEqual(rc, 0, out)
        self.assertIn("Decisiones del ciclo: 1", out)
        baseline_r1 = Path([l for l in out.splitlines() if l.startswith("Baseline: ")][0].removeprefix("Baseline: "))
        rc, out = self.cli("scan", str(self.repo), "--ref", "A", "--base", "main", "--baseline", str(baseline_r1))
        self.assertEqual(rc, 0, out)
        r2 = self.ultima_ronda()
        self.assertNotEqual(r2, r1)
        rc, out = self.cli("guardia", "antes", str(r2), "--repo", str(self.repo))
        self.assertEqual(rc, 0, out)
        self.completar_juicio(r2)  # el juicio no toca el repositorio del usuario
        rc, out = self.cli("guardia", "despues", str(r2), "--repo", str(self.repo))
        self.assertEqual(rc, 0, out)
        run2 = json.loads(r2.read_text(encoding="utf-8"))
        self.assertNotIn(eval_id, [f["id"] for f in run2["findings"]], "la corrección del integrador desaparece")
        rc, out = self.cli("validate", str(r2), "--final")
        self.assertEqual(rc, 0, out)
        rc, out = self.cli("closure", "--baseline", str(baseline_r1), "--cierre", str(cierre_path),
                           "--repo", str(self.repo), "--new-run", str(self.ronda(2)))
        self.assertEqual(rc, 0, out)

        # --- Cierre local y purga sin rastro -----------------------------------------------------------
        rc, out = self.cli("cleanup", str(r2), "--repo", str(self.repo))
        self.assertEqual(rc, 0, out)
        self.assertIn("APROBADO", out)
        rc, out = self.cli("purge", "repo", "--ciclo", "--confirmacion", FRASE)
        self.assertEqual(rc, 0, out)
        self.assertEqual(glob.glob(str(self.base / "ciclos" / "*")), [])
        rc, out = self.cli("purge", "repo")  # último paso del protocolo: trabajo purgable del repositorio
        self.assertEqual(rc, 0, out)
        self.assertEqual(glob.glob(str(self.base / "trabajo" / "exportaciones" / "repo" / "*")), [])
        self.assertEqual(glob.glob(str(self.base / "trabajo" / "runs" / "repo" / "*")), [])


if __name__ == "__main__":
    unittest.main()
