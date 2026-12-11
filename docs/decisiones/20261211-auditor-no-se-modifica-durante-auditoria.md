# 2026-12-11 El auditor no modifica dlc.audit durante una auditoría

Estado: aceptada (pedida por el responsable del proyecto el 2026-12-11, tras la prueba manual del ciclo con rama). Añade la regla 13 de `AGENTS.md` (versión 1.14).

## Contexto

En la ronda 1 de la prueba manual, la conversación del auditor encontró un defecto real del propio auditor (hallazgos heredados de severidad `low` o certeza `unverified` clasificados como de la rama) y lo corrigió en la misma conversación, con un commit en otra rama de dlc.audit. La ronda 2 se ejecutó en una conversación nueva sobre la rama de desarrollo, sin esa corrección: 9 hallazgos recibieron el motivo `severidad` en lugar de `heredado` y se generaron 5 prompts de cambio sobre deuda de `main`.

El control de estado del auditor (decisión `20261210-estado-del-auditor.md`) exige que dlc.audit esté limpio y su commit en una rama remota, pero no impide que el auditor commitee y publique un cambio suyo en mitad de un ciclo. Con eso, cada ronda puede ejecutar una versión distinta del auditor sin que nadie lo haya revisado, y el auditor pasa a ser juez y parte de su propia herramienta.

## Decisión

1. En una conversación de auditoría (`audit-repo` o `reaudit`) el auditor no edita, no commitea ni publica nada de dlc.audit: código, reglas, perfiles, skills ni documentación.
2. Si encuentra un defecto del propio auditor, lo reporta al usuario con la evidencia (comando, archivo y salida), detiene el ciclo sin publicar ni entregar el resultado afectado y le pide que lo corrija en una conversación de desarrollo aparte.
3. El ciclo se reanuda en una conversación nueva, con dlc.audit ya corregido e integrado en la rama que usan las conversaciones del auditor.
4. Se aplica en `AGENTS.md` (regla 13) y en las skills `audit-repo` y `reaudit`.

## Motivo

Separar el rol de auditor del de desarrollador de la herramienta: un cambio al auditor pasa por su propio ciclo de desarrollo (pruebas, decisión, revisión) y todas las rondas de un ciclo usan la misma versión revisada. Detener el ciclo evita entregar un dictamen calculado con un defecto conocido.

## Límites [Inferencial]

La regla es de procedimiento: el código no impide que una conversación edite dlc.audit. La señal técnica existente es el `AVISO` que emite una ronda cuando la versión del auditor cambió durante el ciclo.

## Mejora futura (no implementada)

Bloqueo técnico de la regla 13: que `scan` rechace ejecutarse si el commit de dlc.audit no está en la rama acordada para auditar (rama parametrizada en el perfil). El responsable del proyecto decidió el 2026-12-11 no implementarlo por ahora. Se retoma solo si el caso se repite, es decir, si una conversación de auditoría vuelve a modificar dlc.audit.
