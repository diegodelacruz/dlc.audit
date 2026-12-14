# 2026-12-14 Limpieza en `finally` sin ocultar el error principal (riesgo 4)

Estado: aceptada. Origen: punto 4 de la respuesta del responsable al Bloque 2 (2026-12-14).

## Contexto
`publish` y `simulate_integration` borraban sus carpetas de trabajo en un `finally`. Si la limpieza fallaba (por ejemplo, un archivo bloqueado en Windows), `borrar_arbol` lanzaba `PolicyError` y ocultaba el error original (por ejemplo, un `GitError` de la integración).

## Decisión
- `common.limpiar_carpeta(ruta, raices, principal)` es la forma de limpiar en un `finally`:
  - sin error principal, un fallo de limpieza se propaga;
  - con error principal, el error original se conserva y el fallo de limpieza se añade como nota (`add_note`, Python 3.11 o superior).
- Patrón en `publish` y `simulate_integration`: `except BaseException as exc: principal = exc; raise`, y en el `finally` se llama a `limpiar_carpeta`.

## Motivo
El diagnóstico debe llegar al usuario. Un error de limpieza no debe sustituir a la causa.

## Consecuencias
- Prueba: `tests/test_commit3_entorno.py` (`LimpiezaSinOcultarTests`).
