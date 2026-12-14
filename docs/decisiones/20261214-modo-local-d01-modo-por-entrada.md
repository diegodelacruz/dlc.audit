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

## Aplicación (commit 5, 2026-12-14)
- `gitops.clasificar_origen` es la única clasificación: URL `https`, `http`, `ssh` y `git@` son remotas; cualquier otra entrada es local, incluidas `C:\...`, `C:/...`, `\\servidor\...`, rutas relativas y `file://` (decodificado con `url2pathname`). `file://host/...` con host distinto de vacío o `localhost` se rechaza.
- En modo remoto, `fetch` y `simulate` rechazan las rutas con el mensaje de modo local (aún no disponible en esta versión). Sin parámetro, variable de entorno ni flag que lo cambie en producción.
- **Opción A (confirmada por el responsable):** las pruebas del modo remoto que usan un repositorio bare local como origen activan un parche de la clasificación (`tests/modo_remoto.py`, `setUpModule`). El parche existe solo en las pruebas.
- Pruebas sin parche: `tests/test_d01_modo.py` comprueba que toda ruta, incluidas `C:\...`, `\\servidor\...`, `./x` y `file://`, se clasifica como local, y que `fetch`, `simulate` y la CLI del modo remoto rechazan rutas.

## Modo local en fetch, scan, simulate y closure (commit 10, propuesta pendiente de confirmación)
- `fetch <ruta>` local abre el ciclo de la rama (`--ref` o la rama del checkout). No clona ni hace checkout.
- `simulate <ruta>` decide el modo por la entrada (`clasificar_origen`); en local usa las ramas locales resueltas a SHA y un clon sin checkout (D-06).
- **Desviación rechazada** por el responsable (2026-12-14): `scan` no declara el modo. Se elimina `--modo`.

## Derivación del modo en `scan` (revisión de D-01, 2026-12-14)
- `fetch` y `simulate` en modo remoto escriben en el `.git` del **clon** (nunca en el repositorio del usuario) el archivo `dlc-audit-origen.json` con `modo: "remoto"` y la URL saneada.
- `scan` deriva el modo de la carpeta (`modo_local.derivar_modo`):
  - metadatos de origen presentes = **remoto** (si además hay un ciclo local abierto para ese repositorio, es error: no se puede auditar como remoto ni como local);
  - sin metadatos, dentro de `workdir()` = **error** (carpeta de trabajo sin origen);
  - sin metadatos, fuera de `workdir()` = **local**, solo con un ciclo local abierto por `fetch <ruta> --ref <rama>`; sin ciclo, error.
- `run["modo"]` y `run["origen"]` salen de esa derivación.
- Pruebas: `tests/test_derivacion_modo.py` (los tres casos, clon remoto que no se audita como local, repositorio del usuario que no se audita como remoto, `--modo` inexistente).

## Consecuencia aceptada (2026-12-14)
- Un clon remoto hecho a mano (sin `fetch` ni `simulate`), fuera de `workdir()` y sin metadatos de origen, se trata como repositorio local: exige un ciclo local abierto y, si no lo hay, `scan` se detiene. Lo acepta el responsable. Para auditar un clon remoto hay que prepararlo con `fetch <url>`.

