# 2026-12-01 Máximo de rondas por ciclo

Estado: aceptada

## Decisión

`max_rondas` = 3. Un ciclo tiene como máximo tres rondas de auditoría. Si en la tercera no hay dictamen `APROBADO`, el auditor no abre otra ronda: informa al usuario y este decide entre cerrar aceptando limitaciones (criterios en `docs/protocolo.md`) o ampliar el límite con una decisión escrita.

## Motivo

Acota el costo y evita ciclos sin fin; tres rondas permiten corregir, verificar y corregir regresiones. Definido por el usuario (responsable del proyecto).
