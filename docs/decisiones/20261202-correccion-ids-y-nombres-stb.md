# 2026-12-02 Corrección de ids duplicados y nombres de control en las señales STB

Estado: aceptada

## Contexto

La revisión de la rama encontró tres defectos en los detectores `stb_*`:

1. Dos funciones de control con el mismo nombre y cuerpo en un mismo archivo (por ejemplo dos clases con `validate` vacío) producían el mismo `id` (el `id` usa regla, ruta y extracto) y `validate` rechazaba el run por id duplicado.
2. El prefijo de nombre no respetaba el límite de palabra: `author`, `authority` o `checkpoint` se trataban como funciones de control.
3. `while True:` dentro de una función de control (un bucle de sondeo) se marcaba como condición constante.

## Decisión

1. Las señales con el mismo archivo y el mismo extracto normalizado se agrupan en un solo hallazgo con varias evidencias (hasta `MAX_EVIDENCE`); la descripción indica el número de apariciones.
2. Un nombre es de control si el prefijo va seguido del fin del nombre, `_`, un dígito o una mayúscula (camelCase). Se añaden `authenticate`, `authorize` y `authorise` de forma explícita para no perder lo que `auth` cubría.
3. La señal de condición constante solo considera `if`; `while True` deja de marcarse.
4. `STB-001` a `STB-004` suben a la versión 1.0.1 porque cambia su criterio de detección.

## Motivo

Un id duplicado impedía completar `validate --final` en repositorios con clases de métodos gemelos. Los otros dos eran falsos positivos de la heurística, reducibles sin análisis de flujo.

## Límites

Siguen siendo heurísticas de nombre y forma; los candidatos son `low` y los confirma el juicio (`STB-007`).
