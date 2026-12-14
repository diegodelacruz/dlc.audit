# 2026-12-14 P3: base por defecto de scan (H-05)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
La base contra la que `scan` mide el atraso es la rama por defecto del remoto (HEAD de `origin`). Se puede cambiar con `--base`. Si no se puede determinar, `scan` termina con error e indica `--base <rama>`. No se usa `main` como valor silencioso.

## Motivo
`default_branch()` devolvía `main` sin avisar cuando no había `origin/HEAD`, lo que ocultaba el problema.

## Pruebas
`tests/test_h05_scan_atrasada.py`.
