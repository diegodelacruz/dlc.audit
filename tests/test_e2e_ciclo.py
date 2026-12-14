"""Bloque 4: prueba de extremo a extremo del ciclo auditor-integrador con un repositorio ficticio.

`main` trae un hallazgo heredado (legado.py) y la rama `A` hallazgos propios. Ronda 1 con `simulate --scan`;
el integrador corrige una parte y propone un falso positivo y una limitación; el usuario aprueba con `decide`;
la ronda 2 empieza en una "conversación nueva": sin directorio de trabajo, solo con la rama `audit/<run_id>`.
El evaluador de juicio se simula escribiendo hallazgos `detected_by: agent` en el run, como hace el subagente.
Solo datos inventados (regla 1 de AGENTS.md).
"""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import json
import os
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from dlc_audit import common
from dlc_audit.__main__ import main
from dlc_audit.common import load_json, save_json
from apoyo_ciclo import commit, git, remoto_con_rama, run_sintetico


import modo_remoto  # noqa: E402  (parche de prueba, decisión d01 opción A)

_parche_remoto = None


def setUpModule():
    global _parche_remoto
    _parche_remoto = modo_remoto.activar()


def tearDownModule():
    _parche_remoto.stop()

ARCHIVOS_A = {
    "config.py": 'URL_PROD = "https://prod.ejemplo.invalid/api"\nURL_PROD_API = "https://prod.ejemplo.invalid/v2"\n',
    "etl.py": "def cargar(filas, destino):\n    for fila in filas:\n        destino.append(fila)\n",
    "util.py": "def total(xs):\n    return sum(xs) * 1.12\n",
}
APP_CORREGIDO = "def nuevo():\n    try:\n        return 2\n    except ValueError:\n        return 0\n"


def agente(rule: str, path: str, line: int, excerpt: str, severity: str = "medium",
           confidence: str = "verified", version: str = "1.0.0") -> dict:
    """Hallazgo como lo escribe el evaluador de juicio (sin id: lo asigna validate --assign-ids)."""
    return {"rule_id": rule, "rule_version": version, "severity": severity, "confidence": confidence,
            "title": f"{rule} en {path}", "description": "Descripción inventada.", "recommendation": "Inventada.",
            "effort": "S", "change_group": "juicio", "detected_by": "agent", "status": "open",
            "evidence": [{"type": "file", "path": path, "line_start": line, "line_end": line, "excerpt": excerpt}]}


FP = agente("TRN-005", "config.py", 1, 'URL_PROD = "https://prod.ejemplo.invalid/api"')
# El mismo falso positivo con sus dos ocurrencias (líneas 1 y 2 de config.py), aprobadas juntas.
FP_DOS_LINEAS = dict(FP, occurrences=[{"line": 1}, {"line": 2}])
OTRO_EXTRACTO = agente("TRN-005", "config.py", 2, 'URL_PROD_API = "https://prod.ejemplo.invalid/v2"')
LIM = agente("PYT-006", "etl.py", 3, "        destino.append(fila)")


def catalogo_con_regla_cambiada(real):
    """dlc.audit cambia TRN-005 entre la ronda 1 y la 2 (nueva versión del catálogo)."""
    def load(profile, root=common.ROOT, as_of=None):
        rules = real(profile, root, as_of)
        rules["TRN-005"] = dict(rules["TRN-005"], version="1.1.0")
        return rules
    return load


class CicloExtremoAExtremoTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.wd = self.base / "wd"
        os.environ["DLC_AUDIT_WORKDIR"] = str(self.wd)
        self.addCleanup(aislamiento.restaurar_workdir)
        self.work, self.bare = remoto_con_rama(self.base)
        git(self.work, "checkout", "-q", "A")
        commit(self.work, ARCHIVOS_A, "A agrega config, etl y util")
        git(self.work, "push", "-q", "origin", "A")

    # ------------------------------------------------------------ apoyo
    def cli(self, *args: str, code: int | None = 0) -> str:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch("dlc_audit.ciclo.auditor_errors", return_value=[]):
            rc = main(list(args))
        if code is not None:
            self.assertEqual(rc, code, f"{args[0]}: {buf.getvalue()}")
        return buf.getvalue()

    @staticmethod
    def campo(out: str, etiqueta: str) -> str:
        return re.search(rf"{etiqueta}: (\S+)", out).group(1)

    def evaluar(self, run_path: str, extra: list[dict]) -> None:
        """Simula al evaluador de juicio: marca las reglas pendientes y añade sus hallazgos."""
        run = load_json(Path(run_path))
        for r in run["rules"]:
            if r["status"] == "pending":
                r["status"] = "evaluated"
        run["findings"].extend(json.loads(json.dumps(extra)))
        run["executive_summary"] = "Resumen inventado para la prueba."
        save_json(Path(run_path), run)
        self.cli("validate", run_path, "--assign-ids")
        self.cli("validate", run_path, "--final")

    def ronda1(self, fp: dict = FP, extra: list[dict] | None = None) -> dict:
        out = self.cli("fetch", str(self.bare), "--ref", "A")
        clone = self.campo(out, "Ruta")
        out = self.cli("simulate", clone, "--base", "main", "--branch", "A", "--scan")
        run_path = self.campo(out, "archivo")
        self.arbol1 = Path(self.campo(out, r"Árbol combinado \(lo auditado; se elimina con purge\)"))
        self.evaluar(run_path, [fp, LIM, *(extra or [])])
        self.cli("render", run_path)
        self.cli("publish", run_path, "--push")
        self.dir1 = Path(run_path).parent
        self.prompt1 = (self.dir1 / "prompt-integrador.md").read_text(encoding="utf-8")
        return load_json(Path(run_path))

    def integrador(self, r1: dict) -> dict:
        """Corrige app.py; propone falso positivo (config.py) y limitación (etl.py); TRN-011 queda sin corregir."""
        git(self.work, "pull", "-q", "origin", "A")
        head = commit(self.work, {"app.py": APP_CORREGIDO}, "corrige PYT-002 en app.py")
        git(self.work, "push", "-q", "origin", "A")
        ids = {(f["evidence"][0]["path"], f["rule_id"]): f["id"] for f in r1["findings"]}
        vacio = {"commits": [], "files": [], "verification": ""}
        return {"run_id": r1["run_id"], "base_revision": r1["target"]["revision"], "head_revision": head,
                "branch": "A", "out_of_scope_changes": [], "findings": [
                    {"id": ids[("app.py", "PYT-002")], "status": "fixed", "commits": [head], "files": ["app.py"],
                     "verification": "except ValueError en app.py", "note": ""},
                    {"id": ids[("app.py", "TRN-011")], "status": "not_fixed", **vacio, "note": "low; opcional"},
                    {"id": ids[("config.py", "TRN-005")], "status": "not_applicable", **vacio,
                     "note": "dominio .invalid de ejemplo",
                     "proposal": {"tipo": "falso_positivo", "motivo": "dominio .invalid de ejemplo"}},
                    {"id": ids[("etl.py", "PYT-006")], "status": "not_fixed", **vacio, "note": "fase 2",
                     "proposal": {"tipo": "limitacion", "motivo": "idempotencia prevista en fase 2"}},
                ]}

    def conversacion_nueva(self, r1: dict, cierre: dict) -> dict:
        """Ronda 2 desde cero: sin directorio de trabajo; todo se reconstruye desde la rama audit/<run_id>."""
        shutil.rmtree(self.wd)
        self.assertFalse(self.arbol1.exists())
        out = self.cli("fetch", str(self.bare), "--ref", "A", "--run-id", r1["run_id"])
        self.assertNotIn("abandonado", out)
        clone = self.campo(out, "Ruta")
        bl = self.campo(self.cli("baseline", clone, "--run-id", r1["run_id"]), "Baseline")
        cpath = self.wd / "trabajo" / "runs" / "ficticio" / "cierre.json"
        save_json(cpath, cierre)
        out = self.cli("closure", "--baseline", bl, "--cierre", str(cpath), "--repo", clone)
        self.assertEqual(out.count("PROPUESTA del integrador"), 2)
        # El usuario aprueba ambas propuestas en la conversación del auditor, antes de la ronda 2.
        fp_id, lim_id = cierre["findings"][2]["id"], cierre["findings"][3]["id"]
        self.cli("decide", bl, "--finding", fp_id, "--tipo", "falso_positivo", "--motivo", "dominio de ejemplo",
                 "--aprobado-por", "usuario-ficticio", "--confirmacion", "Lo apruebo en esta conversación")
        self.cli("decide", bl, "--finding", lim_id, "--tipo", "limitacion", "--motivo", "fase 2",
                 "--aprobado-por", "usuario-ficticio", "--confirmacion", "Lo apruebo en esta conversación")
        time.sleep(1.1)  # la decisión vale para rondas que empiezan después (approved_at < started_at)
        return {"clone": clone, "baseline": bl, "cierre": str(cpath), "fp": fp_id, "lim": lim_id}

    def ronda2(self, ctx: dict, extra: list[dict]) -> tuple[dict, str]:
        out = self.cli("simulate", ctx["clone"], "--base", "main", "--branch", "A", "--scan",
                       "--baseline", ctx["baseline"])
        run_path = self.campo(out, "archivo")
        self.run2_path = run_path
        self.evaluar(run_path, extra)
        return load_json(Path(run_path)), out

    def preparar(self, fp: dict = FP) -> dict:
        r1 = self.ronda1(fp)
        self.r1 = r1
        return self.conversacion_nueva(r1, self.integrador(r1))

    @staticmethod
    def por_ruta(run: dict, path: str, rule: str) -> dict:
        return next(f for f in run["findings"] if f["evidence"][0]["path"] == path and f["rule_id"] == rule)

    # ------------------------------------------------------------ a, b, c, d, i
    def test_ciclo_completo_converge_en_dos_rondas_y_no_deja_rastro(self):
        ctx = self.preparar()
        r1 = self.r1
        # a. Ronda 1 sobre el árbol combinado: el heredado no bloquea ni llega al prompt del integrador.
        heredado = self.por_ruta(r1, "legado.py", "PYT-002")
        self.assertEqual(heredado["bloqueo"], {"bloquea": False, "motivo": "heredado"})
        self.assertTrue(self.por_ruta(r1, "app.py", "PYT-002")["bloqueo"]["bloquea"])
        self.assertIn("integration", r1)
        self.assertNotIn("legado.py", self.prompt1)
        self.assertEqual(common.verdict(r1["findings"], common.load_profile("default")), "NO APROBADO")
        # c. La memoria vino de la rama: decide escribió junto al baseline descargado.
        self.assertTrue((Path(ctx["baseline"]).parent / "decisiones.json").is_file())
        # d. El evaluador vuelve a citar el falso positivo con el MISMO extracto; f (medium) en archivo no tocado.
        nuevo = agente("TRN-005", "util.py", 2, "    return sum(xs) * 1.12")
        r2, _ = self.ronda2(ctx, [FP, LIM, nuevo])
        self.assertEqual(r2["round"], 2)
        self.assertEqual(self.por_ruta(r2, "config.py", "TRN-005")["bloqueo"],
                         {"bloquea": False, "motivo": "falso_positivo"})
        self.assertEqual(self.por_ruta(r2, "etl.py", "PYT-006")["bloqueo"],
                         {"bloquea": False, "motivo": "limitacion_aceptada"})
        self.assertEqual(self.por_ruta(r2, "util.py", "TRN-005")["bloqueo"],
                         {"bloquea": False, "motivo": "fuera_del_diff"})
        self.assertFalse(any(f["evidence"][0]["path"] == "app.py" and f["rule_id"] == "PYT-002"
                             for f in r2["findings"]))
        # i. Converge en la ronda 2.
        self.assertEqual(common.verdict(r2["findings"], common.load_profile("default")), "APROBADO CON OBSERVACIONES")
        run2 = str(self.wd / "trabajo" / "runs" / "ficticio" / r2["run_id"] / "hallazgos.json")
        out = self.cli("closure", "--baseline", ctx["baseline"], "--cierre", ctx["cierre"], "--repo", ctx["clone"],
                       "--new-run", run2)
        check = load_json(Path(self.campo(out, "salida")))
        self.assertEqual(check["contradicted"], [])
        self.cli("render", run2, "--baseline", ctx["baseline"], "--closure", self.campo(out, "salida"))
        informe = (Path(run2).parent / "informe.md").read_text(encoding="utf-8")
        # Solo TRN-011 (low) queda pendiente; FP, limitación, heredados y fuera del diff van en sus grupos.
        self.assertIn("Hay 1 observación(es) pendiente(s), ninguna bloqueante.", informe)
        self.assertIn("| Resueltas por decisión del usuario (falso positivo aprobado, limitación aceptada) | 2 |", informe)
        self.assertIn("| Heredadas de la base | 2 |", informe)
        self.assertIn("| Informativas (fuera del diff, regla cambiada en el ciclo) | 1 |", informe)
        self.cli("publish", run2, "--push")
        # La memoria del ciclo viaja en la rama de la ronda 2 (la heredaría una ronda 3).
        git(self.work, "fetch", "-q", "origin")
        self.assertIn(f".audit/{r2['run_id']}/decisiones.json",
                      git(self.work, "ls-tree", "-r", "--name-only", f"origin/audit/{r2['run_id']}"))
        self.cli("cleanup", run2, "--repo", ctx["clone"], "--allow-observations", "--delete", "--confirmacion", "Lo apruebo en esta conversación")
        self.cli("purge", "ficticio")
        remoto = git(self.work, "ls-remote", "origin")
        self.assertNotIn("refs/heads/audit/", remoto)
        restos = [p for p in (self.wd / "trabajo").rglob("*") if p.is_file()]
        self.assertEqual(restos, [], "purge debe eliminar todos los archivos de trabajo del repositorio")

    # ------------------------------------------------------------ heredados de baja severidad o no verificados
    def test_heredados_low_y_unverified_no_llegan_al_integrador(self):
        """Prueba manual (2026-12-10): hallazgos de main con severidad low o certeza unverified se clasificaban
        por severidad y generaban prompts de cambio sobre deuda de main (decisión
        20261210-heredado-antes-que-severidad). Además, la limitación de heredados debe coincidir con la tabla."""
        bajo = agente("PYT-008", "legado.py", 1, "def viejo():", severity="low", version="1.1.0")
        sospecha = agente("TRN-005", "legado.py", 3, "        return 1", confidence="unverified")
        r1 = self.ronda1(extra=[bajo, sospecha])
        for rule in ("PYT-008", "TRN-005"):
            self.assertEqual(self.por_ruta(r1, "legado.py", rule)["bloqueo"], {"bloquea": False, "motivo": "heredado"})
        self.assertNotIn("legado.py", self.prompt1)
        for prompt in (self.dir1 / "prompts").glob("*.md"):
            self.assertNotIn("legado.py", prompt.read_text(encoding="utf-8"), prompt.name)
        heredados = [f for f in r1["findings"] if f["bloqueo"]["motivo"] == "heredado"]
        self.assertEqual(len(heredados), 4)  # PYT-002 y TRN-002 de scan, más los dos de juicio
        limit = [l for l in r1["limitations"] if "heredado(s) de 'main'" in l]
        self.assertEqual(len(limit), 1)
        self.assertTrue(limit[0].startswith("4 hallazgo(s) heredado(s)"), limit[0])
        informe = (self.dir1 / "informe.md").read_text(encoding="utf-8")
        self.assertIn("| Heredadas de la base | 4 |", informe)

    # ------------------------------------------------------------ e
    def test_e_otro_extracto_en_una_linea_aprobada_no_bloquea(self):
        """El usuario aprobó el falso positivo con sus dos ocurrencias. El juez de la ronda 2 cita la otra línea:
        otra huella, pero su línea estaba aprobada (decisión 20261210-decision-por-huella-y-extracto-distinto)."""
        ctx = self.preparar(FP_DOS_LINEAS)
        r2, _ = self.ronda2(ctx, [OTRO_EXTRACTO, LIM])
        f = self.por_ruta(r2, "config.py", "TRN-005")
        self.assertNotEqual(f["id"], ctx["fp"])
        self.assertEqual(f["bloqueo"], {"bloquea": False, "motivo": "falso_positivo"})
        self.assertEqual(common.verdict(r2["findings"], common.load_profile("default")), "APROBADO CON OBSERVACIONES")

    def test_e_otro_extracto_en_una_linea_no_aprobada_pregunta_y_se_extiende(self):
        """Solo la línea 1 estaba aprobada. La línea 2 coincide solo por regla y ruta: validate avisa, el auditor
        pregunta al usuario y, si la extiende con decide --extiende, vale en esta misma ronda sin volver al
        integrador."""
        ctx = self.preparar(FP)
        r2, _ = self.ronda2(ctx, [OTRO_EXTRACTO, LIM])
        f = self.por_ruta(r2, "config.py", "TRN-005")
        self.assertEqual(f["bloqueo"], {"bloquea": True, "motivo": None})
        out = self.cli("validate", self.run2_path, "--final")
        self.assertIn(f"AVISO: posible decisión no aplicada: {f['id']}", out)
        self.assertIn(f"--extiende {ctx['fp']}", out)
        self.cli("decide", self.run2_path, "--finding", f["id"], "--extiende", ctx["fp"],
                 "--aprobado-por", "usuario-ficticio", "--confirmacion", "Lo apruebo en esta conversación")
        out = self.cli("validate", self.run2_path, "--final")
        self.assertNotIn("posible decisión no aplicada", out)
        r2 = load_json(Path(self.run2_path))
        self.assertEqual(self.por_ruta(r2, "config.py", "TRN-005")["bloqueo"]["motivo"], "falso_positivo")
        self.assertEqual(common.verdict(r2["findings"], common.load_profile("default")), "APROBADO CON OBSERVACIONES")

    # ------------------------------------------------------------ f
    def test_f_critical_verified_en_archivo_no_tocado_bloquea(self):
        ctx = self.preparar()
        grave = agente("TRN-005", "util.py", 2, "    return sum(xs) * 1.12", severity="critical")
        r2, _ = self.ronda2(ctx, [FP, LIM, grave])
        self.assertEqual(self.por_ruta(r2, "util.py", "TRN-005")["bloqueo"], {"bloquea": True, "motivo": None})
        self.assertEqual(common.verdict(r2["findings"], common.load_profile("default")), "NO APROBADO")

    # ------------------------------------------------------------ g
    def test_g_regla_cambiada_entre_rondas_avisa_y_solo_bloquea_always_block(self):
        ctx = self.preparar()
        from dlc_audit import escaneo, render, validate
        cambiado = catalogo_con_regla_cambiada(common.load_catalog)
        with mock.patch.object(escaneo, "load_catalog", cambiado), mock.patch.object(validate, "load_catalog", cambiado), \
                mock.patch.object(render, "load_catalog", cambiado):
            fp = dict(FP, rule_version="1.1.0")
            medio = agente("TRN-005", "app.py", 4, "    except ValueError:", version="1.1.0")
            grave = agente("TRN-005", "app.py", 2, "    try:", severity="critical", version="1.1.0")
            r2, out = self.ronda2(ctx, [fp, LIM, medio, grave])
        self.assertIn("AVISO", out)
        self.assertIn("TRN-005", out)
        por_linea = {f["evidence"][0]["line_start"]: f for f in r2["findings"]
                     if f["evidence"][0]["path"] == "app.py" and f["rule_id"] == "TRN-005"}
        self.assertEqual(por_linea[4]["bloqueo"], {"bloquea": False, "motivo": "regla_cambiada"})
        self.assertEqual(por_linea[2]["bloqueo"], {"bloquea": True, "motivo": None})
        self.assertEqual(self.por_ruta(r2, "config.py", "TRN-005")["bloqueo"]["motivo"], "falso_positivo")

    # ------------------------------------------------------------ h
    def test_h_audit_repo_sobre_a_se_detiene_si_b_tiene_un_ciclo_abierto(self):
        rid = "20261209T100000Z-ficticio"
        git(self.work, "checkout", "-q", "-b", "B", "main")
        git(self.work, "push", "-q", "origin", "B")
        git(self.work, "checkout", "-q", "-b", f"audit/{rid}", "B")
        run = run_sintetico([])
        run["run_id"], run["target"]["ref"] = rid, "B"
        commit(self.work, {f".audit/{rid}/hallazgos.json": json.dumps(run)}, "auditoría de B")
        git(self.work, "push", "-q", "origin", f"audit/{rid}")
        out = self.cli("fetch", str(self.bare), "--ref", "A", code=1)
        self.assertIn("ERROR: ciclo abierto de la rama 'B'", out)
        self.assertFalse((self.wd / "trabajo" / "runs").exists(), "no debe generarse ningún run")


if __name__ == "__main__":
    unittest.main()
