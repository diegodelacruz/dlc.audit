# 2026-12-10 Rama de auditoría obligatoria en modo remoto

Estado: propuesta, pendiente de confirmación. Contradice la regla 11 de `AGENTS.md` y la decisión vigente `20261203-validacion-estructural-checklist-y-entrega-md.md`. Según las instrucciones de trabajo, no se implementa hasta que el usuario lo confirme.

## Contexto

Diagnóstico del 2026-12-10 (D8): sin rama `audit/<run_id>` publicada, el baseline de la ronda siguiente y la memoria del ciclo (`decisiones.json`) solo existen en el directorio temporal, que no sobrevive a una conversación nueva en la nube.

## Propuesta (P15, decisión del usuario del 2026-12-10)

1. En modo remoto, la rama `audit/<run_id>` es obligatoria.
2. Si `publish --push` no puede escribir, se detiene con error y pide permiso de escritura.
3. Se elimina el flujo de reauditoría sin rama publicada: `render --sin-rama`, la regeneración del prompt en `publish` y el baseline tomado del directorio temporal.

## Conflicto detectado

- La regla 11 de `AGENTS.md` dice: "Si `publish --push` no puede escribir en el repositorio auditado, se entrega `informe.md` como archivo descargable, y `prompt-integrador.md` también cuando el usuario lo pide".
- La decisión `20261203-validacion-estructural-checklist-y-entrega-md.md` define ese mismo flujo.

Si se confirma, esta decisión las reemplaza en ese punto y la regla 11 se reescribe.

## Alternativa que se propuso antes (Bloque 0)

Si `publish` no puede empujar, se entregan también `hallazgos.json` y `decisiones.json` como archivos descargables, y `reaudit` acepta esos archivos adjuntos como baseline. Mantiene la regla 11, a costa de que el usuario transporte dos archivos más.
