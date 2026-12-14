"""Aviso por código cuando la ronda supera max_rondas (decisión 20261202-aviso-max-rondas-por-codigo)."""
from __future__ import annotations

from tests import aislamiento
aislamiento.comprobar()
import unittest

from dlc_audit.common import load_profile, max_rondas_of, round_warning


class RoundWarningTests(unittest.TestCase):
    def test_ronda_4_genera_aviso_y_ronda_3_no(self):
        self.assertIsNone(round_warning({"round": 3}, 3))
        aviso = round_warning({"round": 4}, 3)
        self.assertIsNotNone(aviso)
        self.assertIn("ronda 4", aviso)
        self.assertIn("máximo de 3", aviso)

    def test_ronda_1_no_genera_aviso(self):
        self.assertIsNone(round_warning({"round": 1}, 3))

    def test_sin_round_se_toma_como_ronda_1(self):
        self.assertIsNone(round_warning({}, 3))

    def test_sin_maximo_no_hay_aviso(self):
        self.assertIsNone(round_warning({"round": 9}, None))
        self.assertIsNone(round_warning({"round": 9}, 0))


class ProfileMaxRondasTests(unittest.TestCase):
    def test_perfil_default_declara_tres_rondas(self):
        profile = load_profile("default")
        self.assertEqual(profile["max_rondas"], 3)
        self.assertIsInstance(profile["max_rondas"], int)

    def test_max_rondas_of_lee_el_perfil_del_run(self):
        run = {"profile": {"name": "default", "version": "1.6.0"}, "round": 4}
        self.assertEqual(max_rondas_of(run), 3)
        self.assertIsNotNone(round_warning(run, max_rondas_of(run)))


if __name__ == "__main__":
    unittest.main()
