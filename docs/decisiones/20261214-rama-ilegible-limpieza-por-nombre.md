# 2026-12-14 P1: rama audit/* ilegible: limpieza solo por nombre confirmado (H-08)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
Una rama `audit/*` cuyo `hallazgos.json` no es legible cuenta como **abandonada, con aviso**: no bloquea el `fetch` de otra rama. Solo se borra con `cleanup --abandoned`, con `--ramas` con su nombre exacto y `--confirmacion` con la frase literal del usuario. Nunca en bloque ni por patrón. Su base se toma del padre del commit de publicación, y la comprobación de contenido exige que solo haya `.audit/<run_id>/`.

## Motivo
Un `?` no indica a qué rama pertenece el ciclo. Con el nombre exacto confirmado por el usuario, el riesgo de borrar un ciclo ajeno queda acotado.

## Pruebas
`tests/test_h08_rama_ilegible.py`.
