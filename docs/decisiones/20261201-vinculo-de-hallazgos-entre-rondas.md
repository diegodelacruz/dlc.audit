# 2026-12-01 Vínculo de hallazgos entre rondas

Estado: aceptada

## Contexto

`render._delta` y `closure.cross_check` comparaban hallazgos por `id`. El `id` es `<regla>-<huella>` y la huella incluye el extracto citado como evidencia. Si el integrador cambia el código cercano y el extracto cambia, el mismo hallazgo (misma regla, mismo archivo) aparece en la ronda siguiente con otro `id`: se informa como "resuelto" y a la vez como "nuevo". Además, `cross_check` no detectaba como contradicha una corrección declarada `fixed` si el hallazgo seguía presente con otra cita.

## Decisión

1. El vínculo entre rondas se hace con `match_findings` (`dlc_audit/common.py`), en dos pasos:
   1. Coincidencia exacta por `id` (misma huella).
   2. Los restantes se vinculan por **clave lógica**: `(rule_id, tipo de evidencia, ruta)`. Dentro de una misma clave, los hallazgos se emparejan en orden de línea; el exceso de la ronda nueva es "nuevo" y el exceso de la anterior es "resuelto".
2. La clave lógica no usa texto citado ni número de línea. Limitación conocida: dos hallazgos de la misma regla en el mismo archivo se emparejan por orden, no por semántica **[Inferencial]**.
3. El `id` no cambia ni se reemplaza: sigue siendo la huella de evidencia y el cierre del integrador sigue citándolo.
4. `closure` registra el estado declarado por hallazgo (`statuses`). Un `partial` se muestra como **persistente** en la comparación aunque `scan` ya no lo detecte: una corrección parcial no cuenta como resuelta.
5. `cross_check` recibe el baseline (opcional, compatible hacia atrás) y marca como contradicha una corrección `fixed` cuando el hallazgo vinculado sigue en la ronda nueva.

## Motivo

- Evita falsos "resueltos" y falsos "nuevos" que distorsionan el dictamen.
- No requiere cambiar el formato del run ni de los cierres ya emitidos.
