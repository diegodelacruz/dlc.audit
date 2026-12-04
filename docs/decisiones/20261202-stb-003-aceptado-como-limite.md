# 2026-12-02 STB-003 se acepta como límite conocido

Estado: aceptada (responsable del proyecto, 2026-12-04)

## Contexto

STB-003 avisa cuando el código llama a una función de validación o autorización y no usa su resultado. Por ejemplo, `check_permission(user)` escrito solo, sin `if`: la comprobación no tiene efecto. La medición en código real dio unos 32 casos en la biblioteca estándar de Python y 32 en paquetes instalados (orientativo, sin clasificar la precisión). La mayoría parecen funciones que hacen su trabajo por otro medio (registran un error, modifican un objeto) y además devuelven verdadero o falso.

## Decisión

STB-003 se queda como está: severidad `low`, certeza inferencial, no bloquea el dictamen y no hace análisis de flujo. Un caso solo sube a `high` si el juicio lo confirma con STB-007, según la política ya aprobada (`20261202-politica-bloqueo-senales-stub.md` y `20261202-confirmacion-juicio-stb-y-rutas-de-prueba.md`).

## Motivo

Distinguir un resultado ignorado de una función que actúa por otro medio exige analizar el flujo del programa, que es un trabajo mayor. Como no bloquea, el ruido cuesta revisión, no dictámenes equivocados.

## Consecuencias

- STB-003 puede producir observaciones `low` que no son problemas reales.
- Se vuelve a evaluar después de la auditoría real pendiente (P1), con la precisión medida en un repositorio objetivo.
