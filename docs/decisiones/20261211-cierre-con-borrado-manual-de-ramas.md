# 2026-12-11 Cierre del ciclo cuando falla el borrado de ramas

Estado: aceptada (pedida por el responsable del proyecto el 2026-12-11, tras la prueba manual del ciclo con rama).

## Contexto

En la prueba manual, `cleanup --delete` falló con HTTP 403 aunque `publish` había creado la rama de auditoría en la misma sesión. El procedimiento no decía cómo cerrar el ciclo en ese caso, y `purge` (último paso) elimina el `hallazgos.json` final que `cleanup` necesita para identificar y verificar las ramas del ciclo.

## Decisión

1. Si `cleanup --delete` falla, el ciclo se cierra igual. El auditor no reintenta por otra vía.
2. El auditor entrega al usuario la lista exacta de ramas de la simulación de `cleanup` (`audit/<run_id>` de cada ronda) para que las borre a mano, y sigue con la pregunta del merge.
3. `purge` se ejecuta solo cuando el usuario confirma el borrado. Antes, el auditor repite `cleanup` en simulación para comprobar que no quedan ramas.

## Motivo

El dictamen no depende del borrado, así que no tiene sentido dejar el ciclo abierto. Pero purgar antes de la confirmación dejaría al usuario sin forma de comprobar con `cleanup` qué ramas quedan.

## Documentación

`AGENTS.md` (sección 4 y Definition of Done), skill `reaudit`, `docs/protocolo.md` y `docs/prueba-extremo-a-extremo.md`.
