# 2026-12-14 D-05 Exclusión mutua y punta de rama en modo local

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
P12 (una rama en ciclo a la vez) y la comprobación de la punta en `closure` (closure.py:27-50) usan el remoto (`ls-remote`).

## Decisión
- Un ciclo abierto por repositorio: `fetch <ruta>` lee los `ciclo.json` con la misma identidad. Si hay otra rama con ciclo abierto, se detiene como hoy (__main__.py:208-224) y se repite solo con `--allow-open-cycle` y la frase literal.
- `closure` compara `head_revision` con `git rev-parse refs/heads/<rama>` del repo local (L4). Si la rama cambió, rechaza el cierre.
- `closure --remote` con un ciclo de modo local da error.

## Motivo
Mantener la misma garantía que en remoto (exclusión mutua) sin red.

## Consecuencias
- Una reescritura de la rama después del cierre se detecta solo si la punta cambia respecto a la declarada.
