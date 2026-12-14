# 2026-12-14 D-01 Modo por entrada y registro en el run

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
El modo local convive con el remoto (L1 del encargo). Hoy `safe_source` (gitops.py:36-40) acepta URLs y cualquier directorio existente, así que una ruta local se trata como remoto.

## Decisión
- Una ruta del sistema operativo (`C:\repo`, `C:/repo`, `\\servidor\recurso\repo`, `./repo`, `/home/u/repo`) es **modo local**.
- Un enlace `https://`, `ssh://` o `git@host:ruta` es **modo remoto**.
- `file://` se trata de forma explícita: se decodifica con `urllib.parse` y `url2pathname` y es modo local. `file://host/...` con host distinto de vacío o `localhost` se rechaza.
- El modo remoto deja de aceptar rutas locales.
- El modo queda en `run["modo"]` (`remoto` o `local`) y en `run["origen"]`. En remoto, `url` saneada. En local, `nombre` e `id` (sin ruta absoluta; ver decisión A de ciclo.json).
- `reaudit` toma el modo del baseline. Si el cierre trae otro modo, se detiene con error.

## Motivo
Una sola regla, verificable y sin ambigüedad entre sistemas operativos. Una letra de unidad no se confunde con un esquema porque el esquema exige dos o más caracteres.

## Consecuencias
- Un `fetch <ruta>` que hoy clona pasa a ser modo local (sin clonar).
- Pruebas: tabla de entradas de ejemplo en `tests/` (Bloque 2).
