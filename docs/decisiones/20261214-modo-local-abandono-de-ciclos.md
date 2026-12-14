# 2026-12-14 Abandono de ciclos locales

Estado: aceptada. Origen: defecto encontrado en la segunda prueba manual en Windows 11 (PowerShell 5.1, Python 3.13.12, git 2.53.0) sobre ea1d8fa, paso 5, confirmado por el responsable.

## Contexto
En modo local un ciclo solo se cierra con `cleanup`, que exige dictamen `APROBADO`. `purge --ciclo` solo borra ciclos cerrados, y `cleanup --abandoned` solo trabaja con ramas remotas. Un ciclo local que no llega a `APROBADO` quedaba abierto para siempre y, por la regla de un ciclo abierto por repositorio, bloqueaba otras ramas salvo con `--allow-open-cycle`.

## Decisión
- Nuevo comando `ciclo abandonar <clave> --motivo "<texto>" --confirmacion "<frase literal>"`, solo para ciclos locales abiertos.
- Exige la frase literal del usuario (`common.exigir_confirmacion`) y un motivo no vacío. Toma `ciclo.lock`.
- Cambia `ciclo.json` a `estado: abandonado` con `abandonado_utc`, `motivo_abandono` y `frase_abandono`. No toca el repositorio del usuario ni sus ramas.
- Un ciclo abandonado no cuenta como ciclo abierto: no bloquea otras ramas.
- `fetch` no reabre un ciclo abandonado: termina con error y pide `purge --ciclo` antes. Así no se retoma en silencio una memoria que el usuario abandonó.
- `purge <repo> --ciclo --confirmacion "<frase>"` borra ciclos cerrados y abandonados, nunca abiertos.
- `purge <repo>` (trabajo) elimina la exportación del repositorio, como ya hacía; el ciclo abandonado no cambia esa regla.
- `fetch` imprime la clave del ciclo (`Clave del ciclo:`), que el usuario necesita para abandonar.

## Consecuencias
- Pruebas: `tests/test_abandono_local.py` (frase y motivo obligatorios, repositorio del usuario sin cambios, liberación de otra rama, no reapertura, no abandonar dos veces, purga selectiva y exportación eliminada).
- Guía de prueba manual, paso 5, rehecho con abandono y comprobación final sin rastro (bash y PowerShell).

## Límites
- La frase literal solo se puede verificar en la conversación; el código guarda la que recibe (ver `20261214-confirmacion-literal-del-usuario.md`).
