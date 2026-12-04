# 2026-12-02 Detección de controles stub en `scan`

Estado: reemplazada por `20261202-deteccion-controles-stub-aceptada.md` (anotado el 2026-12-04; la propuesta tenía las preguntas 1 a 4 resueltas)

## Contexto

Un control de seguridad **stub** existe como símbolo pero no protege: una función de validación con cuerpo vacío, o que siempre devuelve verdadero. `docs/protocolo.md` (sección de limitación o incumplimiento) exige que un stub no se cierre como `fixed` ni se acepte como limitación.

Hoy `closure` solo rechaza lo que el integrador declara con `control_state` (`stub` o `absent`). Un stub que el integrador no declara solo lo detecta la auditoría completa de la ronda, y solo si un juicio lo ve. Esta propuesta describe qué señales se pueden detectar de forma determinista en `scan` y qué reglas harían falta. **No implementa nada ni añade reglas.**

## Alcance de la propuesta

- Solo señales estáticas sobre el árbol de archivos. No se ejecuta código del repositorio auditado.
- Python usa solo la biblioteca estándar (`ast`), conforme a `AGENTS.md`.
- JavaScript y TypeScript usan expresiones regulares y un recorrido de llaves, sin dependencias nuevas. Es menos preciso que un AST y se declara así en la regla.
- SQL y PL/SQL usan expresiones regulares sobre el texto enmascarado que ya produce `scan`.

## Señales deterministas candidatas

| # | Señal | Lenguaje | Método de detección | Certeza esperada |
|---|---|---|---|---|
| S1 | Función cuyo nombre indica control (`validate`, `verify`, `check`, `auth`, `authorize`, `permission`, `sanitize`, `is_allowed`, `require_`) y cuyo cuerpo es solo `pass`, `...`, `return None`, `raise NotImplementedError` o docstring | Python | `ast`: el cuerpo tras quitar el docstring es una de esas formas | inferential (el nombre es heurística) |
| S2 | Función de control cuyas rutas de retorno son todas `return True` (o `return 1`) | Python | `ast`: todos los `Return` del cuerpo tienen valor constante verdadero | inferential |
| S3 | Llamada a función de control como sentencia, sin usar su valor de retorno ni lanzar excepción | Python | `ast`: `Expr` cuyo valor es una llamada con nombre de control | inferential |
| S4 | Condición constante verdadera (`if True:`, `if 1 == 1:`, `while True:` sin salida) dentro de una función de control | Python | `ast`: `If.test` o `While.test` que se evalúa siempre a verdadero, en una función de control | inferential |
| S5 | Función o método de control con cuerpo vacío o solo `return true;` | JS, TS | regex sobre el cuerpo delimitado por llaves; usa la misma lista de nombres de control que S1 | inferential |
| S6 | Middleware de Express o NestJS con nombre de autorización que solo llama a `next()` y no referencia `req`, `token`, `user` ni `roles` | JS, TS | regex sobre el cuerpo | inferential |
| S7 | Procedimiento o función PL/SQL de control cuyo cuerpo ejecutable es solo `null;` | SQL, PL/SQL | regex sobre el texto enmascarado entre `begin` y `end` | inferential |

Las señales S1 a S7 son deterministas en su cálculo, pero su **certeza** es `inferential` porque dependen del nombre o del formato del código. Ninguna prueba por sí sola que el control falte: solo que su forma es sospechosa.

## Reglas candidatas

Cada regla necesita su versión, su fila en `docs/cobertura.md`, su entrada en `docs/cumplimiento/` si cita un requisito oficial y su prueba. Ninguna existe todavía.

| Regla candidata | Método | Señales | Severidad propuesta | Notas |
|---|---|---|---|---|
| `STB-001` Control sin cuerpo | determinista | S1, S5, S7 | high (propuesta, sujeta a pregunta 1) | Con certeza `inferential`, un `high` bloquea la aprobación según `is_blocking`. Ver pregunta 1 |
| `STB-002` Control que siempre aprueba | determinista | S2, S4, S5 | high (propuesta, sujeta a pregunta 1) | Igual que STB-001 |
| `STB-003` Resultado de control descartado | determinista | S3 | medium (propuesta, sujeta a pregunta 1) | `medium` también bloquea con el perfil actual (`block_on`), así que aplica la misma pregunta 1. Puede ser falso positivo si el valor se usa por efecto lateral |
| `STB-004` Middleware de autorización que no autoriza | determinista | S6 | high (propuesta, sujeta a pregunta 1) | Requiere confirmar la ruta con `NOD-001` (juicio) antes de dar por cierto el riesgo |
| `STB-005` Control declarado pero no conectado a la ruta | juicio | ninguna determinista | high | Exige seguir el flujo desde la ruta hasta el control; un detector no lo resuelve de forma fiable |
| `STB-006` Control que se evalúa pero no bloquea | juicio | ninguna determinista | high | Por ejemplo, una validación cuyo resultado solo se registra en un log |

## Riesgos y límites

- **Falsos positivos**: un nombre como `check_*` puede ser una comprobación legítima de estado. Por eso S1 a S4 se limitan a funciones de control cuyo nombre coincida con la lista y se reportan con certeza `inferential`.
- **Falsos negativos**: un stub que se llama `handler` o `process` no se detecta. Esto debe declararse en `limitations`, como exige la regla 9 de `AGENTS.md`.
- **Certeza y bloqueo (corregido en esta revisión)**: `is_blocking` (`dlc_audit/common.py`) excluye solo los hallazgos `unverified` cuando `unverified_blocks` es `false`. Cualquier otro hallazgo cuya severidad esté en `block_on` bloquea la aprobación, incluido el de certeza `inferential`. Con el perfil 1.6.0 (`block_on`: `critical`, `high`, `medium`), una señal basada en nombre con severidad `high` o `medium` produce `NO APROBADO`. La versión anterior de esta propuesta afirmaba lo contrario y era incorrecta.
- **Requisitos oficiales**: las reglas STB son de seguridad. Si citan OWASP u otra fuente, la fuente debe consultarse y registrarse en `docs/cumplimiento/`. Hoy esa consulta no está hecha **[No verificado]**.
- **SQL y PL/SQL**: S7 depende del enmascarado de `scan`. Debe probarse con las cadenas que ya corrigió el commit `5806207`.

## Preguntas para confirmar antes de implementar

1. **Política de bloqueo de las señales basadas en nombre.** Resuelta: se adopta la opción (b) en `20261202-politica-bloqueo-senales-stub.md`. Como las señales S1 a S4 y S7 solo alcanzan certeza `inferential`, hay que elegir una de estas opciones:
   - (a) Severidad `low` para las señales heurísticas. No bloquean con el `block_on` actual. Solo informan.
   - (b) Severidad `high` o `medium`, pero solo cuando el juicio de `dlc-auditor` confirma el control. Sin confirmación, el detector queda en `low`.
   - (c) Cambiar `is_blocking` para exigir certeza `verified` antes de bloquear. Afecta a todas las reglas y exige versionar el perfil y revisar las pruebas existentes.

   Recomendación del autor de esta revisión: (b). Respeta la regla de que sin evidencia no hay hallazgo, no cambia el mecanismo común de bloqueo y se apoya en el juicio que ya existe. Es una recomendación, no una decisión.
2. ¿Se prefiere que STB-005 y STB-006 queden solo como criterio de juicio en `dlc-auditor`, sin detector?
3. ¿Qué catálogo las aloja: `rules/transversal.json` o un catálogo nuevo en `rules/` (nombre por decidir)?
4. ¿La lista de nombres de control de S1 es la misma para Python, JavaScript y TypeScript? La propuesta es sí, en una sola lista definida en la decisión que se adopte.

## Criterios de aceptación para la implementación

Cuando se confirme la propuesta, cada señal necesita pruebas con casos positivos y negativos. Como mínimo:

- S1: `def validate_token(t): pass` dispara; `def validate_token(t): return t.valid()` no dispara.
- S2: `def check_access(u): return True` dispara; `def check_access(u): if not u: return False` / `return True` no dispara.
- S3: una llamada `validate_input(x)` como sentencia dispara; `ok = validate_input(x)` no dispara.
- S4: `if True:` dentro de una función de control dispara; la misma condición fuera de una función de control no dispara.
- S5 y S6: un middleware `requireAuth` que llama a `next()` sin mirar `req` dispara; uno que consulta `req.headers.authorization` no dispara.
- S7: un procedimiento `validar_x` con `begin null; end;` dispara; uno con lógica no dispara.
- Un `check_status()` que devuelve un diccionario de estado no dispara ninguna señal: es el falso positivo que el diseño debe evitar.
- Con la política elegida en la pregunta 1, un hallazgo STB de certeza `inferential` produce el bloqueo o no según esa política. Hay que probarlo con `is_blocking`.

## Próximo paso

Esta propuesta no se implementa hasta que se confirmen las preguntas anteriores. Al confirmarse, se crea una decisión nueva (`Estado: aceptada`) que sustituya a esta sin borrarla.

## Revisiones

- **Revisión 1 (2026-12-02):** versión inicial de la propuesta.
- **Revisión 2 (2026-12-02):** corrige la afirmación sobre el bloqueo de hallazgos `inferential` según `is_blocking`; precisa S4 (sin `and True`) y S5 (lista de nombres común); reescribe las preguntas de bloqueo y añade criterios de aceptación. Sigue en estado `propuesta`; no añade reglas ni detectores.
