# 2026-12-14 D-07 Protección general de borrado

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
Hay `shutil.rmtree` en gitops.py:176, 501 y 503, __main__.py:573 y skills.py:146 y 153. Con un nombre de repo de Windows mal calculado (C1), `simulate --scan` podía borrar el repositorio del usuario. En Windows, los objetos `.git` de solo lectura hacen fallar el borrado (H-12).

## Decisión
- Un único punto de borrado recursivo: `borrar_arbol(ruta, raices)` en common.py.
- Antes de borrar:
  - rechaza enlaces (`is_symlink`) y uniones de directorios (`os.path.isjunction` cuando existe);
  - resuelve `ruta` y cada raíz con `resolve()` y compara con `os.path.normcase`;
  - exige que `ruta` esté **estrictamente dentro** de una raíz permitida y que no sea la raíz.
- Si no se cumple, lanza `PolicyError` y no borra nada.
- Raíces permitidas:
  - trabajo de dlc.audit: `workdir()` (y `<base>/ciclos/<clave>/` solo al cerrar el ciclo, con confirmación);
  - `skills sync`: exactamente `ROOT/.claude/skills` y `ROOT/.agents/skills`. **Desviación aceptada** por el responsable: `sync` borra copias dentro del repositorio, no del workdir.
- Errores: `onerror` (3.11) u `onexc` (3.12 y superior) que quita el bit de solo lectura y reintenta una vez. Cualquier otro error se propaga como `PolicyError`. Nunca `ignore_errors`.
- Clones y simulaciones se crean dentro de `workdir()` (H-12).
- `simulate` borra solo la carpeta que creó la propia llamada, nunca una ruta recalculada. Si la carpeta ya existe, se detiene; comprueba con `_same_repo` (igual que `fetch`) para el mensaje y no la borra.

## Motivo
Una sola función con una sola regla de seguridad, probada en cualquier sistema operativo.

## Consecuencias
- Pruebas: borrado fuera de la raíz falla sin borrar; enlace no seguido; solo lectura eliminado; `simulate` no borra una carpeta preexistente.
