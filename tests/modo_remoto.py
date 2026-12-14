"""Parche de prueba de la clasificación de origen (D-01, opción A confirmada por el responsable el 2026-12-14).

Las pruebas del modo remoto usan un repositorio git local (bare) como si fuera el remoto. En producción esa ruta
es modo local y el modo remoto la rechaza. Este parche SOLO existe en las pruebas: el código de producción no
tiene ningún flag, variable de entorno ni camino que permita rutas en modo remoto.
"""
from __future__ import annotations

from unittest import mock

from dlc_audit import gitops


def activar() -> mock._patch:
    """Activa el parche; quien lo llama debe detenerlo en tearDownModule."""
    parche = mock.patch.object(gitops, "clasificar_origen", side_effect=lambda texto: ("remoto", texto))
    parche.start()
    return parche
