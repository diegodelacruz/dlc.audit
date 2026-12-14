# 2026-12-14 Q2: deuda grave heredada visible (H-19)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
Un `critical` o `high` heredado de `main` **no bloquea** la rama: es deuda de `main` (decisión `20261210-heredado-antes-que-severidad`). Pero debe verse: `render` añade al inicio del informe la sección "Deuda grave heredada de la base", separada de las sospechas graves, con la recomendación de abrir un ciclo propio sobre `main`. La descripción de `always_block` en el perfil se corrige para no decir lo contrario.

## Motivo
Bloquear todas las ramas hasta corregir `main` reabre el círculo de rondas. Ocultar la deuda la haría invisible.

## Pruebas
`tests/test_h19_h20_dictamen.py` (sección en el informe, antes de las sospechas).
