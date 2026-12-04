# 2026-12-04 Los prompts que el usuario pega son inmutables

Estado: aceptada

## Contexto

El prompt de revisión que se redactó a mano para el auditor incluía marcadores `<...>` (la URL de la rama y el cierre del integrador) y una lista de ids incompleta (`SKL-015-...`). Para usarlo, el usuario tenía que completarlo o pedir ayuda. La regla 10 de `AGENTS.md` exigía que los prompts salieran de `render`, pero no prohibía los huecos.

## Decisión

1. Un prompt que el usuario copia y pega no contiene marcadores `<...>` ni datos por completar. Si falta un dato, el auditor lo pregunta antes de generarlo.
2. `python -m dlc_audit revision <baseline.json>` genera el prompt de auditoría completa desde el baseline: URL, rama, run anterior, revisión y la lista de todos los hallazgos del baseline con su id. Usa `templates/prompt-revision.md.tmpl`.
3. `revision` falla con `ERROR:` si falta la URL o la rama, y `render` de revisión comprueba que el texto no tenga marcadores antes de entregarlo.
4. La única excepción son las plantillas del prompt del integrador, cuyos huecos los rellena el integrador. El usuario no las completa.

## Motivo

El usuario no debe revisar ni completar prompts durante el proceso. Cada prompt debe poder pegarse sin lectura previa.

Pruebas: `tests/test_roles_prompts.py`, clase `RevisionPromptTests` (sin marcadores, todos los ids del baseline, error si falta la rama).

Decide el responsable del proyecto el 2026-12-04.
