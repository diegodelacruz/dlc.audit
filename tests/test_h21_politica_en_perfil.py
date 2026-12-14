"""H-21 (decisión 20261214-politica-de-observaciones-en-perfil): los motivos no corregibles y los grupos del informe
viven en profiles/default.json. Sin ellos en el perfil, el código usa los mismos valores por defecto."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import json
import unittest
from pathlib import Path

from apoyo_ciclo import hallazgo
from dlc_audit.common import NO_CORREGIBLES_DEFECTO, GRUPOS_OBSERVACION_DEFECTO, corregibles, grupos_observacion, politica_observaciones

ROOT = Path(__file__).resolve().parent.parent


class PoliticaEnPerfilTests(unittest.TestCase):
    def test_el_perfil_declara_la_politica_con_los_valores_por_defecto(self):
        perfil = json.loads((ROOT / "profiles" / "default.json").read_text(encoding="utf-8"))
        obs = perfil["observaciones"]
        self.assertEqual(tuple(obs["no_corregibles"]), NO_CORREGIBLES_DEFECTO)
        self.assertEqual(tuple((g["clave"], g["titulo"], tuple(g["motivos"])) for g in obs["grupos"]),
                         GRUPOS_OBSERVACION_DEFECTO)

    def test_sin_politica_en_el_perfil_se_usan_los_valores_por_defecto(self):
        self.assertEqual(politica_observaciones({})["no_corregibles"], NO_CORREGIBLES_DEFECTO)

    def test_cambiar_el_perfil_cambia_que_es_corregible(self):
        f = hallazgo("F-fuera", "a.py")
        f["bloqueo"] = {"bloquea": False, "motivo": "fuera_del_diff"}
        self.assertEqual(corregibles([f]), [])
        perfil = {"observaciones": {"no_corregibles": ["heredado"]}}
        self.assertEqual([x["id"] for x in corregibles([f], perfil)], ["F-fuera"])


    def test_cambiar_los_grupos_cambia_donde_aparece_cada_observacion(self):
        f = hallazgo("F-sev", "a.py", severity="low")
        f["bloqueo"] = {"bloquea": False, "motivo": "severidad"}
        perfil = {"observaciones": {"grupos": [{"clave": "propio", "titulo": "Propio", "motivos": ["severidad"]}]}}
        grupos = grupos_observacion([f], perfil)
        self.assertEqual([x["id"] for x in grupos["propio"]], ["F-sev"])
        self.assertNotIn("pendientes", grupos)


if __name__ == "__main__":
    unittest.main()
