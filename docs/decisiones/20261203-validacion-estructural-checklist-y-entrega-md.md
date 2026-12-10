# 2026-12-03 Validación estructural, checklist del informe y entrega en .md

Estado: aceptada. Anotación (2026-12-10): la entrega sin rama publicada está en revisión por la propuesta `20261210-rama-de-auditoria-obligatoria.md` (pendiente de confirmación).

## Contexto

Las rondas de auditoría se alargaban porque el auditor juzgaba si el repositorio funcionaba, algo que no puede comprobar sin ejecutarlo ni conectarse a servidores. Además, el integrador no tenía una lista de casillas para marcar, y sin permiso de escritura en el repositorio auditado no había forma de entregar el informe completo.

## Decisión

1. **Alcance: solo validación estructural, de estándares y de seguridad estática.** El auditor no evalúa si el repositorio funciona. No ejecuta código, pruebas ni comandos del proyecto, y no se conecta a servidores, bases de datos ni APIs. Un hallazgo se registra solo si se ve en el código (por ejemplo, una ruta sin middleware de autenticación), nunca porque no se pudo probar. La corrección la hace el integrador o un agente como Codex, no el auditor.
2. **Sin límite de líneas por archivo.** El tamaño no es un hallazgo. La regla `PYT-008` evalúa si un módulo mezcla responsabilidades (cálculo con acceso a datos, red, archivos o CLI), que es lo que afecta a pruebas, seguridad y cambios.
3. **Reglas nuevas, con la versión inicial 1.0.0:**
   - `TRN-010` (determinista): enlaces relativos rotos en documentación Markdown (no en skills ni agentes, que cubre `SKL-010`).
   - `SKL-017` (determinista): si hay skills o agentes, debe existir `AGENTS.md` en la raíz, y `CLAUDE.md` (si existe) debe referenciarlo.
   - `PYT-008` (juicio): mezcla de responsabilidades en un módulo.
4. **Checklist en el informe.** Cada hallazgo aparece como casilla en la sección "Checklist para el integrador". El integrador marca `fixed` en su cierre; cualquier otro estado exige `note`. La verificación sigue siendo el cierre, no la casilla: el auditor comprueba cada id contra el repositorio.
5. **Entrega en `.md` si no hay permiso de escritura.** `publish --push` no falla cuando el `push` es rechazado: devuelve `push_error` y no crea la rama. En ese caso el informe completo (`informe.md`) y el prompt del integrador se entregan al usuario como archivos descargables. Los archivos siguen en el directorio temporal y no se guardan en dlc.audit.

## Motivo

Reduce las rondas de ida y vuelta al separar lo que el auditor puede comprobar (estructura, estándares, seguridad estática) de lo que solo se comprueba ejecutando el sistema. El checklist deja un único lugar donde el integrador declara el estado de cada hallazgo. La entrega en `.md` evita que la falta de permisos bloquee la auditoría.

## Consecuencias

- Los hallazgos de NOD-001 de rondas anteriores, que pedían comprobar que la protección era alcanzable de extremo a extremo, quedan fuera de alcance.
- `SKL-017` y `TRN-010` pueden añadir hallazgos a repositorios que hoy aprueban. Es el efecto esperado de la regla.
- Actualización (2026-12-04): sin rama publicada, `publish` regenera `prompt-integrador.md` en su variante sin rama (`render --sin-rama`), que remite a `informe.md`. El informe incluye el criterio de aceptación de cada hallazgo para ser suficiente por sí solo.
- La regla `PYT-008` es de juicio: su resultado depende de la evaluación del auditor y se marca con su certeza.
