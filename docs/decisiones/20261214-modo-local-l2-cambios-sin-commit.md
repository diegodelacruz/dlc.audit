# 2026-12-14 L2 ajustada: archivos sin commit en el modo local

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
L2 del encargo decía que si el objetivo tenía cambios sin commit, `scan` se detenía. Como ahora se lee el commit (D-02), el estado del árbol no afecta al resultado.

## Decisión (ajuste de L2)
- Archivos **sin seguimiento** (untracked): no detienen `scan`. Se emite un AVISO que los lista.
- Archivos **rastreados modificados, borrados o en staging**: detienen `scan` solo si la rama auditada es la que está en el checkout del usuario.
- Si la rama auditada no es la del checkout, el estado del árbol no detiene nada.
- dlc.audit (L5) mantiene su comprobación de árbol limpio, sin cambios.

## Motivo
El resultado depende del commit, no del checkout. Solo el estado de la rama en el checkout puede confundir al usuario.

## Consecuencias
- Se registra en la sección de limitaciones cuando hay archivos sin seguimiento.
