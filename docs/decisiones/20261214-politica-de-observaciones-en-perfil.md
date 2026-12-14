# 2026-12-14 H-21: motivos no corregibles y grupos del informe en el perfil

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
`NO_CORREGIBLES` y `GRUPOS_OBSERVACION` se mueven a `profiles/default.json`, clave `observaciones`, con valores por defecto en código. El perfil sube a 1.10.0 (la 1.9.0 ya cambió la descripción de `always_block`). `SOSPECHA_GRAVE`, `MAX_TEXT_BYTES` y `MAX_EVIDENCE` se mantienen en código: no se pidió moverlos.

## Efecto
Un cambio de perfil durante un ciclo abierto genera `AVISO` (`ciclo.origen.profile_version`). Es el comportamiento previsto.

## Límite
No se separan módulos (`__main__.py`, `scan.py`) en esta rama: se hará en el desarrollo del modo local.

## Pruebas
`tests/test_h21_politica_en_perfil.py`.
