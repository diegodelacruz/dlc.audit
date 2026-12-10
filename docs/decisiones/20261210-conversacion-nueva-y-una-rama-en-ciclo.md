# 2026-12-10 Conversación nueva por defecto y una sola rama en ciclo de auditoría

Estado: aceptada (P9, P11 y P12, opción a). Reemplaza el valor `MISMA` del `handoff` del perfil `default` (ver `20261126-protocolo-auditor-integrador.md`).

## Contexto

Diagnóstico del 2026-12-10 (D8 y D10):

- El perfil indicaba `MISMA` para ambos roles, pero el usuario abre siempre una conversación nueva en cada ronda, en la nube.
- `AGENTS.md` (Code Review Rules, punto 8) hablaba de severidades P0 y P1, que no existen en el modelo.
- La tabla de roles del protocolo limitaba el integrador a Claude Code.

## Decisión

1. **P9.** `handoff` por defecto: `NUEVA` para el integrador y para el auditor. Se crea una versión nueva del perfil.
2. **P11.**
   - El punto 8 de las Code Review Rules pasa a "bloquean `critical` y `high`".
   - En la tabla de roles, el integrador es "un agente en cualquier plataforma (Claude Code, Codex, ChatGPT, Antigravity) con acceso al repositorio de trabajo".
3. **P12, opción (a).** Regla operativa: puede haber varias ramas de trabajo en paralelo, pero **solo una en ciclo de auditoría a la vez**; las demás esperan a que esa se integre a `main`. `fetch` avisa si el remoto tiene ramas `audit/*` sin limpiar (ciclo abierto), y la skill `audit-repo` lo informa al usuario antes de seguir. Implementación: `gitops.open_cycles` lee `.audit/<run_id>/hallazgos.json` de cada rama `audit/*` del remoto.

   **Modificado el 2026-12-10 (respuesta del usuario al Bloque 3): bloqueo duro.** `fetch` termina con error si hay un ciclo abierto de otra rama del mismo repositorio y solo continúa con `--allow-open-cycle`, que la skill usa únicamente tras la confirmación explícita del usuario. Además avisa, sin bloquear, de las ramas `audit/*` de ciclos abandonados de la misma rama (`gitops.classify_cycles`; en la reauditoría, `--run-id` marca la cadena del ciclo en curso). El usuario pidió además ofrecer limpiarlas con `cleanup`; tras su autorización, se implementó con `cleanup --abandoned` (decisión `20261210-limpieza-de-ciclos-abandonados.md`, que modifica la regla 2 de `AGENTS.md`). Pruebas: `tests/test_operacion_ciclo.py`.
4. La opción (b) ("al avanzar `main`, reauditar sin juicio nuevo las ramas aprobadas sin conflictos") queda para una rama futura.

Lo decide el responsable del proyecto en la conversación del 2026-12-10.

## Motivo

Los prompts y las skills deben describir la forma real de trabajo. Con una sola rama en ciclo, la aprobación de `main + rama` no queda invalidada por otra integración en curso.

## Consecuencias

- `profiles/default.json`, `AGENTS.md`, `docs/protocolo.md`, `skills/audit-repo/SKILL.md`, `skills/reaudit/SKILL.md`, `dlc_audit/__main__.py` (`cmd_fetch`).
