# 2026-12-10 Excepciones también en el juicio y todas las ocurrencias por hallazgo

Estado: aceptada (P6 y P7). Reemplaza la frase "Solo aplica a hallazgos de `scan`" de `20261126-excepciones-aceptadas-en-el-perfil.md` (y de `docs/contrato-salida.md`). El resto sigue vigente.

## Contexto

Diagnóstico del 2026-12-10 (D5 y D6):

- Las excepciones del perfil solo filtraban hallazgos de `scan`. El evaluador de juicio no las recibía completas y sus hallazgos nunca se filtraban.
- Cada hallazgo cita como máximo 3 evidencias, y el vínculo entre rondas es por archivo. Si el integrador corregía las 3 líneas citadas, aparecían las demás del mismo archivo y su `fixed` resultaba "contradicho", aunque nunca supo de ellas. Afecta también a las reglas deterministas por archivo (SQL, JavaScript, secretos).

## Decisión

1. **P6.** `scan` guarda en `coverage.exceptions_vigentes` todas las excepciones vigentes para el repositorio. El evaluador de juicio las recibe y `evaluacion-juicio.md` lo indica. `validate --assign-ids` aplica las excepciones también a los hallazgos de juicio. Cada excepción usada se declara en `coverage.accepted_exceptions` y en `limitations`.
2. **P7.** Campo opcional `occurrences` en el hallazgo: lista de `{"line": n, "key": "<huella de la línea>"}` con **todas** las ocurrencias en el archivo de la primera evidencia, aunque solo se citen 3 extractos.
   - `scan` lo rellena en las reglas por archivo.
   - El evaluador de juicio da solo `line`; `validate --assign-ids` calcula `key`.
   - `validate` comprueba que cada línea existe y que `key` coincide con el texto actual.
   - `render` lista las líneas en el prompt y en el informe.
3. **"Contradicho".** Con `occurrences` en ambas rondas, un `fixed` es contradicho solo si persiste alguna ocurrencia listada en el baseline (misma `key`). Las ocurrencias nuevas en el mismo archivo no lo contradicen: el hallazgo sigue persistente.

Lo decide el responsable del proyecto en la conversación del 2026-12-10.

## Motivo

El integrador debe recibir la lista completa de lo que tiene que corregir, y la verificación debe medir exactamente eso. Las excepciones aprobadas valen igual sea cual sea el método de detección.

## Consecuencias

- `dlc_audit/scan.py`, `dlc_audit/validate.py`, `dlc_audit/closure.py`, `dlc_audit/render.py`, `docs/contrato-salida.md`.
- Pruebas: `tests/test_excepciones_ocurrencias.py`.
- `key` es una huella truncada de la línea normalizada. En evidencias redactadas (secretos) no se calcula: queda `null`.
