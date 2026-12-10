# 2026-12-10 Cierre con limitaciones sin exigir cero hallazgos nuevos

Estado: aceptada (confirmada por el responsable del proyecto el 2026-12-10, respuesta al Bloque 3). Reemplaza en ese punto el criterio 4 de "Criterios de cierre cuando se aceptan limitaciones" de `docs/protocolo.md`, que exigía que la última ronda no encontrara hallazgos nuevos.

## Contexto

El criterio anterior impedía cerrar un ciclo con limitaciones aceptadas si la última ronda encontraba cualquier hallazgo nuevo, incluso uno informativo en un archivo que la rama no tocó. Con P1 (`20261210-bloqueo-calculado-y-dictamen.md`) esos hallazgos ya no bloquean, así que el criterio reabría el círculo auditor-integrador por algo que el integrador no causó.

## Decisión

1. El cierre con limitaciones aceptadas no exige cero hallazgos nuevos.
2. Los hallazgos nuevos fuera del diff son informativos (`bloqueo.motivo = fuera_del_diff`).
3. Lo grave sigue bloqueando siempre: los hallazgos de `approval.always_block` (`critical` con cualquier certeza; `high` `verified`) bloquean aunque estén fuera del diff.
4. Se mantienen los demás criterios: limitaciones aprobadas por el usuario con `decide`, ningún control de seguridad ausente o stub, ningún remanente `critical` o `high`, `contradicted` vacío, `validate --final` sin errores y dictamen `APROBADO CON OBSERVACIONES`.

## Motivo

Coherencia con P1: el integrador responde por lo que cambió o dejó sin corregir; lo demás se informa sin reabrir el ciclo.
