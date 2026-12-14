# 2026-12-14 Q6: el prompt de merge no ordena borrar la rama integrada (H-04)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
Solo el usuario decide si se borra la rama integrada (B). El prompt de merge no ordena borrarla: la menciona como paso opcional del usuario. El prompt no contiene marcadores `<...>`: los pasos son literales. Prueba de inmutabilidad sobre `render_merge_prompt`.

## Motivo
El protocolo dice que el usuario decide; el prompt lo contradecía. Los marcadores hacían que el integrador pegara `<ruta>` sin sustituir.

## Pruebas
`tests/test_h04_merge_sin_huecos.py` y `tests/test_closing.py`.
