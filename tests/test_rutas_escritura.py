"""Rutas de escritura y de borrado: purge no borra raíces ajenas y publish valida run_id antes de usarlo en rutas."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from dlc_audit.__main__ import main
from dlc_audit.common import ROOT, PolicyError, purge_root_is_safe
from dlc_audit.gitops import GitError, publish


class PurgeGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        old = os.environ.get("DLC_AUDIT_WORKDIR")
        def restore():
            if old is None:
                os.environ.pop("DLC_AUDIT_WORKDIR", None)
            else:
                os.environ["DLC_AUDIT_WORKDIR"] = old
        self.addCleanup(restore)

    def test_refuses_filesystem_root_and_home(self):
        for unsafe in (Path("/"), Path.home()):
            with self.subTest(path=str(unsafe)), self.assertRaises(PolicyError):
                purge_root_is_safe(unsafe)

    def test_refuses_ancestors_of_home_and_the_repository_itself(self):
        with self.assertRaises(PolicyError):
            purge_root_is_safe(Path.home().parent)
        for unsafe in (ROOT, ROOT.parent):
            with self.subTest(path=str(unsafe)), self.assertRaises(PolicyError):
                purge_root_is_safe(unsafe)

    def test_purge_all_refuses_root_via_cli_and_deletes_nothing(self):
        os.environ["DLC_AUDIT_WORKDIR"] = "/"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["purge", "--all"]), 2)
        self.assertIn("no es un directorio de trabajo válido", out.getvalue())

    def test_purge_all_removes_only_tool_subdirectories(self):
        base = self.tmp / "wd"
        trabajo = base / "trabajo"  # D-03: DLC_AUDIT_WORKDIR es la base; purge trabaja dentro de trabajo/
        subs = ("runs", "clones", "demo", "simulations", "packages")
        for sub in subs:
            (trabajo / sub / "x").mkdir(parents=True)
            (trabajo / sub / "x" / "a.json").write_text("{}", encoding="utf-8")
        ajeno = base / "no_es_de_la_herramienta.txt"
        ajeno.write_text("dato ajeno", encoding="utf-8")
        os.environ["DLC_AUDIT_WORKDIR"] = str(base)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["purge", "--all"]), 0)
        for sub in subs:
            self.assertFalse((trabajo / sub).exists(), sub)
        self.assertTrue(ajeno.exists(), "purge --all no debe tocar archivos fuera de sus subcarpetas")


class PublishRunIdTests(unittest.TestCase):
    def _run_file(self, rid) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        p = d / "hallazgos.json"
        p.write_text(json.dumps({"run_id": rid, "target": {"path": str(d), "revision": "0" * 40}}), encoding="utf-8")
        return p

    def test_rejects_invalid_run_id_before_any_git_call(self):
        for rid in ("../../escape", "20261204T040344Z-../x", "", None, "audit/otra"):
            with self.subTest(run_id=rid), self.assertRaises(GitError) as ctx:
                publish(self._run_file(rid))
            self.assertIn("run_id no válido", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
