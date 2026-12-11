# 2026-12-10 Rama de auditoría obligatoria en modo remoto

Estado: aceptada (confirmada por el responsable del proyecto el 2026-12-10). Reemplaza en el punto de la entrega sin rama a la regla 11 de `AGENTS.md` y a la decisión `20261203-validacion-estructural-checklist-y-entrega-md.md`.

Motivo del usuario: "trabajo siempre en conversaciones nuevas desde la nube; la memoria del ciclo debe viajar en la rama, no en archivos que yo cargue a mano."

## Contexto

Diagnóstico del 2026-12-10 (D8): sin rama `audit/<run_id>` publicada, el baseline de la ronda siguiente y la memoria del ciclo (`decisiones.json`) solo existen en el directorio temporal, que no sobrevive a una conversación nueva en la nube.

## Decisión (P15)

1. En modo remoto, la rama `audit/<run_id>` es obligatoria.
2. Si `publish --push` no puede escribir, se detiene con error y pide permiso de escritura.
3. Se elimina el flujo de reauditoría sin rama publicada: `render --sin-rama`, la regeneración del prompt en `publish` y el baseline tomado del directorio temporal.

## Conflicto detectado

- La regla 11 de `AGENTS.md` dice: "Si `publish --push` no puede escribir en el repositorio auditado, se entrega `informe.md` como archivo descargable, y `prompt-integrador.md` también cuando el usuario lo pide".
- La decisión `20261203-validacion-estructural-checklist-y-entrega-md.md` define ese mismo flujo.

Esta decisión las reemplaza en ese punto. El texto anterior de la regla 11 se conserva anotado como reemplazado.

## Alternativa descartada (Bloque 0)

Si `publish` no puede empujar, se entregan también `hallazgos.json` y `decisiones.json` como archivos descargables, y `reaudit` acepta esos archivos adjuntos como baseline. Mantiene la regla 11, a costa de que el usuario transporte dos archivos más.

## Implementación

- `gitops.publish`: si el push falla, lanza `GitError` con el mensaje "pida al usuario permiso de escritura" y la referencia a esta decisión. `publish --push` devuelve 1 y no regenera nada.
- Se retiraron `render --sin-rama`, la variante sin rama del prompt del integrador y `push_error` en la salida de `publish`.
- `reaudit` toma el baseline solo de la rama con `python -m dlc_audit baseline`.
- Pruebas: `tests/test_validacion_estructura.py` (bloque P15).
