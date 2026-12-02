# 2026-12-02 Confirmación por juicio de los candidatos STB y exclusión de rutas de prueba

Estado: aceptada

## Contexto

La decisión `20261202-politica-bloqueo-senales-stub.md` (opción b) y la `20261202-deteccion-controles-stub-aceptada.md` dejaron dos puntos abiertos antes de implementar las reglas STB:

1. Cómo sube un candidato determinista de `low` a `high` o `medium` cuando el juicio lo confirma.
2. Si las señales STB deben ignorar las rutas de prueba. `STB-003` marcó `check_closure` dentro de `tests/test_trn007_cierre.py`, donde la llamada solo comprueba que no lanza excepción.

## Decisión

### 1. Confirmación por juicio: regla `STB-007`

- Se añade `STB-007` "Control de seguridad stub confirmado por juicio", de método `judgment`, severidad `high`, aplicable a `*`.
- El candidato determinista (`STB-001` a `STB-004`) sigue apareciendo con severidad `low` en el informe, con su evidencia.
- Cuando `dlc-auditor` confirma que el control existe y no protege, emite un hallazgo `STB-007` con severidad `high`. Su descripción cita el candidato, su `ruta:línea` y su regla de origen. Su evidencia es literal, como cualquier hallazgo de juicio.
- Si el juicio descarta el candidato, no se emite `STB-007`. El candidato queda en `low` y el juicio lo declara en `limitations`.
- No se cambia el esquema de `hallazgos.json`, ni `validate`, ni `is_blocking`.

Motivo: es la opción que ya aparecía en la propuesta (un hallazgo nuevo con severidad confirmada) y no requiere cambiar el esquema común. Un criterio nuevo se incorpora al catálogo, como exige `AGENTS.md`.

### 2. Exclusión de rutas de prueba en las señales STB

- Las señales `STB-001` a `STB-004` no analizan archivos de prueba. Se usa el mismo criterio de rutas de prueba que `TRN-006` (`tests/`, `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`, `__tests__/`), extraído a una constante común.
- Motivo: una prueba que llama a una función sin usar su resultado no es un control descartado. Los controles de prueba no son controles de la aplicación.

## Consecuencias

- `STB-007` es una regla de juicio nueva. Queda `pending` en todas las auditorías, como `STB-005` y `STB-006`.
- El catálogo pasa de 64 a 65 reglas.
- `TRN-006` no cambia de comportamiento: solo se extrae su patrón a una constante.

## Medición en código real (no es una auditoría)

Se escanearon 3.900 archivos de la biblioteca estándar de Python y 3.360 de paquetes instalados (sin pruebas). Los recuentos son orientativos; no se clasificó la precisión de cada hallazgo.

| Regla | Biblioteca estándar | Paquetes instalados | Notas |
|---|---|---|---|
| STB-001 | 8 | 7 | Hooks con `pass` y métodos con `...` fuera de `Protocol`. Causa principal de falsos positivos |
| STB-002 | 3 | 2 | Validadores que devuelven `True` por diseño, como normalizadores |
| STB-003 | 32 | 32 | Ruido más alto. Funciones que reportan por efecto lateral y devuelven `bool`, y llamadas por nombre dentro del mismo archivo |
| STB-004 | 0 | 0 | Sin casos en Python; el detector es JS |

Correcciones aplicadas a partir de la medición: métodos abstractos y de `Protocol` excluidos de las señales; S2 no se aplica a funciones que lanzan excepciones; S3 resuelve llamadas solo dentro del mismo archivo.

Límites que quedan: `STB-003` no distingue un veredicto ignorado de una función que actúa por efecto lateral. Como `STB-001` a `STB-004` son `low` y no bloquean, el ruido no afecta a la aprobación. Reducirlo más exigiría análisis de flujo o juicio.
