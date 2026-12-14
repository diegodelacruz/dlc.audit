# 2026-12-14 Q5: frase literal de confirmación (H-06)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
`decide` (también con `--extiende` y `--confirmo-grave`), `cleanup --delete`, `cleanup --abandoned --delete`, `--allow-open-cycle`, `--allow-behind` y `scan --allow-behind` exigen `--confirmacion "<frase literal del usuario>"`. La frase se normaliza, debe tener al menos 8 caracteres y no puede ser un marcador `<...>`. Se guarda: en la decisión (`decisiones.json`), en `confirmaciones` del run o de `decisiones.json` según corresponda, y el informe la muestra junto a `approved_by` y la fecha (UTC).

## Límite (importante)
Esto deja rastro y eleva la exigencia, pero **no garantiza que el agente no invente la frase**. El control real sigue siendo la conversación con el usuario. `fetch --allow-open-cycle` no tiene run en ese momento: la frase se guarda en `.git/dlc-audit-confirmaciones.json` del clon (dentro del workdir, fuera del árbol de trabajo) y el siguiente `scan` o `simulate --scan` la incorpora a `confirmaciones` del run, con fecha UTC, y elimina el archivo pendiente.

## Pruebas
`tests/test_h06_confirmacion.py` y los casos actualizados en `tests/test_operacion_ciclo.py`, `tests/test_memoria_ciclo.py` y `tests/test_e2e_ciclo.py`.

## Anotación (2026-12-14, respuesta al Bloque 1)

La frase de `fetch --allow-open-cycle` pasa de "solo impresa" a guardarse en el clon y a incorporarse al siguiente run. Prueba: `tests/test_fetch_confirmacion.py`.
