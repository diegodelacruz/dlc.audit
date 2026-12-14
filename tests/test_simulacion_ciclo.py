"""P16, P17, P2 y P3: simulación sobre el clon de fetch, árbol combinado conservado, simulación con baseline
y origen asignado a todos los hallazgos (decisión 20261210-simulacion-en-reauditoria-y-arbol-combinado)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dlc_audit.__main__ import main
from dlc_audit.common import load_json, save_json
from dlc_audit.gitops import fetch, simulate_integration
from dlc_audit.validate import validate_run
from apoyo_ciclo import git, hallazgo, remoto_con_rama, run_sintetico


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()


def cli(*args: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), mock.patch("dlc_audit.ciclo.auditor_errors", return_value=[], create=True):
        code = main(list(args))
    return code, buf.getvalue()


class SimulacionCicloTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.base / "wd")
        self.addCleanup(aislamiento.restaurar_workdir)
        self.work, self.bare = remoto_con_rama(self.base)
        info = fetch(str(self.bare), self.base / "wd" / "trabajo" / "clones", "A")
        self.clone = Path(info["path"])

    # P16 ---------------------------------------------------------------
    def test_p16_simulate_works_on_the_fetch_clone_with_a_remote_only_branch(self):
        res = simulate_integration(str(self.clone), "main", "A")
        self.assertTrue(res["ok"], res["reason"])
        self.assertEqual(res["branch_revision"], git(self.work, "rev-parse", "A"))

    def test_p16_remote_tracking_branch_wins_over_a_stale_local_branch(self):
        # main avanza en el remoto después del clon: la rama local main del clon queda atrasada.
        git(self.work, "commit", "-q", "--allow-empty", "-m", "main avanza")
        git(self.work, "push", "-q", "origin", "main")
        fetch(str(self.bare), self.base / "wd" / "trabajo" / "clones", "A")
        res = simulate_integration(str(self.clone), "main", "A", allow_behind=True)
        self.assertEqual(res["base_revision"], git(self.work, "rev-parse", "main"))

    # P17 ---------------------------------------------------------------
    def test_p17_merged_tree_is_kept_and_target_path_points_to_it(self):
        code, out = cli("simulate", str(self.clone), "--base", "main", "--branch", "A", "--scan")
        self.assertEqual(code, 0, out)
        run_path = next((self.base / "wd" / "trabajo" / "runs").rglob("hallazgos.json"))
        run = load_json(run_path)
        tree = Path(run["target"]["path"])
        self.assertTrue((tree / "app.py").is_file(), "el árbol combinado debe conservarse")
        self.assertTrue((tree / "legado.py").is_file())
        self.assertIn(str((self.base / "wd" / "trabajo" / "integracion").resolve()), str(tree))
        # El remoto del árbol es el repositorio real, para publicar la rama de auditoría allí.
        self.assertEqual(git(tree, "remote", "get-url", "origin"), str(self.bare))
        self.assertEqual(run["target"]["url"], str(self.bare))
        # validate lee exactamente lo auditado (la evidencia de app.py existe en el árbol).
        errors, warnings = validate_run(run)
        self.assertFalse([e for e in errors if "no existe" in e or "no coincide" in e], errors)
        self.assertNotIn("No se pudo localizar el objetivo: la evidencia no se verificó contra archivos.", warnings)
        # purge elimina el árbol al cerrar el ciclo.
        code, out = cli("purge", tree.name)
        self.assertFalse(tree.exists(), out)

    # P2 ----------------------------------------------------------------
    def test_p2_simulate_with_baseline_produces_round_two(self):
        code, out = cli("simulate", str(self.clone), "--base", "main", "--branch", "A", "--scan")
        self.assertEqual(code, 0, out)
        first = next((self.base / "wd" / "trabajo" / "runs").rglob("hallazgos.json"))
        baseline = self.base / "baseline.json"
        save_json(baseline, load_json(first))
        code, out = cli("simulate", str(self.clone), "--base", "main", "--branch", "A", "--scan",
                        "--baseline", str(baseline))
        self.assertEqual(code, 0, out)
        runs = [load_json(p) for p in (self.base / "wd" / "trabajo" / "runs").rglob("hallazgos.json")]
        second = [r for r in runs if r["round"] == 2]
        self.assertEqual(len(second), 1, out)
        self.assertEqual(second[0]["baseline_run_id"], load_json(baseline)["run_id"])
        self.assertTrue(second[0]["integration"]["simulated"])
        # El heredado de main sigue marcado como heredado en la ronda 2 (D1).
        heredados = [f for f in second[0]["findings"] if f["evidence"][0]["path"] == "legado.py"]
        self.assertTrue(heredados and all(f["origen"] == "base" for f in heredados))

    # P3 ----------------------------------------------------------------
    def test_p3_validate_assigns_origin_to_judgment_findings(self):
        run = run_sintetico([hallazgo("", "app.py", detected_by="agent"),
                             hallazgo("", "legado.py", detected_by="agent", excerpt="y")])
        run["integration"] = {"base": "main", "branch": "A", "branch_files": ["app.py"], "simulated": True}
        run["schema_version"] = "1.0"
        for f in run["findings"]:
            del f["id"]
        validate_run(run, assign_ids=True)
        origen = {f["evidence"][0]["path"]: f.get("origen") for f in run["findings"]}
        self.assertEqual(origen, {"app.py": "rama", "legado.py": "base"})

    def test_p3_closure_does_not_ask_for_inherited_findings(self):
        # El prompt del integrador no lista los heredados: el cierre no puede exigirlos.
        from dlc_audit.closure import check_closure
        rev = git(self.clone, "rev-parse", "HEAD")
        propio, heredado = hallazgo("P", "app.py"), hallazgo("H", "legado.py", excerpt="h")
        heredado["origen"], propio["origen"] = "base", "rama"
        baseline = run_sintetico([propio, heredado])
        baseline["target"]["revision"] = rev
        cierre = {"run_id": baseline["run_id"], "base_revision": rev, "head_revision": rev, "branch": "A",
                  "findings": [{"id": "P", "status": "not_fixed", "note": "n"}]}
        check = check_closure(baseline, cierre, self.clone)
        self.assertFalse([e for e in check["errors"] if "falta el hallazgo" in e], check["errors"])

    def test_p3_branch_files_are_stored_in_integration(self):
        code, out = cli("simulate", str(self.clone), "--base", "main", "--branch", "A", "--scan")
        run = load_json(next((self.base / "wd" / "trabajo" / "runs").rglob("hallazgos.json")))
        self.assertEqual(run["integration"]["branch_files"], ["app.py"])


if __name__ == "__main__":
    unittest.main()
