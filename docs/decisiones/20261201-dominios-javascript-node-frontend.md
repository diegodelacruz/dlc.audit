# 2026-12-01 Dominios JavaScript, TypeScript, Node.js y frameworks de front-end

Estado: aceptada

## Contexto

`docs/alcance.md` cubría en Fase 1 cuatro dominios: `transversal`, `skills-agentes`, `sql-plsql` y `python`. Los repositorios que el usuario entrega para auditoría también incluyen JavaScript y TypeScript, servidores Node.js (Express y NestJS) y aplicaciones de front-end (React, Vue, Angular y Next.js). Esos dominios aparecían como "no listados" y no tenían reglas.

## Decisión

1. Se añaden tres catálogos a `profiles/default.json`:
   - `rules/javascript.json` (`JSS-001` a `JSS-006`): base para JavaScript y TypeScript. Dominio `javascript`.
   - `rules/node.json` (`NOD-001` a `NOD-003`): capa de servidor. Dominio `node`.
   - `rules/frontend.json` (`REA-001`, `REA-002`, `VUE-001`, `NG-001`, `NXT-001`): capa de navegador, con una regla por framework cuando el riesgo cambia. Dominios `react`, `vue`, `angular` y `nextjs`.
2. Cada regla declara `applies_to` con un dominio. El dominio `javascript` lo asigna la extensión del archivo (`.js`, `.jsx`, `.ts`, `.tsx`, `.mjs`, `.cjs`, `.vue`). Los dominios de framework (`react`, `vue`, `angular`, `nextjs`, `node`) los asigna `scan` a partir de las dependencias declaradas en cada `package.json` (`FRAMEWORK_DEPS` en `dlc_audit/scan.py`). Así una regla de un framework solo se evalúa si el framework está presente.
3. Mezcla de tipos de regla: 9 deterministas (con detector en `scan.py`) y 5 de juicio (evaluadas por el agente con evidencia literal).
4. Las reglas con fuente oficial citan `docs/cumplimiento/javascript.md`, con requisitos verificados en la consulta del 2026-12-01 (identificadores `J`, `R`, `V`, `U` y `X`). Las que no tienen fuente oficial leída se marcan `source_verified: false` y **[No verificado]**.
5. Los secretos con prefijo público (`JSS-005`) muestran solo el nombre de la variable; el valor se sustituye por `[REDACTED]`.

## Motivo

- Un catálogo por capa separa la responsabilidad (código común, servidor, navegador) sin duplicar reglas: `JSS-001` a `JSS-004` valen para cualquier framework.
- Detectar frameworks desde `package.json` evita que una regla de React marque como pendiente un repositorio de Node puro. Una regla de juicio pendiente bloquea el cierre de la ronda, así que su aplicabilidad debe ser exacta.
- Las reglas deterministas usan expresiones regulares y no un analizador de JavaScript, para mantener la biblioteca estándar del núcleo. Por eso son `inferential`, salvo `JSS-003`, que comprueba archivos.

## Consecuencias

- El catálogo pasa de 44 a 58 reglas. `README.md` y las pruebas (`tests/test_javascript.py`, `tests/test_rules_catalog.py`) lo verifican.
- Los detectores heurísticos pueden dar falsos positivos, por ejemplo `dangerouslySetInnerHTML` en un archivo que sanea con una función sin nombre conocido, o `exec(` sobre un objeto que no es `child_process`. Se documentan en `docs/metodologia.md`.
- `JSS-003` marca cualquier rango de versión (`^`, `~`), que es la forma habitual de npm. Puede generar muchos hallazgos de severidad media en repositorios sin política de versiones. Si se considera excesivo, la decisión es del usuario, vía `severity_overrides` o una excepción aprobada en el perfil.
- Quedan **[No verificado]**: las reglas de autenticación de rutas Node y Next.js (`NOD-001`, `NXT-001`), el manejo de errores (`JSS-006`) y el almacenamiento de tokens en el navegador (`REA-002`).
- Vue, Angular y Next.js se detectan por dependencias; un repositorio que use Vue sin declararlo en `package.json` no activa `VUE-001` (límite documentado).
- Los repositorios con `package.json` anidados se analizan por separado: el archivo de bloqueo se busca en la misma carpeta, no en la raíz.

## Alternativas descartadas

- Un único catálogo `javascript.json` con todas las reglas: mezcla responsabilidades y obliga a que los frameworks compartan dominio, así que las reglas de React se aplicarían a repositorios de Node.
- Analizador de sintaxis de JavaScript (por ejemplo, un parser externo): añadiría una dependencia que el núcleo no tiene. Se revisará si los falsos positivos de los detectores heurísticos resultan costosos.

## Actualización

`JSS-003` pasó a severidad `low` y versión 1.1.0 para reducir el ruido de los rangos de versión (ver `CHANGELOG.md`). La mención anterior a "severidad media" queda superada por este cambio.
