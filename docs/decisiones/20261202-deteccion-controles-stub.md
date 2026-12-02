# 2026-12-02 Detección de controles stub en `scan`

Estado: propuesta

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
| S4 | Condición constante en un control (`if True:`, `if 1 == 1:`, `and True`) | Python | `ast`: `If.test` o `BoolOp` con `Constant` verdadero dentro de una función de control | inferential |
| S5 | Función o método de control con cuerpo vacío o solo `return true;` | JS, TS | regex sobre el cuerpo delimitado por llaves | inferential |
| S6 | Middleware de Express o NestJS con nombre de autorización que solo llama a `next()` y no referencia `req`, `token`, `user` ni `roles` | JS, TS | regex sobre el cuerpo | inferential |
| S7 | Procedimiento o función PL/SQL de control cuyo cuerpo ejecutable es solo `null;` | SQL, PL/SQL | regex sobre el texto enmascarado entre `begin` y `end` | inferential |

Las señales S1 a S7 son deterministas en su cálculo, pero su **certeza** es `inferential` porque dependen del nombre o del formato del código. Ninguna prueba por sí sola que el control falte: solo que su forma es sospechosa.

## Reglas candidatas

Cada regla necesita su versión, su fila en `docs/cobertura.md`, su entrada en `docs/cumplimiento/` si cita un requisito oficial y su prueba. Ninguna existe todavía.

| Regla candidata | Método | Señales | Severidad propuesta | Notas |
|---|---|---|---|---|
| `STB-001` Control sin cuerpo | determinista | S1, S5, S7 | high | Bloquea aprobación solo si la certeza es `verified`; hoy ninguna señal lo es, así que quedaría en `inferential` |
| `STB-002` Control que siempre aprueba | determinista | S2, S4, S5 | high | Igual que STB-001 |
| `STB-003` Resultado de control descartado | determinista | S3 | medium | Puede ser falso positivo si el valor se usa por efecto lateral |
| `STB-004` Middleware de autorización que no autoriza | determinista | S6 | high | Requiere confirmar la ruta con `NOD-001` (juicio) antes de dar por cierto el riesgo |
| `STB-005` Control declarado pero no conectado a la ruta | juicio | ninguna determinista | high | Exige seguir el flujo desde la ruta hasta el control; un detector no lo resuelve de forma fiable |
| `STB-006` Control que se evalúa pero no bloquea | juicio | ninguna determinista | high | Por ejemplo, una validación cuyo resultado solo se registra en un log |

## Riesgos y límites

- **Falsos positivos**: un nombre como `check_*` puede ser una comprobación legítima de estado. Por eso S1 a S4 se limitan a funciones de control cuyo nombre coincida con la lista y se reportan con certeza `inferential`.
- **Falsos negativos**: un stub que se llama `handler` o `process` no se detecta. Esto debe declararse en `limitations`, como exige la regla 9 de `AGENTS.md`.
- **Certeza y bloqueo**: según `profiles/default.json`, `unverified_blocks` es `false`. Si las reglas STB quedan en `inferential`, no bloquean aprobación. Un bloqueo exige confirmación por juicio o evidencia `verified`. Esta decisión debe confirmarse antes de implementar.
- **Requisitos oficiales**: las reglas STB son de seguridad. Si citan OWASP u otra fuente, la fuente debe consultarse y registrarse en `docs/cumplimiento/`. Hoy esa consulta no está hecha **[No verificado]**.
- **SQL y PL/SQL**: S7 depende del enmascarado de `scan`. Debe probarse con las cadenas que ya corrigió el commit `5806207`.

## Preguntas para confirmar antes de implementar

1. ¿Se aceptan STB-001 y STB-002 como reglas `high` con certeza `inferential`, sabiendo que no bloquean aprobación por sí solas?
2. ¿Se prefiere que STB-005 y STB-006 queden solo como criterio de juicio en `dlc-auditor`, sin detector?
3. ¿Qué catálogo las aloja: `rules/transversal.json` o un catálogo nuevo (propuesta: controles.json, aún inexistente)?

## Próximo paso

Esta propuesta no se implementa hasta que se confirmen las preguntas anteriores. Al confirmarse, se crea una decisión nueva (`Estado: aceptada`) que sustituya a esta sin borrarla.
