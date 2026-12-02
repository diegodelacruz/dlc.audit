# 2026-12-02 Política de bloqueo de las señales de control stub

Estado: aceptada

## Contexto

La pregunta 1 de la propuesta `20261202-deteccion-controles-stub.md` (revisión 2) pedía elegir cómo bloquean las señales heurísticas. `is_blocking` (`dlc_audit/common.py`) bloquea cualquier hallazgo cuya severidad esté en `block_on`, salvo los `unverified` cuando `unverified_blocks` es `false`. Una señal basada en nombre, con certeza `inferential`, bloquearía la aprobación si su severidad fuera `high` o `medium`.

## Decisión

Se adopta la opción (b) de la propuesta:

1. Las señales S1 a S4 y S7 (basadas en nombre o en forma) se reportan como candidatas con severidad `low`. Con el `block_on` actual, `low` no bloquea.
2. Una señal pasa a severidad `high` o `medium` solo cuando el juicio de `dlc-auditor` confirma que el control existe y está vacío, trivial o no protege. Sin esa confirmación, la señal queda en `low`.
3. No se cambia `is_blocking` ni `block_on`. La política no afecta a las reglas existentes.

## Motivo

Respeta la regla de que sin evidencia no hay hallazgo: una heurística por nombre no basta para bloquear un proyecto. No modifica el mecanismo común de bloqueo, que afecta a todas las reglas. Usa el juicio que ya existe en el flujo, sin crear un mecanismo nuevo.

## Consecuencias

- Una señal sin confirmar no bloquea, pero aparece en el informe con su evidencia.
- Para que el juicio confirme, hace falta un mecanismo que pase el candidato a `dlc-auditor`. Ese mecanismo no está definido aún: se decide con la implementación.
- Cambiar la severidad de un hallazgo tras el juicio es un cambio de diseño que aún no está resuelto. Se trata en la pregunta 2 que sigue pendiente en la propuesta.

## Pendiente

Las preguntas 2, 3 y 4 de la propuesta siguen abiertas. Sin ellas no hay reglas `STB-*` que implementar.
