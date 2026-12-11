# 2026-12-10 `heredado` se evalúa antes que `severidad` y `no_verificado`

Estado: aceptada. Modifica el punto 6 (orden de evaluación) de `20261210-bloqueo-calculado-y-dictamen.md`; el resto de esa decisión sigue vigente.

## Contexto

En `bloqueo.clasificar`, `severidad` y `no_verificado` se evaluaban antes que `heredado`. Un hallazgo de la base con severidad `low` o certeza `unverified` recibía el motivo `severidad` o `no_verificado` en lugar de `heredado`. Como `es_heredado` y `corregibles` usan el motivo, ese hallazgo aparecía en "Hallazgos de la rama auditada", en el checklist y en el prompt del integrador, aunque estuviera en un archivo que la rama no toca. La limitación del run ("N hallazgos heredados", calculada con `origen`) tampoco coincidía con la tabla del informe.

## Decisión

Nuevo orden: `falso_positivo`, `heredado`, `severidad`, `no_verificado`, `limitacion_aceptada`, `regla_cambiada`, `fuera_del_diff` y `max_rondas`.

- Un hallazgo con `origen: base` es `heredado` con cualquier severidad y certeza: no se pide al integrador.
- La sección "Sospechas graves sin verificar" no depende del motivo: sigue mostrando los `critical` y `high` `unverified`, también los heredados.
- El dictamen no cambia: ni `severidad` ni `no_verificado` ni `heredado` bloquean.

Lo decide el responsable del proyecto en la conversación del 2026-12-10, tras ver que el problema aparecía en una auditoría real de una rama de mejora.

## Motivo

El integrador solo responde por lo que trae su rama (`20261210-bloqueo-calculado-y-dictamen.md`, Motivo). Pedirle que corrija deuda de la base que no toca amplía el alcance de la rama y rompe la exclusión mutua de la regla 12 de `AGENTS.md`.

## Consecuencias

- `dlc_audit/bloqueo.py` (`clasificar`).
- Pruebas: `tests/test_bloqueo.py` (`test_p18_inherited_wins_over_severity_and_certainty`).
