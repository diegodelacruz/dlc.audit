# 2026-12-10 Memoria del ciclo y aprobaciones del usuario registradas por el auditor

Estado: aceptada (P4 y P8). Reemplaza parcialmente `20261202-fecha-aprobacion-limitacion.md` y el punto de `20261201-limite-limitacion-incumplimiento.md` que registraba la aprobación en el cierre del integrador. El resto de ambas sigue vigente.

## Contexto

Diagnóstico del 2026-12-10 (D3, D7 y D8):

- No existía un estado de falso positivo ni de justificación aceptada. El evaluador de juicio de la ronda siguiente no recibía las justificaciones y volvía a levantar lo mismo.
- La aprobación de una limitación la escribía el integrador en el cierre (`approved_by`, `approved_at`), aunque el protocolo pide que el usuario la confirme "en la conversación". No estaba definido el momento válido.
- El usuario trabaja siempre en conversaciones nuevas, en la nube: lo que solo vive en memoria o en el directorio temporal se pierde entre rondas.

## Decisión

1. **P4. Memoria del ciclo.** Archivo `decisiones.json` junto a `hallazgos.json`, publicado en `.audit/<run_id>/decisiones.json` de la rama de auditoría. Cada entrada tiene:
   - `huella` (id completo del hallazgo: regla + tipo + ruta + extracto normalizado);
   - `rule_id`, `path`, `tipo` (`falso_positivo` o `limitacion`) y `motivo`;
   - `approved_by`, `approved_at` y `run_id` (ronda en la que se registró).
2. La clave es la **huella completa**, no `finding_key`: un caso nuevo de la misma regla en el mismo archivo no se silencia.
3. Las decisiones se heredan ronda a ronda: `scan --baseline` y `simulate --baseline` copian al run nuevo las decisiones del baseline.
4. El evaluador de juicio lee `decisiones.json` y no vuelve a levantar lo que figura ahí. Además, el código marca como `falso_positivo` cualquier hallazgo con esa huella.
5. La lectura y la escritura van en `dlc_audit/memoria.py`, detrás de una interfaz reemplazable (`MemoriaCiclo`). La implementación vigente (`MemoriaRamaAuditoria`) lee de la rama `audit/<run_id>` o del directorio del run. El futuro modo local (D11) podrá guardarla en una carpeta sin tocar el resto.
6. Las decisiones se registran solo dentro del ciclo. Lo permanente sigue en `accepted_exceptions` del perfil.
7. **P8. Quién aprueba.** Solo el usuario aprueba. Lo hace en la conversación del auditor **antes** de pegar el cierre, y el auditor lo registra con `python -m dlc_audit decide`. `approved_at` lo calcula el código (instante UTC actual), así que siempre es anterior al `started_at` de la ronda que se ejecuta después. Una decisión con `approved_at` igual o posterior al inicio de la ronda no se aplica.
8. **El integrador solo propone.** Una `limitation` con `approved_by` o `approved_at` en el cierre se degrada a propuesta: `closure` emite un aviso, no un error, y no cuenta como aprobación. Las comprobaciones de forma de la limitación del cierre pasan también a aviso. El cierre admite por hallazgo un campo `proposal` (`{"tipo": "falso_positivo"|"limitacion", "motivo": "..."}`); `closure` lo lista como `PROPUESTA del integrador` y el auditor lo presenta al usuario, que decide con `python -m dlc_audit decide` en la conversación del auditor. El integrador ya no escribe `approved_by` ni `approved_at` (plantilla `templates/prompt-integrador.md.tmpl`).
9. `decide` rechaza registrar una limitación sobre un hallazgo `critical` o `high`, o sobre una regla de `approval.no_limitation_rules`.
10. **Salvaguarda de hallazgos graves (añadida el 2026-12-10, respuesta al Bloque 5).** `approved_by` es solo texto y el falso positivo se evalúa antes que `approval.always_block`, así que un agente podría silenciar un hallazgo grave (por ejemplo, un secreto `TRN-001`) sin preguntar. Por eso:
   - `decide` y `decide --extiende` de tipo `falso_positivo` sobre un hallazgo de `approval.always_block` exigen `--confirmo-grave`. Sin él, fallan con un mensaje que pide preguntar explícitamente al usuario. La entrada se guarda con `"confirmo_grave": true`.
   - `clasificar` solo aplica un falso positivo sobre un hallazgo de `always_block` si la decisión tiene `confirmo_grave: true`. Una entrada escrita a mano en `decisiones.json` sin esa marca no lo silencia.
   - `render` muestra esos casos al inicio del informe, en "Hallazgos graves marcados como falso positivo por el usuario" (regla, ruta, motivo, quién y cuándo).
   - Las skills `audit-repo` y `reaudit` nunca usan `--confirmo-grave` sin la confirmación literal del usuario en la conversación para ese hallazgo concreto.
   - Pruebas: `tests/test_operacion_ciclo.py` (`ConfirmacionGraveTests`).

Lo decide el responsable del proyecto en la conversación del 2026-12-10.

## Motivo

La aprobación la da quien tiene autoridad (el usuario), la registra quien no es parte interesada (el auditor), y queda en la rama de auditoría, que sobrevive a una conversación nueva. Así se elimina la reaparición de lo ya decidido.

## Consecuencias

- `dlc_audit/memoria.py` (nuevo), comando `decide` y comando `baseline` (extrae `hallazgos.json` y `decisiones.json` de la rama `audit/<run_id>`), `dlc_audit/closure.py`, `dlc_audit/gitops.py` (`publish` incluye `decisiones.json`).
- Pruebas: `tests/test_memoria_ciclo.py`; `tests/test_limitaciones.py` se adapta: los antiguos errores de aprobación en el cierre pasan a avisos.
- Sin rama publicada no hay memoria entre conversaciones. Resuelto por P15 (`20261210-rama-de-auditoria-obligatoria.md`, aceptada): la rama es obligatoria.
