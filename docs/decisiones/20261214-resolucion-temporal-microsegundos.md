# 2026-12-14 Resolución temporal con microsegundos (UTC) para aprobaciones e inicios de ronda

Estado: aceptada. Origen: respuesta del responsable a la verificación de la E2E (2026-12-14).

## Contexto
P8 exige que una decisión valga solo en rondas que empiezan después de su aprobación. Con resolución de segundos, una decisión aprobada en el mismo segundo que la ronda 2 no se aplicaba (falla segura, pero incorrecta).

## Decisión
- `common.utc_now_us()` devuelve el instante UTC con microsegundos (`AAAA-MM-DDTHH:MM:SS.ffffffZ`).
- `started_at` de cada ronda y `approved_at` de cada decisión usan ese formato.
- Los analizadores aceptan el formato antiguo (sin microsegundos) y el nuevo.
- `utc_now()` (segundos) se mantiene para el resto de marcas.

## Motivo
Ordenar aprobación e inicio de ronda sin ambigüedad; el usuario puede aprobar y lanzar la ronda en el mismo segundo.

## Consecuencias
- Pruebas: `tests/test_resolucion_temporal.py`. La E2E ya no espera un segundo.
- La limitación de resolución de segundos se retira del CHANGELOG.
