# 2026-12-14 Q1: fuera_del_diff y regla_cambiada son informativos (H-03)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Contexto
`corregibles()` incluía `fuera_del_diff` y `regla_cambiada`, así que el prompt del integrador, la checklist y las exigencias del cierre los pedían, mientras el informe y la skill `reaudit` los presentaban como informativos.

## Decisión
Son **informativos**: no se piden al integrador, no aparecen en la checklist ni en los prompts de cambio, y el cierre no los exige. Se añaden a `NO_CORREGIBLES` (ahora en el perfil, ver `20261214-politica-de-observaciones-en-perfil`). Render, closure, la skill `reaudit` y el protocolo se alinean.

## Motivo
Si el integrador tocaba su archivo, el hallazgo pasaba a bloquear en la ronda siguiente sin que se le hubiera pedido corregirlo.

## Verificación
No hay bloqueo circular: los hallazgos que bloquean por `always_block` tienen motivo `None` y siguen siendo corregibles. Prueba: `tests/test_h03_informativos.py`.
