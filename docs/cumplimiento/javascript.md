# Cumplimiento: JavaScript, TypeScript, Node.js y frameworks de front-end

Fecha de consulta: **2026-12-01**.

Fuentes de los catálogos `rules/javascript.json`, `rules/node.json` y `rules/frontend.json`. Las letras de identificador indican la fuente: **J** (OWASP, Node.js, npm y MDN), **R** (React), **V** (Vue), **U** (Angular) y **X** (Next.js).

## Fuentes consultadas

| Fuente | URL | Resultado | Lectura |
|---|---|---|---|
| OWASP: Node.js Security Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/Nodejs_Security_Cheat_Sheet.html | Accesible (HTTP 200) | Texto completo, citas literales |
| Node.js: child_process | https://nodejs.org/api/child_process.html | Accesible | Texto completo de la función `exec` y de la opción `shell`, citas literales |
| npm: package-lock.json | https://docs.npmjs.com/cli/v10/configuring-npm/package-lock-json | Accesible (redirige a otra URL de npm) | Texto completo, citas literales |
| MDN: Math.random() | https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Math/random | Accesible | Texto completo, citas literales |
| MDN: CORS | https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS | Accesible | Texto completo, citas literales |
| React: componentes comunes (`dangerouslySetInnerHTML`) | https://react.dev/reference/react-dom/components/common | Accesible | Texto completo, citas literales |
| Vue: directivas integradas (`v-html`) | https://vuejs.org/api/built-in-directives | Accesible | Texto completo, citas literales |
| Angular: seguridad | https://angular.dev/best-practices/security | Accesible | Texto completo, citas literales |
| Next.js: variables de entorno | https://nextjs.org/docs/app/guides/environment-variables | Accesible | Texto completo, citas literales |

Las páginas de OWASP, MDN, React, Vue, Angular y Next.js no muestran fecha de publicación ni versión que se pueda citar. Lo que no se pudo leer completo se indica en la columna de estado.

## Requisitos

| ID | Requisito | Cita literal | Estado |
|---|---|---|---|
| J-01 | El uso de `eval()` con entrada del usuario es peligroso | "The first example is the eval() function. This function takes a string argument and executes it as any other JavaScript source code." y "Combined with user input, this behavior inherently leads" (OWASP) | Verificado |
| J-02 | No pasar entrada sin sanear a la ejecución de comandos del shell | "Never pass unsanitized user input to this function. Any input containing shell metacharacters may be used to trigger arbitrary command execution." (Node.js, `child_process`) | Verificado |
| J-03 | El archivo de bloqueo describe el árbol exacto de dependencias | "It describes the exact tree that was generated, such that subsequent installs are able to generate identical trees, regardless of intermediate dependency updates." (npm) | Verificado |
| J-04 | `Math.random()` no sirve para nada relacionado con seguridad | "Math.random() does not provide cryptographically secure random numbers. Do not use them for anything related to security." (MDN) | Verificado |
| J-05 | Con credenciales, el origen permitido debe ser explícito y no el comodín | "...the server must specify an origin in the value of the Access-Control-Allow-Origin header, instead of specifying the * wildcard" (MDN, CORS) | Verificado |
| J-06 | Controlar el acceso con listas de control de acceso | "Use access control lists" (OWASP, lista de recomendaciones) | Verificado |
| J-07 | Validar la entrada en la aplicación | "Perform input validation" (OWASP, lista de recomendaciones) | Verificado |
| R-01 | `dangerouslySetInnerHTML` solo con datos confiables y saneados | "Only use dangerouslySetInnerHTML with trusted and sanitized data." (React) | Verificado |
| R-02 | HTML no confiable en `dangerouslySetInnerHTML` introduce XSS | "If the HTML inside isn't trusted (for example, if it's based on user data), you risk introducing an XSS vulnerability." (React) | Verificado |
| V-01 | `v-html` solo con contenido confiable | "Only use v-html on trusted content and never on user-provided content." (Vue) | Verificado |
| U-01 | Angular trata los valores como no confiables y los sanea | "Sanitize untrusted values with the DomSanitizer.sanitize method and the appropriate SecurityContext" (Angular) | Verificado |
| U-02 | Marcar una URL como confiable con `bypassSecurityTrustUrl` es una excepción explícita | "mark the URL value as a trusted URL using the bypassSecurityTrustUrl call" (Angular) | Verificado |
| X-01 | Las variables con prefijo `NEXT_PUBLIC_` se incluyen en el código del navegador | "Bundle environment variables for the browser by prefixing with NEXT_PUBLIC_" (Next.js) | Verificado |

## Lo que no está verificado

- Las reglas de autenticación de rutas Express, NestJS y Next.js (`NOD-001`, `NXT-001`) y el manejo de errores (`JSS-006`) citan buenas prácticas generales. No se ha leído una fuente oficial completa para ellas: **[No verificado]**.
- El almacenamiento de tokens o sesiones en `localStorage` y `sessionStorage` (`REA-002`) no tiene una cita literal verificada en esta consulta: **[No verificado]**.
- Los rangos de versión de npm se tratan como riesgo de reproducibilidad según la cita de J-03. No se ha verificado una recomendación oficial que fije la política de rangos: **[No verificado]**.
