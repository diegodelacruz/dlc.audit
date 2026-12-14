# 2026-12-14 P4: cadena de rondas del ciclo en el run (H-04)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
`run["ciclo"]["cadena"]` guarda la lista de `run_id` del ciclo, de la primera ronda a la actual. El prompt de merge la usa para generar comandos literales (`git worktree remove --force ../audit-<sello>` y `git branch -D audit/<run_id>`). Los `run_id` que no cumplan el formato de run se ignoran. La ronda final siempre se incluye.

## Motivo
Sin la cadena, el prompt de merge solo conoce el run final y no puede nombrar las ramas de las rondas anteriores sin huecos.

## Pruebas
`tests/test_h04_merge_sin_huecos.py`.
