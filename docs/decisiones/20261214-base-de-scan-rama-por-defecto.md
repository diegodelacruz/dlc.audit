# 2026-12-14 P3: base por defecto de scan (H-05)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
La base contra la que `scan` mide el atraso es la rama por defecto del remoto (HEAD de `origin`). Se puede cambiar con `--base`. Si no se puede determinar, `scan` termina con error e indica `--base <rama>`. No se usa `main` como valor silencioso.

## Motivo
`default_branch()` devolvía `main` sin avisar cuando no había `origin/HEAD`, lo que ocultaba el problema.

## Pruebas
`tests/test_h05_scan_atrasada.py`.

## Anotación (2026-12-14, respuesta al Bloque 1)

El comparativo de atraso solo se hace cuando la rama auditada es distinta de la base. Si la rama es la base (por ejemplo, auditar `main` en un clon con HEAD de origin), `scan` no exige `--base` ni comprueba `behind`; el run registra `scan_base` con `behind: 0`. Prueba: `tests/test_h05_scan_atrasada.py` (`test_auditar_la_propia_base_no_exige_base_ni_comprueba_atraso`).

Un clon sin HEAD de origin no permite saber cuál es la base. En ese caso `scan` termina con error, sin asumir `main` ni `master`, y muestra el comando exacto a ejecutar, con la ruta y la rama reales:

```
ERROR: no se puede determinar la rama base (el clon no tiene HEAD de origin).
Ejecute: python -m dlc_audit scan <ruta-clon> --ref <rama> --base <rama-base>  (sustituya <rama-base> por la rama contra la que se integra; no se asume main ni master).
```

Esto se aplica también cuando se audita la propia base, porque sin HEAD de origin no se puede confirmar que lo sea. Decisión del responsable (Bloque 2, 2026-12-14). Prueba: `tests/test_h05_scan_atrasada.py` (`test_sin_head_de_origin_pide_el_comando_exacto_con_base`).
