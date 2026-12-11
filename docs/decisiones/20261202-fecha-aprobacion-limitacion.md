# 2026-12-02 Fecha de aprobación de una limitación: ancla y precisión

Estado: aceptada. Anotación (2026-12-10): reemplazada parcialmente por `20261210-memoria-del-ciclo-y-aprobaciones.md`: la aprobación la registra el auditor con `decide` (approved_at calculado por código); la del cierre del integrador es solo una propuesta.

## Contexto

La decisión `20261201-limite-limitacion-incumplimiento.md` exige que `approved_at` sea anterior al inicio de la ronda que evalúa el cierre, pero no fijaba la ronda de referencia ni la precisión. La aprobación puede darse en cualquier punto del ciclo: en la ronda inicial, en una intermedia o en la final.

## Decisión

1. **Ancla (opción A):** `approved_at` debe ser estrictamente anterior a `started_at` de la ronda que evalúa el cierre. No importa en qué ronda se originó el hallazgo ni en cuál se aprobó. La aprobación de la ronda que originó el hallazgo no es un requisito.
2. **Precisión:** `approved_at` es fecha y hora en UTC con el formato `AAAA-MM-DDThh:mm:ssZ`, el mismo que `started_at`. Una fecha sin hora (`AAAA-MM-DD`) se rechaza. La comparación es por instante, no por día.
3. **Igualdad:** una aprobación con el mismo instante que `started_at` se rechaza. La condición es estricta.
4. **Sin periodo de transición:** las limitaciones con `AAAA-MM-DD` se rechazan desde esta versión. No hay limitaciones aceptadas en el repositorio que dependan del formato anterior.

## Motivo

- Con la opción A, la aprobación es válida desde que el usuario la da, siempre que sea anterior a la evaluación del cierre. Esto cubre las rondas inicial, intermedia y final sin reglas especiales por ronda.
- Con la opción B (ancla en la ronda que originó el hallazgo), la aprobación tendría que ser anterior a la ronda que lo creó, lo cual no puede cumplirse en la práctica **[Inferencial]**.
- Con fecha de día completo, una aprobación y el inicio de la ronda del mismo día se rechazaban aunque fueran válidas, o se aceptaban sin orden verificable. Con fecha y hora, el orden es verificable.

## Reemplazo parcial

Esta decisión precisa las condiciones de `approved_at` en `20261201-limite-limitacion-incumplimiento.md`. Sustituye la expresión "anterior al inicio de la ronda" por la definición de esta decisión, y el formato `AAAA-MM-DD` por `AAAA-MM-DDThh:mm:ssZ`. El resto de esa decisión sigue vigente. Lo decide el responsable del proyecto, en la conversación del 2026-12-02.

## Efectos

- `dlc_audit/closure.py`: valida el formato de `approved_at` y compara instantes con `started_at`.
- `templates/prompt-integrador.md.tmpl`: el ejemplo del prompt de cierre usa el formato nuevo.
- `docs/protocolo.md` y `docs/contrato-salida.md`: documentan el formato y el ancla.
- `tests/test_limitaciones.py`: se actualiza y se añaden casos de la misma fecha y de la fecha sin hora.
- No cambia ninguna regla de `rules/`.
