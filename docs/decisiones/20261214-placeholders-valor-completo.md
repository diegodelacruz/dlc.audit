# 2026-12-14 P6: placeholders de secretos solo por valor completo (H-02)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
Un placeholder solo suprime una credencial si ocupa el **valor completo**: valores exactos (`changeme`, `change_me`, `xxxx`, `none`, `null`) o marcadores completos (`<identificador>`, `${IDENTIFICADOR}`, `{{ IDENTIFICADOR }}`). Se eliminan los prefijos abiertos `test*`, `example*`, `dummy*` y `your*`. Ejemplos: `"${DB_PASS}"` no se detecta; `"${DB_PASS}abc123"` y `"<token>real9f8e"` sí. TRN-001 pasa a la versión 1.1.0 y `docs/cobertura.md` se actualiza.

## Motivo
`testSecret2026!` y `example-prod-9f8e7d6c5b` quedaban sin detectar por prefijo.

## Pruebas
`tests/test_h02_placeholders.py`.
