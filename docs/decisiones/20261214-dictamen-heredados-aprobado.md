# 2026-12-14 Q3: solo heredados dan APROBADO (H-20)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
Si los únicos hallazgos que quedan son heredados, el dictamen es `APROBADO`, no `APROBADO CON OBSERVACIONES`. `cleanup` no exige `--allow-observations` en ese caso. `verdict()`, el texto del informe y la skill se alinean.

## Motivo
Un heredado no es una observación pendiente de la rama: el texto del informe decía "No hay observaciones pendientes" y el dictamen decía lo contrario.

## Límite
Las limitaciones aceptadas siguen dando `APROBADO CON OBSERVACIONES` (criterio 5 de `docs/protocolo.md`). Los informativos se tratan en `20261214-informativos-no-bloquean-dictamen`.

## Pruebas
`tests/test_h19_h20_dictamen.py`, `tests/test_bloqueo.py` (expectativas actualizadas por esta decisión).
