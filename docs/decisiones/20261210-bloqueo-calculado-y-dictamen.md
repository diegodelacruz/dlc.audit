# 2026-12-10 Bloqueo calculado por hallazgo y dictamen desde la ronda 2

Estado: aceptada (P18, P1, P5, P10 y P14). Precisa el dictamen de `20261126-protocolo-auditor-integrador.md` y los criterios de cierre de `docs/protocolo.md`. Complementa `20261201-maximo-de-rondas.md` y `20261202-aviso-max-rondas-por-codigo.md`, que siguen vigentes.

## Contexto

Diagnóstico del 2026-12-10 (D1, D4, D13 y S3): `verdict()` solo miraba severidad, certeza y `origen`. En la ronda 2 bloqueaban hallazgos que el integrador no había causado (heredados, archivos no tocados, reglas cambiadas en dlc.audit) e ignoraba las limitaciones aceptadas que el protocolo admite.

## Decisión

1. **P18.** Cada hallazgo lleva un campo calculado por código, `bloqueo = {"bloquea": bool, "motivo": str|null}`. `verdict()`, `render` y el informe usan solo ese campo. Motivos de no bloqueo:
   - `falso_positivo`: falso positivo aprobado. No cuenta como observación.
   - `heredado`: de la rama base (`origen: base`).
   - `limitacion_aceptada`: limitación aceptada válida.
   - `regla_cambiada`: regla nueva o con otra versión respecto al inicio del ciclo.
   - `fuera_del_diff`: hallazgo nuevo en un archivo no tocado desde el baseline.
   - `max_rondas`: observación en la ronda `max_rondas`.
   - `severidad`: su severidad no está en `approval.block_on`.
   - `no_verificado`: es `unverified` y `approval.unverified_blocks` es `false`.

   Se asigna en `validate --assign-ids` y `--final`, y se recalcula en `render`, `publish` y `cleanup`. Un run sin el campo (runs antiguos) se clasifica al vuelo, con las mismas reglas.
2. **P1.** Desde la ronda 2 bloquean solo dos tipos de hallazgo:
   - los persistentes del baseline (vinculados con `match_findings`) sin una decisión aceptada;
   - los nuevos con evidencia en un archivo del diff `baseline.target.revision..nueva punta de la rama` (regresiones).

   Los nuevos en archivos no tocados son informativos (`fuera_del_diff`), salvo `critical` (cualquier certeza) y `high` `verified`, que bloquean. La lista vive en `approval.always_block` del perfil.
3. **P5.** Un hallazgo con limitación aceptada válida no bloquea. El dictamen pasa a ser `APROBADO CON OBSERVACIONES`, nunca `APROBADO`. Una limitación es válida si cumple todo lo siguiente:
   - está registrada por el auditor con `decide` (ver `20261210-memoria-del-ciclo-y-aprobaciones.md`);
   - es anterior al inicio de la ronda;
   - la severidad no es `critical` ni `high`;
   - la regla no está en `approval.no_limitation_rules` (por defecto, `STB-*` y `TRN-001`).
4. **P10.** En la ronda `max_rondas`, `critical` bloquea siempre (cualquier certeza) y `high` bloquea solo si es `verified`; lo demás pasa a observaciones (`max_rondas`). Usa la misma lista `approval.always_block`.
5. **P14.** No se fijan versiones antiguas: `validate` sigue exigiendo la versión vigente de cada regla. Al inicio del ciclo se guardan `auditor.revision`, `profile.version` y la versión de cada regla (`ciclo.origen`), y se arrastran ronda a ronda. Si cualquiera cambió, la ronda emite `AVISO`, y los hallazgos de reglas cuya versión cambió (o que no existían) son informativos en el resto del ciclo (`regla_cambiada`).
6. **Orden de evaluación.** **Modificado el 2026-12-10 por `20261210-heredado-antes-que-severidad.md`:** `heredado` pasa a evaluarse justo después de `falso_positivo`. Orden original: ~~`falso_positivo`, `severidad`, `no_verificado`, `heredado`~~. En orden: `falso_positivo`, `heredado`, `severidad`, `no_verificado`, `limitacion_aceptada`, `regla_cambiada`, `fuera_del_diff` y `max_rondas`. Las tres últimas no se aplican a un hallazgo de `approval.always_block`. La excepción para `regla_cambiada` la confirmó el usuario el 2026-12-10: un cambio de versión de una regla (por ejemplo, `TRN-001`, secretos) no deja sin bloqueo un `critical` en ese ciclo. Se mantiene la regla vigente "los no verificados no bloquean": un `critical` `unverified` no bloquea en ninguna ronda (confirmado por el usuario el 2026-12-10).
7. **Sospechas graves sin verificar.** Los hallazgos `critical` o `high` con certeza `unverified` se muestran al inicio del informe, en la sección "Sospechas graves sin verificar: decide el usuario", antes del resumen ejecutivo. Las skills `audit-repo` y `reaudit` los mencionan primero en el resumen al usuario. No cambian el dictamen.

Lo decide el responsable del proyecto en la conversación del 2026-12-10.

## Motivo

El integrador solo debe responder por lo que cambió o dejó sin corregir. Lo demás se informa, pero no reabre el ciclo. Los riesgos graves (`critical`, `high` `verified`) siguen bloqueando siempre.

## Consecuencias

- `dlc_audit/bloqueo.py` (nuevo), `dlc_audit/common.py` (`verdict`, `is_blocking`), `dlc_audit/render.py`, `profiles/default.json` (`approval.always_block`, `approval.no_limitation_rules`).
- Pruebas: `tests/test_bloqueo.py`.
- Riesgo aceptado: un defecto `medium` real de la rama no detectado en la ronda 1, en un archivo que la ronda 2 no toca, se informa pero no bloquea.
