# 2026-12-02 Detección de controles stub: diseño aceptado

Estado: aceptada

## Contexto

La propuesta `20261202-deteccion-controles-stub.md` (revisión 2) describía señales deterministas candidatas y reglas `STB-*` candidatas, con cuatro preguntas abiertas. La pregunta 1 se resolvió en `20261202-politica-bloqueo-senales-stub.md` (opción b). Este documento cierra las preguntas 2, 3 y 4 y sustituye a la propuesta como diseño de referencia.

## Decisión

1. **Política de bloqueo** (de la pregunta 1): las señales heurísticas S1 a S4 y S7 se reportan como `low` y no bloquean. Pasan a `high` o `medium` solo con confirmación del juicio de `dlc-auditor`.
2. **STB-005 y STB-006 solo como criterio de juicio**, sin detector. Se evalúan con `dlc-auditor` y no tienen señal determinista asociada.
3. **Catálogo:** las reglas `STB-*` van en `rules/transversal.json`. No se crea un catálogo nuevo.
4. **Lista de nombres de control:** una sola lista, la misma para Python, JavaScript y TypeScript. Se define en la implementación y se cita en esta decisión.

## Pendiente para la implementación

- Cómo se cambia la severidad de un hallazgo tras la confirmación del juicio (dejado abierto en la pregunta 2 de la propuesta). Hay que resolverlo antes de escribir las reglas.
- Consulta oficial de los requisitos de seguridad que cite cada `STB-*`, registrada en `docs/cumplimiento/`. Hoy no está hecha **[No verificado]**.
- Versión inicial de cada regla, fila en `docs/cobertura.md` y pruebas según los criterios de aceptación de la propuesta.

## Estado de la implementación

Implementada en `rules/transversal.json` (`STB-001` a `STB-006`, versión 1.0.0) y en `dlc_audit/scan.py` (detectores `stb_*`). Pruebas en `tests/test_stub_controls.py`.

- `STB-001` a `STB-004` son deterministas, con severidad `low` y certeza `inferential`. No bloquean aprobación.
- `STB-005` y `STB-006` son de juicio, con severidad `high`. Quedan `pending` hasta que `dlc-auditor` las evalúe.
- **No implementado:** el paso de `low` a `high` o `medium` tras la confirmación del juicio. Sigue pendiente, como indica el apartado anterior. Hasta entonces, un candidato confirmado sigue en `low`.
- **Falso positivo conocido:** `STB-003` usa el nombre de la función. En este repositorio marca `check_closure` en `tests/test_trn007_cierre.py`, donde la llamada solo comprueba que no lanza excepción. No se ajusta la regla a medida del repositorio.
