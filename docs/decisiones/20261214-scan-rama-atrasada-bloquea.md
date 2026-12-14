# 2026-12-14 Q7: scan bloquea una rama atrasada (H-05)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
`scan` de una rama distinta de la base comprueba si está atrasada. Con `behind > 0` termina con error, salvo `--allow-behind --confirmacion "<frase>"`. Se registra `scan_base` (base, rama y `behind`) en el run. La base se define en `20261214-base-de-scan-rama-por-defecto`.

## Motivo
La regla 12 dependía de que el agente siguiera el texto de la skill. Un `scan` de una rama atrasada aprobaba algo que no se había integrado con `main`.

## Pruebas
`tests/test_h05_scan_atrasada.py`.
