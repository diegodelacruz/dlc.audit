# 2026-12-14 Q4: fixed exige commits, files y verification (H-09)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
En un hallazgo `fixed`, `commits`, `files` y `verification` son **obligatorios**: su ausencia es un error, no un aviso. El cierre reporta todos los campos que faltan en una sola pasada, para que el integrador los corrija a la vez. El prompt del integrador pide los tres explícitamente.

## Motivo
Un `fixed` sin `verification` solo producía un aviso y el hallazgo se daba por corregido, aunque el auditor no tuviera cómo repetir la comprobación (protocolo, regla 2 de la sección de checklist).

## Pruebas
`tests/test_h09_fixed_campos.py`.
