"""Restaura el directorio de trabajo de la suite. Las pruebas no deben quitar DLC_AUDIT_WORKDIR: si lo hacen, el
valor de la suite vuelve (test_0_aislamiento fija DLC_AUDIT_SUITE_WORKDIR con el valor de la suite)."""
import os


def restaurar_workdir() -> None:
    valor = os.environ.get("DLC_AUDIT_SUITE_WORKDIR")
    if valor is None:
        os.environ.pop("DLC_AUDIT_WORKDIR", None)
    else:
        os.environ["DLC_AUDIT_WORKDIR"] = valor
