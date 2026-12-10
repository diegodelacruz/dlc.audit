# 2026-12-10 Limpieza de ramas de ciclos abandonados

Estado: aceptada (autorizada por el responsable del proyecto el 2026-12-10, respuesta al Bloque 4, opción b). Modifica la regla 2 de `AGENTS.md` (versión 1.13), que se anota sin borrar el texto anterior.

## Contexto

Un ciclo abandonado sin `APROBADO` deja ramas `audit/*` en el remoto. La regla 2 solo permitía borrar las ramas del ciclo aprobado, así que esas ramas quedaban para siempre o había que borrarlas a mano. Con P12, `fetch` ya avisa de ellas.

## Decisión

1. `cleanup --abandoned --repo <clon> --branch <rama> [--run-id <id>]` lista (simulación) las ramas `audit/*` de ciclos abandonados de la **misma** rama del objetivo. Con `--run-id`, la cadena de `baseline_run_id` de ese run es el ciclo en curso y no se toca.
2. Cada rama pasa la misma verificación de `cleanup`: un único commit sobre la revisión auditada y solo `.audit/<run_id>/`. La que no la pasa se informa como `RECHAZADA` y no se borra.
3. `--delete` exige `--ramas` con la lista exacta de la simulación, que el usuario confirmó de forma explícita en la conversación. Si la lista no coincide, no se borra nada.
4. Nunca borra ciclos de otras ramas ni el ciclo en curso. No guarda ningún registro.

## Motivo

Mantener el remoto limpio sin abrir una vía de borrado amplia: el alcance queda acotado a la misma rama, a ramas con contenido de auditoría puro y a una lista que el usuario ve y confirma.

## Pruebas

`tests/test_operacion_ciclo.py` (`CiclosAbandonadosTests`).
