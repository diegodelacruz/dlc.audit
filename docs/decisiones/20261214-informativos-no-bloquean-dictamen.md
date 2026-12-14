# 2026-12-14 P2: informativos no bloquean el dictamen (H-20)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
Cuando solo quedan heredados o informativos (`fuera_del_diff`, `regla_cambiada`), el dictamen es `APROBADO`. Siguen listados en el informe, en su grupo. Las limitaciones aceptadas siguen dando `APROBADO CON OBSERVACIONES`.

## Motivo
Coherente con Q1 (son informativos) y Q3 (los heredados no son observaciones de la rama).

## Pruebas
`tests/test_h19_h20_dictamen.py`, `tests/test_bloqueo.py`.
