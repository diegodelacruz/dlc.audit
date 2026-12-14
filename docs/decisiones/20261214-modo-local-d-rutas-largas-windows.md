# 2026-12-14 D Aviso por rutas largas en Windows

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
Windows limita las rutas a `MAX_PATH` (260) salvo configuración. Las exportaciones y los clones pueden superar el límite.

## Decisión
- Aviso (no error) si una ruta de trabajo supera 240 caracteres.
- **[No verificado]**: no se implementa soporte de rutas largas `\\?\`.

## Motivo
Advertir pronto sin ampliar la superficie de rutas especiales.

## Consecuencias
- Se prueba la comprobación de longitud en Linux; el comportamiento en Windows queda pendiente del CI.

## Aplicación
- Commit 8: `common.aviso_ruta_larga` (más de 240 caracteres) y AVISO en `scan` al escribir `hallazgos.json`.
