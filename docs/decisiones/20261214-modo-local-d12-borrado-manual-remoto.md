# 2026-12-14 D-12 Borrado manual de ramas como camino normal en modo remoto

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
En Claude Code en la nube el proxy de la sesión no permite borrar ramas: `git push --delete` y la API REST devuelven 403 (L7).

## Decisión
- `cleanup` en simulación es el camino normal cuando el borrado no está permitido: lista las ramas exactas `audit/<run_id>` con su enlace `https://github.com/<owner>/<repo>/branches`.
- `purge` solo se ejecuta cuando el usuario confirma el borrado a mano.
- Si `cleanup --delete` funciona (por ejemplo desde su equipo), se usa.
- Owner y repo salen de la URL saneada.

## Motivo
El borrado manual es el caso habitual en la sesión remota. Lo fija la decisión 20261211-cierre-con-borrado-manual-de-ramas.md, ahora como camino normal.

## Consecuencias
- Se implementa en el Bloque 2 (remoto, después del commit 1).
